"""`artomate shop ...` – the Printify shop from the command line.

Everything is a dry run unless you pass --live. Dry runs write the requests
they would send to exports/printify_dryrun/ so you can read them.
"""

from __future__ import annotations

from typing import Optional

import click
from rich.console import Console
from rich.table import Table

from artomate.printify.catalog import CATALOG_FILE, PRODUCTS_FILE, load_catalog, sync_catalog
from artomate.printify.client import PrintifyClient, PrintifyError
from artomate.printify.pricing import format_cents
from artomate.printify.service import ShopError, ShopService

console = Console()


def _client(live: bool) -> PrintifyClient:
    client = PrintifyClient.from_config(dry_run=not live)
    if live and not client.shop_id:
        raise click.ClickException("PRINTIFY_SHOP_ID is not set. Run `artomate shop shops` to find it.")
    return client


@click.group()
def shop():
    """Printify shop: catalog, drafts and publishing (dry run by default)."""


@shop.command("shops")
def shops_cmd():
    """List the shops your Printify token can see (read only)."""
    client = PrintifyClient.from_config(dry_run=True)
    if not client.has_token:
        raise click.ClickException("Set PRINTIFY_API_TOKEN in .env first.")
    table = Table("id", "title", "sales channel")
    for s in client.get_shops():
        table.add_row(str(s.get("id")), s.get("title", ""), s.get("sales_channel", ""))
    console.print(table)


@shop.command("catalog-sync")
@click.option("--only", multiple=True, help="Sync only these product keys")
def catalog_sync_cmd(only):
    """Fetch real variants for data/printify_products.json (read only)."""
    client = PrintifyClient.from_config(dry_run=True)
    if not client.has_token:
        raise click.ClickException("Set PRINTIFY_API_TOKEN in .env first.")
    catalog, problems = sync_catalog(client, PRODUCTS_FILE, CATALOG_FILE, list(only) or None)
    for key, p in catalog.products.items():
        console.print(f"[green]✓[/] {key}: {p.blueprint_title} by {p.provider_title}, {len(p.variants)} variants")
    for msg in problems:
        console.print(f"[red]✗[/] {msg}")
    console.print(f"Written to {CATALOG_FILE}")


@shop.command("catalog")
def catalog_cmd():
    """Show the products the shop can make."""
    catalog = load_catalog()
    label = "synced from Printify " + (catalog.synced_at or "") if catalog.is_live_data else "SAMPLE (not real)"
    console.print(f"Catalog: {label}")
    table = Table("key", "product", "variants", "print areas", "margin")
    for key, p in catalog.products.items():
        areas = sorted({f"{ph.width}×{ph.height}" for v in p.variants for ph in v.placeholders if ph.position in p.print_positions})
        table.add_row(key, p.title, str(len(p.variants)), ", ".join(areas[:4]), f"{p.margin_percent:.0f}%")
    console.print(table)


def _print_plan(plan) -> None:
    console.print(f"[bold]{plan.title}[/]")
    table = Table("print area", "variants", "DPI", "quality", "file")
    for pf in plan.print_files:
        color = {"good": "green", "ok": "yellow", "low": "red"}[pf.quality]
        table.add_row(pf.size_label, str(len(pf.variant_ids)), str(pf.dpi), f"[{color}]{pf.quality}[/]", pf.path.name)
    console.print(table)
    prices = Table("variant", "price", "")
    for v in plan.variants[:12]:
        prices.add_row(v.title, format_cents(v.price_cents), "estimate" if v.price_is_estimate else "")
    console.print(prices)
    for w in plan.warnings:
        console.print(f"[yellow]! {w}[/]")
    for e in plan.errors:
        console.print(f"[red]✗ {e}[/]")


@shop.command("plan")
@click.argument("image", type=click.Path(exists=True, dir_okay=False))
@click.option("--product", "product_key", required=True, help="Product key (see `artomate shop catalog`)")
@click.option("--title", help="Design title (default: from the file name)")
@click.option("--drop-low-dpi", is_flag=True, help="Leave out sizes the image is too small for")
def plan_cmd(image, product_key, title, drop_low_dpi):
    """Make and check print files for IMAGE. Sends nothing."""
    svc = ShopService(PrintifyClient.from_config(dry_run=True))
    plan = svc.plan(image, product_key, design_title=title, drop_low_dpi=drop_low_dpi)
    _print_plan(plan)


@shop.command("create")
@click.argument("image", type=click.Path(exists=True, dir_okay=False))
@click.option("--product", "product_key", required=True)
@click.option("--title")
@click.option("--drop-low-dpi", is_flag=True)
@click.option("--live", is_flag=True, help="Really create the draft in Printify (unpublished)")
@click.option("--public-base-url", help="HTTPS folder where big print files are reachable")
def create_cmd(image, product_key, title, drop_low_dpi, live, public_base_url):
    """Create IMAGE as an unpublished draft product. Dry run unless --live."""
    svc = ShopService(_client(live), public_base_url=public_base_url)
    plan = svc.plan(image, product_key, design_title=title, drop_low_dpi=drop_low_dpi)
    _print_plan(plan)
    if not plan.ok:
        raise click.ClickException("Fix the errors above first.")
    if live:
        click.confirm(
            f"Create '{plan.title}' as an UNPUBLISHED draft in your Printify shop?", abort=True
        )
    try:
        res = svc.create_draft(plan)
    except (ShopError, PrintifyError) as exc:
        raise click.ClickException(str(exc)) from exc
    for m in res.messages:
        console.print(m)
    mode = "dry run, nothing sent" if res.dry_run else "draft in Printify, not published"
    console.print(f"[green]{res.status}[/]: product {res.product_id} ({mode})")


@shop.command("publish")
@click.argument("product_id")
@click.option("--live", is_flag=True)
@click.option("--yes", is_flag=True, help="Skip the confirmation question")
def publish_cmd(product_id, live, yes):
    """Publish a draft to the connected store (Etsy/Shopify/…)."""
    if live and not yes:
        click.confirm(f"Publish product {product_id} to your live store? Buyers will see it.", abort=True)
    svc = ShopService(_client(live))
    res = svc.publish(product_id, confirm=True)
    console.print("dry run, nothing sent" if res.get("_dry_run") else "Publish requested.")


@shop.command("status")
@click.option("--live", is_flag=True, help="Show the live ledger instead of the dry-run one")
def status_cmd(live):
    """What this tool created, from its own ledger."""
    svc = ShopService(PrintifyClient.from_config(dry_run=not live) if not live else _client(True))
    table = Table("design:product", "state", "product id", "title")
    for key, e in svc.ledger.all().items():
        table.add_row(key, e.get("state", ""), str(e.get("product_id", "")), e.get("title", ""))
    console.print(table)
