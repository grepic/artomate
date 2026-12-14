"""Turn one design image into a Printify product plan.

Printify products have one ``print_areas`` entry per group of variants that
share the same placeholder sizes (for example all poster sizes differ, but
every t-shirt colour/size shares one front area). For every group we make one
print file that matches that placeholder's shape, check its print resolution,
and later reference the uploaded file in the product payload.

No upscaling: the print file keeps the source pixels. Printify scales it to
the placeholder, and the DPI check tells you whether that will look sharp.
Placeholder pixel sizes in the Printify catalog are laid out at 300 DPI.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from PIL import Image

from artomate.printify.catalog import CatalogProduct, Placeholder, Variant
from artomate.printify.pricing import retail_price_cents

PLACEHOLDER_DPI = 300
GOOD_DPI = 250


def file_sha256(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class PrintFile:
    position: str
    placeholder: Placeholder
    variant_ids: list[int]
    path: Path
    crop_box: tuple[int, int, int, int]  # in source pixels
    scale: float  # Printify "scale": 1.0 = image width equals placeholder width
    dpi: int
    quality: str  # "good", "ok", "low"

    @property
    def size_label(self) -> str:
        return f"{self.placeholder.width}×{self.placeholder.height}"


@dataclass
class PlannedVariant:
    id: int
    title: str
    price_cents: Optional[int]
    cost_cents: Optional[int]
    price_is_estimate: bool


@dataclass
class ProductPlan:
    product: CatalogProduct
    image_path: Path
    image_sha256: str
    title: str
    description: str
    tags: list[str]
    print_files: list[PrintFile] = field(default_factory=list)
    variants: list[PlannedVariant] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def idempotency_key(self) -> str:
        return f"{self.image_sha256[:16]}:{self.product.key}"

    def to_payload(self, upload_ids: dict[str, str], prices: Optional[dict[int, int]] = None) -> dict:
        """Printify ``POST /shops/{id}/products.json`` body."""
        prices = prices or {}
        groups: dict[tuple, dict] = {}
        for pf in self.print_files:
            gk = tuple(pf.variant_ids)
            group = groups.setdefault(gk, {"variant_ids": list(pf.variant_ids), "placeholders": []})
            group["placeholders"].append(
                {
                    "position": pf.position,
                    "images": [
                        {
                            "id": upload_ids[str(pf.path)],
                            "x": 0.5,
                            "y": 0.5,
                            "scale": round(pf.scale, 4),
                            "angle": 0,
                        }
                    ],
                }
            )
        return {
            "title": self.title,
            "description": self.description,
            "tags": self.tags[:13],
            "blueprint_id": self.product.blueprint_id,
            "print_provider_id": self.product.print_provider_id,
            "variants": [
                {
                    "id": v.id,
                    "price": prices.get(v.id, v.price_cents or 9999),
                    "is_enabled": True,
                }
                for v in self.variants
            ],
            "print_areas": list(groups.values()),
        }


def _crop_box(src_w: int, src_h: int, target_w: int, target_h: int, focus=(0.5, 0.5)):
    """Largest box with the target's aspect ratio, centred on ``focus``."""
    target_ratio = target_w / target_h
    if src_w / src_h > target_ratio:
        h = src_h
        w = round(h * target_ratio)
    else:
        w = src_w
        h = round(w / target_ratio)
    fx, fy = focus
    left = min(max(round(fx * src_w - w / 2), 0), src_w - w)
    top = min(max(round(fy * src_h - h / 2), 0), src_h - h)
    return (left, top, left + w, top + h)


def _quality(dpi: int, min_dpi: int) -> str:
    if dpi >= GOOD_DPI:
        return "good"
    if dpi >= min_dpi:
        return "ok"
    return "low"


def _default_description(design_title: str, product: CatalogProduct) -> str:
    if product.description_template:
        return product.description_template.format(design=design_title, product=product.title)
    return (
        f"{design_title} on a {product.title.lower()}. "
        "Printed on demand and shipped by our print partner."
    )


