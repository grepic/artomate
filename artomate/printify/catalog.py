"""Printify catalog: one file is the single source of truth.

Two files under ``data/``:

* ``printify_products.json`` – what the shop sells. Edited by the owner:
  which blueprint and print provider, which variants (sizes/colours),
  margin, tags. Blueprint and provider ids are only *candidates* until a
  sync confirms them against the live catalog.
* ``printify_catalog.json`` – written by ``artomate shop catalog-sync``.
  Real variant ids, placeholder sizes and print-provider names fetched from
  Printify. Product creation reads only this file.

When ``printify_catalog.json`` does not exist yet, the bundled
``printify_catalog.sample.json`` is used. Its ``meta.source`` is ``"sample"``
and live product creation refuses to run on it, so made-up ids can never
reach the real shop.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger

DATA_DIR = Path("data")
PRODUCTS_FILE = DATA_DIR / "printify_products.json"
CATALOG_FILE = DATA_DIR / "printify_catalog.json"
SAMPLE_CATALOG_FILE = DATA_DIR / "printify_catalog.sample.json"
# The sample ships with the repository; use it even when run from another folder.
_REPO_SAMPLE = Path(__file__).resolve().parents[2] / "data" / "printify_catalog.sample.json"


@dataclass
class Placeholder:
    position: str
    width: int
    height: int

    @property
    def key(self) -> tuple[str, int, int]:
        return (self.position, self.width, self.height)


@dataclass
class Variant:
    id: int
    title: str
    options: dict[str, Any] = field(default_factory=dict)
    placeholders: list[Placeholder] = field(default_factory=list)
    cost_cents: int | None = None  # only known after creating a product
    estimated_cost_cents: int | None = None  # rough guess, for previews

    @property
    def placeholder_key(self) -> tuple:
        return tuple(sorted(p.key for p in self.placeholders))


@dataclass
class CatalogProduct:
    key: str
    title: str
    blueprint_id: int
    print_provider_id: int
    variants: list[Variant]
    blueprint_title: str = ""
    provider_title: str = ""
    margin_percent: float = 60.0
    min_profit_cents: int = 500
    price_ending_cents: int = 99
    estimated_cost_cents: int | None = None
    tags: list[str] = field(default_factory=list)
    description_template: str = ""
    min_dpi: int = 150
    fit: str = "cover"  # "cover" crops to fill, "contain" keeps the whole design
    print_positions: list[str] = field(default_factory=lambda: ["front"])


@dataclass
class Catalog:
    source: str  # "printify" (synced) or "sample"
    synced_at: str | None
    products: dict[str, CatalogProduct]
    path: Path | None = None

    @property
    def is_live_data(self) -> bool:
        return self.source == "printify"

    def get(self, key: str) -> CatalogProduct:
        try:
            return self.products[key]
        except KeyError:
            known = ", ".join(sorted(self.products)) or "(none)"
            raise KeyError(f"Unknown product '{key}'. Known products: {known}") from None


# ----------------------------------------------------------------------
# Loading
# ----------------------------------------------------------------------


def _variant_from_dict(d: dict) -> Variant:
    return Variant(
        id=int(d["id"]),
        title=d.get("title", str(d["id"])),
        options=d.get("options") or {},
        placeholders=[
            Placeholder(p["position"], int(p["width"]), int(p["height"]))
            for p in d.get("placeholders", [])
        ],
        cost_cents=d.get("cost_cents"),
        estimated_cost_cents=d.get("estimated_cost_cents"),
    )


def _product_from_dict(key: str, d: dict) -> CatalogProduct:
    return CatalogProduct(
        key=key,
        title=d.get("title", key),
        blueprint_id=int(d["blueprint_id"]),
        print_provider_id=int(d["print_provider_id"]),
        variants=[_variant_from_dict(v) for v in d.get("variants", [])],
        blueprint_title=d.get("blueprint_title", ""),
        provider_title=d.get("provider_title", ""),
        margin_percent=float(d.get("margin_percent", 60)),
        min_profit_cents=int(d.get("min_profit_cents", 500)),
        price_ending_cents=int(d.get("price_ending_cents", 99)),
        estimated_cost_cents=d.get("estimated_cost_cents"),
        tags=list(d.get("tags", [])),
        description_template=d.get("description_template", ""),
        min_dpi=int(d.get("min_dpi", 150)),
        fit=d.get("fit", "cover"),
        print_positions=list(d.get("print_positions", ["front"])),
    )


def load_catalog(path: Path | str | None = None) -> Catalog:
    """Load the synced catalog, or the sample one if none was synced yet."""
    if path is None:
        if CATALOG_FILE.exists():
            path = CATALOG_FILE
        elif SAMPLE_CATALOG_FILE.exists():
            path = SAMPLE_CATALOG_FILE
        else:
            path = _REPO_SAMPLE
    path = Path(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    meta = raw.get("meta", {})
    source = meta.get("source", "sample")
    if source != "printify":
        logger.warning(f"Using SAMPLE Printify catalog ({path}); live creation is disabled")
    products = {k: _product_from_dict(k, v) for k, v in raw.get("products", {}).items()}
    return Catalog(source=source, synced_at=meta.get("synced_at"), products=products, path=path)


def load_product_config(path: Path | str = PRODUCTS_FILE) -> dict[str, dict]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


# ----------------------------------------------------------------------
# Sync from Printify
# ----------------------------------------------------------------------


def _matches(variant: dict, flt: dict[str, list]) -> bool:
    options = variant.get("options") or {}
    for opt, allowed in flt.items():
        if allowed and str(options.get(opt)) not in {str(a) for a in allowed}:
            return False
    return True


def sync_catalog(
    client,
    products_file: Path | str = PRODUCTS_FILE,
    out_file: Path | str = CATALOG_FILE,
    only: list[str] | None = None,
) -> tuple[Catalog, list[str]]:
    """Fetch real variants for every product in ``printify_products.json``.

    Read-only against Printify. Returns the catalog and a list of problems
    (for example a print provider that does not offer that blueprint).
    Products with problems are left out of the written file.
    """
    config = load_product_config(products_file)
    problems: list[str] = []
    out: dict[str, Any] = {}
    for key, spec in config.items():
        if only and key not in only:
            continue
        bp, pp = int(spec["blueprint_id"]), int(spec["print_provider_id"])
        try:
            blueprint = client.get_blueprint(bp)
            providers = client.get_print_providers(bp)
        except Exception as exc:
            problems.append(f"{key}: blueprint {bp} could not be read ({exc})")
            continue
        provider = next((p for p in providers if int(p["id"]) == pp), None)
        if provider is None:
            offered = ", ".join(f"{p['id']} {p.get('title', '')}".strip() for p in providers[:15])
            problems.append(
                f"{key}: print provider {pp} does not make blueprint {bp} "
                f"({blueprint.get('title', '')}). Providers that do: {offered}"
            )
            continue
        variants = client.get_variants(bp, pp)
        flt = spec.get("variant_filter") or {}
        chosen = [v for v in variants if _matches(v, flt)]
        if not chosen:
            problems.append(f"{key}: no variants left after filter {flt}")
            continue
        out[key] = {
            **{k: v for k, v in spec.items() if k != "variant_filter"},
            "blueprint_title": blueprint.get("title", ""),
            "provider_title": provider.get("title", ""),
            "variants": [
                {
                    "id": v["id"],
                    "title": v.get("title", ""),
                    "options": v.get("options", {}),
                    "placeholders": [
                        {"position": p["position"], "width": p["width"], "height": p["height"]}
                        for p in v.get("placeholders", [])
                    ],
                }
                for v in chosen
            ],
        }
    data = {
        "meta": {
            "source": "printify",
            "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "note": "Written by `artomate shop catalog-sync`. Do not edit by hand.",
        },
        "products": out,
    }
    out_file = Path(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return load_catalog(out_file), problems
