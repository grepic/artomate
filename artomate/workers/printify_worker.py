"""Printify step of the job pipeline, built on ``artomate.printify``.

The old worker (``printify_worker_legacy.py``) used unverified blueprint ids,
a broken upload call and fake success paths. This adapter plans the product
from the asset image, creates it as an unpublished draft (or records a dry
run), and stores a ``Product`` row. Live mode needs ``PRINTIFY_LIVE=true``
plus a token, a shop id and a synced catalog.
"""

from __future__ import annotations

from typing import Optional

from loguru import logger

from artomate.core.config import Config, get_config
from artomate.db.database import get_db
from artomate.db.models import Asset, Job, Product
from artomate.printify.client import PrintifyClient
from artomate.printify.service import ShopService

# Old product-type names used by the pipeline -> catalog keys.
LEGACY_PRODUCT_KEYS = {
    "tshirt": "tshirt_unisex",
    "poster": "poster_matte",
    "poster_12x18": "poster_matte",
    "poster_18x24": "poster_matte",
    "poster_24x36": "poster_matte",
    "mug": "mug_11oz",
    "canvas": "canvas_stretched",
    "canvas_16x20": "canvas_stretched",
}


class PrintifyWorker:
    def __init__(self, config: Optional[Config] = None, live: Optional[bool] = None, **_ignored):
        self.config = config or get_config()
        self.live = bool(self.config.printify_live if live is None else live)
        self.service = ShopService(PrintifyClient.from_config(self.config, dry_run=not self.live))

    def _key(self, product_type: str) -> str:
        return LEGACY_PRODUCT_KEYS.get(product_type, product_type)

    def create_product(self, job: Job, asset: Asset, product_type: str) -> Product:
        """Create one draft product (or dry run) for ``asset``."""
        key = self._key(product_type)
        plan = self.service.plan(
            asset.storage_path,
            key,
            design_title=(job.theme or "").strip().title() or None,
            tags=list(job.keywords or [])[:5] if isinstance(job.keywords, list) else None,
            drop_low_dpi=True,
        )
        result = self.service.create_draft(plan)
        prices = [p for p in result.prices.values() if p]
        with get_db().session_scope() as session:
            existing = (
                session.query(Product).filter(Product.printify_product_id == result.product_id).first()
            )
            if existing:
                return existing
            product = Product(
                job_id=job.id,
                title=plan.title,
                description=plan.description,
                tags=plan.tags,
                printify_product_id=result.product_id,
                printify_blueprint_id=plan.product.blueprint_id,
                printify_shop_id=int(self.service.client.shop_id) if self.service.client.shop_id else None,
                printify_status="dry_run" if result.dry_run else "draft",
                selling_price=(min(prices) / 100.0) if prices else None,
                primary_asset_id=asset.id,
                product_data={
                    "catalog_key": key,
                    "dry_run": result.dry_run,
                    "variants": [v.id for v in plan.variants],
                    "prices_cents": {str(k): v for k, v in result.prices.items()},
                    "warnings": plan.warnings,
                    "print_files": [str(pf.path) for pf in plan.print_files],
                },
            )
            session.add(product)
            session.flush()
            return product

    def create_product_for_job(
        self, job: Job, asset: Asset, product_types: Optional[list[str]] = None
    ) -> list[Product]:
        product_types = product_types or ["poster_matte", "tshirt_unisex", "mug_11oz"]
        products = []
        for product_type in product_types:
            try:
                products.append(self.create_product(job, asset, product_type))
            except Exception as exc:
                logger.error(f"Printify {product_type} for job {job.id} failed: {exc}")
        if not products:
            raise RuntimeError(f"No Printify product could be made for job {job.id}")
        return products

    def publish_product(self, product: Product, confirm: bool = False) -> bool:
        """Publish a draft. Needs ``confirm=True`` from the owner."""
        self.service.publish(product.printify_product_id, confirm=confirm)
        with get_db().session_scope() as session:
            row = session.get(Product, product.id)
            if row is not None:
                row.printify_status = "publish_requested"
        return True