def build_plan(
    product: CatalogProduct,
    image_path: Path | str,
    out_dir: Path | str,
    design_title: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[list[str]] = None,
    variant_ids: Optional[list[int]] = None,
    focus: tuple[float, float] = (0.5, 0.5),
    drop_low_dpi: bool = False,
) -> ProductPlan:
    """Plan a product: print files per placeholder group, DPI and prices."""
    image_path = Path(image_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sha = file_sha256(image_path)
    design_title = design_title or image_path.stem.replace("_", " ").replace("-", " ").strip().title()

    plan = ProductPlan(
        product=product,
        image_path=image_path,
        image_sha256=sha,
        title=f"{design_title} | {product.title}"[:140],
        description=description or _default_description(design_title, product),
        tags=list(dict.fromkeys((tags or []) + product.tags))[:13],
    )

    variants: list[Variant] = product.variants
    if variant_ids:
        wanted = set(int(v) for v in variant_ids)
        variants = [v for v in variants if v.id in wanted]
        missing = wanted - {v.id for v in variants}
        if missing:
            plan.errors.append(f"Variant ids not in catalog: {sorted(missing)}")
    if not variants:
        plan.errors.append("No variants selected")
        return plan

    # Group variants that share placeholder sizes.
    # Only print on the chosen positions (front by default; a tee also has
    # back, sleeves and neck placeholders that should stay empty).
    positions = set(product.print_positions)
    groups: dict[tuple, list[Variant]] = {}
    for v in variants:
        used = [p for p in v.placeholders if p.position in positions]
        if not used:
            plan.errors.append(
                f"Variant {v.id} has no print area named {sorted(positions)} in the catalog"
            )
            continue
        key = tuple(sorted(p.key for p in used))
        groups.setdefault(key, []).append(v)

    with Image.open(image_path) as im:
        im.load()
        src = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
    src_w, src_h = src.size
    has_alpha = src.mode == "RGBA" and src.getextrema()[3][0] < 255

    dropped: set[int] = set()
    for gvariants in groups.values():
        ids = [v.id for v in gvariants]
        for ph in [p for p in gvariants[0].placeholders if p.position in positions]:
            if product.fit == "contain":
                box = (0, 0, src_w, src_h)
                img_ratio, ph_ratio = src_w / src_h, ph.width / ph.height
                scale = 1.0 if img_ratio >= ph_ratio else img_ratio / ph_ratio
                dpi = int(PLACEHOLDER_DPI * src_w / (ph.width * scale))
            else:
                box = _crop_box(src_w, src_h, ph.width, ph.height, focus)
                scale = 1.0
                dpi = int(PLACEHOLDER_DPI * (box[2] - box[0]) / ph.width)
            q = _quality(dpi, product.min_dpi)
            sizes = ", ".join(v.title for v in gvariants[:4]) + ("…" if len(gvariants) > 4 else "")
            if q == "low" and drop_low_dpi:
                dropped.update(ids)
                plan.warnings.append(
                    f"Left out {sizes}: only {dpi} DPI, the image is too small for that size."
                )
                continue
            ext = "png" if has_alpha else "jpg"
            # Same crop -> same file, so identical crops are uploaded once.
            name = f"{sha[:12]}_{box[0]}-{box[1]}-{box[2]}-{box[3]}.{ext}"
            path = out_dir / name
            if not path.exists():
                crop = src.crop(box)
                if ext == "png":
                    crop.save(path, "PNG", optimize=True)
                else:
                    crop.convert("RGB").save(path, "JPEG", quality=92, optimize=True)
            if product.fit == "contain" and scale < 0.5:
                plan.warnings.append(
                    f"The design's shape differs a lot from the {ph.position} print area "
                    f"({ph.width}×{ph.height}); it will cover only about {round(scale * 100)}% "
                    "of its width. A wider design suits this product better."
                )
            pf = PrintFile(ph.position, ph, ids, path, box, scale, dpi, q)
            plan.print_files.append(pf)
            if q == "low":
                plan.errors.append(
                    f"{sizes}: only {dpi} DPI (needs {product.min_dpi}). The image is too "
                    f"small ({src_w}×{src_h}) for a {ph.width}×{ph.height} print area; "
                    "use a larger image or drop these sizes."
                )
            elif q == "ok":
                plan.warnings.append(f"{sizes}: {dpi} DPI, acceptable but not sharp up close.")

    if product.fit == "contain" and not has_alpha and product.key.startswith(("tshirt", "hoodie", "tank")):
        plan.warnings.append(
            "The design has no transparent background, so it prints as a rectangle on the shirt."
        )

    variants = [v for v in variants if v.id not in dropped]
    if not variants:
        plan.errors.append("Every size was left out for low resolution; use a larger image.")
    for v in variants:
        cost = v.cost_cents or product.estimated_cost_cents
        price = (
            retail_price_cents(cost, product.margin_percent, product.min_profit_cents, product.price_ending_cents)
            if cost
            else None
        )
        plan.variants.append(
            PlannedVariant(v.id, v.title, price, cost, price_is_estimate=v.cost_cents is None)
        )
    return plan
