"""Shop workflow: plan -> create draft -> (owner checks) -> publish.

* ``plan`` makes print files and checks them. Nothing leaves the machine.
* ``create_draft`` uploads the print files and creates the product as an
  unpublished draft in Printify, then sets prices from the real production
  cost. In dry-run mode the same steps are written to files instead.
* ``publish`` is separate and needs ``confirm=True``: the owner looks at the
  draft (mockups, prices) in Printify first.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from loguru import logger

from artomate.printify.builder import ProductPlan, build_plan
from artomate.printify.catalog import Catalog, load_catalog
from artomate.printify.client import PrintifyClient, PrintifyError
from artomate.printify.ledger import Ledger
from artomate.printify.pricing import retail_price_cents

LIVE_LEDGER = Path("data/shop_ledger.json")
DRYRUN_LEDGER = Path("exports/printify_dryrun/ledger.json")
PRINT_FILE_DIR = Path("exports/print_files")


class ShopError(RuntimeError):
    pass


@dataclass
class DraftResult:
    product_id: Optional[str]
    status: str  # "created", "exists", "dry_run", "failed"
    dry_run: bool
    prices: dict[int, int] = field(default_factory=dict)
    upload_ids: dict[str, str] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)


class ShopService:
    def __init__(
        self,
        client: PrintifyClient,
        catalog: Optional[Catalog] = None,
        ledger: Optional[Ledger] = None,
        print_file_dir: Path | str = PRINT_FILE_DIR,
        public_base_url: Optional[str] = None,
    ):
        self.client = client
        self.catalog = catalog or load_catalog()
        self.ledger = ledger or Ledger(DRYRUN_LEDGER if client.dry_run else LIVE_LEDGER)
        self.print_file_dir = Path(print_file_dir)
        # Optional: where print files are reachable over HTTPS (for files too
        # big for a base64 upload). File name is appended.
        self.public_base_url = public_base_url.rstrip("/") + "/" if public_base_url else None

    # ------------------------------------------------------------------
    def plan(self, image_path: Path | str, product_key: str, **kwargs) -> ProductPlan:
        product = self.catalog.get(product_key)
        plan = build_plan(product, image_path, self.print_file_dir, **kwargs)
        if not self.catalog.is_live_data:
            plan.warnings.append(
                "Sample catalog: variant ids and costs are made up. Run the catalog sync "
                "with your Printify token before creating real products."
            )
        return plan

    # ------------------------------------------------------------------
    def create_draft(self, plan: ProductPlan, allow_warnings: bool = True) -> DraftResult:
        dry = self.client.dry_run
        if not plan.ok:
            raise ShopError("Plan has errors: " + "; ".join(plan.errors))
        if not dry and not self.catalog.is_live_data:
            raise ShopError(
                "Refusing to create a real product from the sample catalog. "
                "Run `artomate shop catalog-sync` first."
            )
        if not allow_warnings and plan.warnings:
            raise ShopError("Plan has warnings: " + "; ".join(plan.warnings))

        existing = self.ledger.get(plan.idempotency_key)
        if existing and existing.get("product_id"):
            return DraftResult(
                product_id=existing["product_id"],
                status="exists",
                dry_run=dry,
                prices={int(k): v for k, v in existing.get("prices", {}).items()},
                messages=[f"Already created earlier as {existing['product_id']}; nothing sent."],
            )

        result = DraftResult(product_id=None, status="failed", dry_run=dry)

        # 1. Upload print files (each once).
        for pf in plan.print_files:
            key = str(pf.path)
            if key in result.upload_ids:
                continue
            size = pf.path.stat().st_size
            if self.public_base_url and size > 4 * 1024 * 1024:
                up = self.client.upload_image(pf.path.name, url=self.public_base_url + pf.path.name)
            else:
                up = self.client.upload_image(pf.path.name, path=pf.path)
            result.upload_ids[key] = up["id"]

        # 2. Create the draft with estimated prices.
        payload = plan.to_payload(result.upload_ids)
        self.ledger.put(plan.idempotency_key, state="creating", title=plan.title, product=plan.product.key)
        try:
            created = self.client.create_product(payload)
        except PrintifyError as exc:
            self.ledger.put(plan.idempotency_key, state="create_failed", error=str(exc))
            if exc.status is None or exc.status >= 500:
                result.messages.append(
                    "Printify did not answer clearly. Check the shop's product list before trying "
                    "again, so the product is not created twice."
                )
            raise
        product_id = str(created["id"])
        result.product_id = product_id

        # 3. Real prices from real cost (live only).
        prices = {v.id: v.price_cents for v in plan.variants if v.price_cents}
        if not dry:
            prices = self._reprice(product_id, plan)
        result.prices = prices
        result.status = "dry_run" if dry else "created"
        self.ledger.put(
            plan.idempotency_key,
            state="draft",
            product_id=product_id,
            prices={str(k): v for k, v in prices.items()},
            dry_run=dry,
        )
        logger.info(f"Draft product {product_id} ({'dry run' if dry else 'live'}) for {plan.title}")
        return result

    def _reprice(self, product_id: str, plan: ProductPlan) -> dict[int, int]:
        product = plan.product
        data = self.client.get_product(product_id)
        wanted = {v.id for v in plan.variants}
        prices: dict[int, int] = {}
        variants_body = []
        for v in data.get("variants", []):
            vid = int(v["id"])
            if vid not in wanted:
                continue
            cost = int(v.get("cost") or 0)
            if cost <= 0:
                continue
            price = retail_price_cents(
                cost, product.margin_percent, product.min_profit_cents, product.price_ending_cents
            )
            prices[vid] = price
            variants_body.append({"id": vid, "price": price, "is_enabled": True})
        if variants_body:
            self.client.update_product(product_id, {"variants": variants_body})
        return prices

    # ------------------------------------------------------------------
    def publish(self, product_id: str, confirm: bool = False) -> dict:
        """Push a draft to the connected sales channel. Owner must confirm."""
        if not confirm:
            raise ShopError("Publishing needs explicit confirmation (confirm=True / --yes).")
        res = self.client.publish_product(product_id)
        found = self.ledger.find_product(product_id)
        if found:
            self.ledger.put(found[0], state="publish_requested")
        return res
