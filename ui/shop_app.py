"""Printify obchod – návrh → koncept → publikace.

Spuštění:  streamlit run ui/shop_app.py

Výchozí je zkušební režim: nic se neodesílá do Printify, požadavky se jen
zapíšou do exports/printify_dryrun/. Živý režim jde zapnout jen s tokenem,
ID obchodu a katalogem staženým z Printify, a i pak vytváří jen
nepublikované koncepty. Publikace je samostatný krok s potvrzením.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import streamlit as st
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from artomate.core.config import get_config
from artomate.printify.catalog import (
    CATALOG_FILE,
    PRODUCTS_FILE,
    load_catalog,
    sync_catalog,
)
from artomate.printify.client import PrintifyClient, PrintifyError
from artomate.printify.pricing import format_cents
from artomate.printify.service import ShopError, ShopService

st.set_page_config(page_title="Printify obchod", page_icon="🛍️", layout="wide")

st.markdown(
    """
<style>
.mode {padding:.6rem 1rem;border-radius:.5rem;font-weight:600;margin-bottom:.5rem}
.mode.dry {background:#e8f1fb;color:#0b4a8b;border:1px solid #b8d4f0}
.mode.live {background:#fdecea;color:#8a1c12;border:1px solid #f3b8b1}
.q-good {color:#1e7b34;font-weight:600}
.q-ok {color:#9a6700;font-weight:600}
.q-low {color:#b42318;font-weight:600}
</style>
""",
    unsafe_allow_html=True,
)

QUALITY_LABEL = {"good": "ostré", "ok": "přijatelné", "low": "málo"}
UPLOAD_DIR = Path("exports/shop_uploads")

# ---------------------------------------------------------------------------
# Sidebar: mode and catalog
# ---------------------------------------------------------------------------

config = get_config()
catalog = load_catalog()
has_token = bool(config.printify_api_token)
has_shop = bool(config.printify_shop_id)
can_go_live = has_token and has_shop and catalog.is_live_data

with st.sidebar:
    st.header("Režim")
    live = st.toggle(
        "Živý režim (posílá do Printify)",
        value=False,
        disabled=not can_go_live,
        help="Jde zapnout až s tokenem, ID obchodu a staženým katalogem.",
    )
    if live:
        st.markdown('<div class="mode live">Živý režim: koncepty vznikají ve tvém Printify obchodě</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="mode dry">Zkušební režim: nic se neodesílá</div>', unsafe_allow_html=True)

    st.subheader("Připravenost")
    st.write(("✅" if has_token else "⬜") + " Printify token")
    st.write(("✅" if has_shop else "⬜") + " ID obchodu")
    st.write(
        ("✅ Katalog z Printify " + (catalog.synced_at or ""))
        if catalog.is_live_data
        else "⬜ Katalog je jen ukázkový (vymyšlená ID a ceny)"
    )
    if not can_go_live:
        st.caption("Živý režim potřebuje všechny tři body. Návod je v README, sekce Printify obchod.")

client = PrintifyClient.from_config(config, dry_run=not live)
service = ShopService(client, catalog)

st.title("🛍️ Printify obchod")
tab_design, tab_drafts, tab_catalog, tab_log = st.tabs(
    ["1. Návrh a koncept", "2. Koncepty a publikace", "3. Katalog", "Záznam zkušebního režimu"]
)

# ---------------------------------------------------------------------------
# 1. Design -> plan -> draft
# ---------------------------------------------------------------------------

with tab_design:
    left, right = st.columns([1, 2])
    with left:
        upload = st.file_uploader("Obrázek návrhu", type=["png", "jpg", "jpeg", "webp"])
        demo = sorted(Path("examples").glob("*.png")) if Path("examples").exists() else []
        if upload is None and demo:
            pick = st.selectbox("…nebo ukázkový obrázek", ["(žádný)"] + [p.name for p in demo])
        else:
            pick = "(žádný)"
        design_title = st.text_input("Název návrhu", placeholder="např. Modrá vlna")
        keys = list(catalog.products)
        chosen = st.multiselect(
            "Produkty",
            keys,
            default=keys[:2],
            format_func=lambda k: catalog.products[k].title,
        )
        with st.expander("Ořez a kvalita"):
            fx = st.slider("Střed ořezu vodorovně", 0.0, 1.0, 0.5, 0.05)
            fy = st.slider("Střed ořezu svisle", 0.0, 1.0, 0.5, 0.05)
            drop_low = st.checkbox("Vynechat velikosti, na které je obrázek malý", value=True)

    image_path = None
    if upload is not None:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        image_path = UPLOAD_DIR / upload.name
        image_path.write_bytes(upload.getvalue())
    elif pick != "(žádný)":
        image_path = Path("examples") / pick

    with right:
        if image_path is None:
            st.info("Nahraj obrázek návrhu a vyber produkty. Uvidíš ořezy, kvalitu tisku a ceny dřív, než se cokoli pošle.")
        else:
            with Image.open(image_path) as im:
                st.caption(f"{image_path.name}: {im.width}×{im.height} px")
            plans = {}
            for key in chosen:
                plan = service.plan(
                    image_path,
                    key,
                    design_title=design_title or None,
                    focus=(fx, fy),
                    drop_low_dpi=drop_low,
                )
                plans[key] = plan
                st.subheader(plan.title)
                cols = st.columns(max(1, min(4, len(plan.print_files))))
                for col, pf in zip(cols, plan.print_files):
                    with col:
                        st.image(str(pf.path), width="stretch")
                        st.markdown(
                            f"Tisková plocha {pf.size_label}<br>"
                            f"{len(pf.variant_ids)} variant · {pf.dpi} DPI "
                            f'<span class="q-{pf.quality}">{QUALITY_LABEL[pf.quality]}</span>',
                            unsafe_allow_html=True,
                        )
                if plan.variants:
                    rows = [
                        {
                            "Varianta": v.title,
                            "Výroba": format_cents(v.cost_cents),
                            "Cena": format_cents(v.price_cents),
                            "": "odhad" if v.price_is_estimate else "",
                        }
                        for v in plan.variants
                    ]
                    st.dataframe(rows, hide_index=True, width="stretch")
                for w in plan.warnings:
                    st.warning(w)
                for e in plan.errors:
                    st.error(e)
                st.divider()

            ready = [k for k, p in plans.items() if p.ok]
            if plans:
                st.markdown(f"**Připraveno k vytvoření:** {len(ready)} z {len(plans)}")
                confirm = True
                if live:
                    confirm = st.checkbox(
                        "Rozumím: ve tvém Printify obchodě vzniknou NEPUBLIKOVANÉ koncepty. Zákazníci je neuvidí."
                    )
                label = "Vytvořit koncepty v Printify" if live else "Zkusit vytvoření (nic se neodešle)"
                if st.button(label, type="primary", disabled=not ready or not confirm):
                    for key in ready:
                        try:
                            res = service.create_draft(plans[key])
                        except (ShopError, PrintifyError) as exc:
                            st.error(f"{plans[key].title}: {exc}")
                            continue
                        if res.status == "exists":
                            st.info(f"{plans[key].title}: už existuje ({res.product_id}), nic se neposlalo.")
                        elif res.dry_run:
                            st.success(f"{plans[key].title}: zkušebně zapsáno, nic neodesláno ({res.product_id}).")
                        else:
                            st.success(f"{plans[key].title}: koncept vytvořen v Printify ({res.product_id}), zatím nepublikován.")

# ---------------------------------------------------------------------------
# 2. Drafts and publishing
# ---------------------------------------------------------------------------

STATE_LABEL = {
    "draft": "koncept",
    "creating": "vytváří se",
    "create_failed": "vytvoření selhalo",
    "publish_requested": "publikace odeslána",
}

with tab_drafts:
    entries = service.ledger.all()
    st.caption("Zkušební záznamy" if not live else "Koncepty v tvém Printify obchodě")
    if not entries:
        st.info("Zatím tu nic není. Koncepty vzniknou v první záložce.")
    for key, e in sorted(entries.items(), key=lambda kv: kv[1].get("updated_at", ""), reverse=True):
        with st.container(border=True):
            c1, c2 = st.columns([3, 2])
            with c1:
                st.markdown(f"**{e.get('title', key)}**")
                st.caption(f"{STATE_LABEL.get(e.get('state'), e.get('state'))} · {e.get('product_id', '–')} · {e.get('updated_at', '')}")
                prices = e.get("prices") or {}
                if prices:
                    st.caption("Ceny: " + ", ".join(sorted({format_cents(v) for v in prices.values()})))
                if e.get("error"):
                    st.error(e["error"])
            with c2:
                pid = e.get("product_id")
                if pid and e.get("state") == "draft":
                    ok = st.checkbox(
                        "Zkontroloval jsem koncept v Printify (náhledy, ceny)" if live else "Vyzkoušet publikaci",
                        key=f"ok-{key}",
                    )
                    if st.button("Publikovat" if live else "Zkusit publikaci", key=f"pub-{key}", disabled=not ok):
                        try:
                            res = service.publish(pid, confirm=True)
                            st.success("Zkušebně zapsáno, nic neodesláno." if res.get("_dry_run") else "Publikace odeslána do obchodu.")
                        except (ShopError, PrintifyError) as exc:
                            st.error(str(exc))

# ---------------------------------------------------------------------------
# 3. Catalog
# ---------------------------------------------------------------------------

with tab_catalog:
    if catalog.is_live_data:
        st.success(f"Katalog stažený z Printify {catalog.synced_at}.")
    else:
        st.warning(
            "Ukázkový katalog: ID variant a ceny výroby jsou vymyšlené, slouží jen pro zkoušení. "
            "Skutečný katalog stáhne tlačítko níže (jen čte, nic nemění)."
        )
    rows = []
    for key, p in catalog.products.items():
        areas = sorted({f"{ph.width}×{ph.height}" for v in p.variants for ph in v.placeholders if ph.position in p.print_positions})
        rows.append(
            {
                "Klíč": key,
                "Produkt": p.title,
                "Blueprint / tiskárna": f"{p.blueprint_id} / {p.print_provider_id}",
                "Variant": len(p.variants),
                "Tiskové plochy": ", ".join(areas),
                "Marže": f"{p.margin_percent:.0f} %",
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption(f"Co prodávat se nastavuje v {PRODUCTS_FILE}.")
    if st.button("Stáhnout katalog z Printify", disabled=not has_token):
        try:
            new_catalog, problems = sync_catalog(PrintifyClient.from_config(config, dry_run=True), PRODUCTS_FILE, CATALOG_FILE)
            st.success(f"Staženo {len(new_catalog.products)} produktů.")
            for msg in problems:
                st.error(msg)
        except PrintifyError as exc:
            st.error(str(exc))
    if not has_token:
        st.caption("Tlačítko potřebuje PRINTIFY_API_TOKEN v souboru .env.")

# ---------------------------------------------------------------------------
# Dry-run log
# ---------------------------------------------------------------------------

with tab_log:
    files = sorted(client.dryrun_dir.glob("*_*.json"), reverse=True) if client.dryrun_dir.exists() else []
    files = [f for f in files if f.name != "ledger.json"]
    st.caption(f"Co by se poslalo do Printify ({len(files)} požadavků). Složka {client.dryrun_dir}.")
    for f in files[:30]:
        rec = json.loads(f.read_text(encoding="utf-8"))
        with st.expander(f"{rec['method']} {rec['url'].replace('https://api.printify.com/v1', '')}"):
            st.json(rec["body"])
