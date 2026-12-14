"""Printify shop: client, catalog, builder, pricing and service.

No network: HTTP goes to a fake session that records every request.
"""

import json
from pathlib import Path

import pytest
from PIL import Image

from artomate.printify.catalog import load_catalog, sync_catalog
from artomate.printify.client import DryRunNotAllowed, PrintifyClient, PrintifyError
from artomate.printify.ledger import Ledger
from artomate.printify.pricing import retail_price_cents
from artomate.printify.service import ShopError, ShopService

REPO = Path(__file__).resolve().parents[1]
SAMPLE = REPO / "data" / "printify_catalog.sample.json"
PRODUCTS = REPO / "data" / "printify_products.json"


class FakeResponse:
    def __init__(self, status=200, data=None, headers=None):
        self.status_code = status
        self._data = data if data is not None else {}
        self.headers = headers or {}
        self.content = b"x" if data is not None else b""
        self.text = json.dumps(self._data)

    def json(self):
        return self._data


class FakeSession:
    """Answers from a list of (method, url-suffix, response) rules, in order."""

    def __init__(self, rules):
        self.rules = list(rules)
        self.calls = []

    def request(self, method, url, json=None, params=None, headers=None, timeout=None):
        self.calls.append({"method": method, "url": url, "json": json, "headers": headers})
        for i, (m, suffix, resp) in enumerate(self.rules):
            if m == method and url.endswith(suffix):
                if isinstance(resp, list):
                    out = resp.pop(0)
                    if not resp:
                        self.rules.pop(i)
                    return out
                return resp
        raise AssertionError(f"unexpected {method} {url}")


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("artomate.printify.client.time.sleep", lambda s: None)


@pytest.fixture
def design(tmp_path):
    path = tmp_path / "blue_wave.png"
    Image.new("RGB", (2400, 3600), (20, 60, 120)).save(path)
    return path


@pytest.fixture
def sample_catalog():
    return load_catalog(SAMPLE)


def live_catalog(tmp_path):
    raw = json.loads(SAMPLE.read_text())
    raw["meta"]["source"] = "printify"
    p = tmp_path / "printify_catalog.json"
    p.write_text(json.dumps(raw))
    return load_catalog(p)


# ---------------------------------------------------------------- pricing


def test_price_margin_and_ending():
    assert retail_price_cents(1200, 60, 500, 99) == 1999  # 19.20 -> 19.99
    assert retail_price_cents(550, 80, 500, 99) == 1099  # min profit wins: 10.50 -> 10.99
    assert retail_price_cents(1000, 0, 0, 0) == 1000


# ---------------------------------------------------------------- client


def test_upload_uses_json_base64_body(tmp_path, design):
    session = FakeSession([("POST", "/uploads/images.json", FakeResponse(200, {"id": "u1"}))])
    client = PrintifyClient("tok", 1, dry_run=False, session=session)
    assert client.upload_image("a.png", path=design)["id"] == "u1"
    body = session.calls[0]["json"]
    assert set(body) == {"file_name", "contents"}
    assert session.calls[0]["headers"]["Authorization"] == "Bearer tok"


def test_upload_rejects_big_base64(tmp_path):
    big = tmp_path / "big.bin"
    big.write_bytes(b"0" * (5 * 1024 * 1024))
    client = PrintifyClient("tok", 1, dry_run=False, session=FakeSession([]))
    with pytest.raises(PrintifyError, match="url="):
        client.upload_image("big.png", path=big)


def test_publish_sends_booleans():
    session = FakeSession([("POST", "/products/p1/publish.json", FakeResponse(200, {}))])
    PrintifyClient("tok", 7, dry_run=False, session=session).publish_product("p1")
    body = session.calls[0]["json"]
    assert body["title"] is True and body["keyFeatures"] is True
    assert all(isinstance(v, bool) for v in body.values())


def test_post_create_is_not_retried():
    session = FakeSession([("POST", "/shops/7/products.json", FakeResponse(503, {"error": "busy"}))])
    client = PrintifyClient("tok", 7, dry_run=False, session=session)
    with pytest.raises(PrintifyError) as err:
        client.create_product({"title": "x"})
    assert err.value.status == 503
    assert len(session.calls) == 1


def test_get_is_retried_on_429():
    session = FakeSession(
        [("GET", "/shops.json", [FakeResponse(429, {}), FakeResponse(200, [{"id": 7, "title": "My shop"}])])]
    )
    shops = PrintifyClient("tok", dry_run=False, session=session).get_shops()
    assert shops[0]["id"] == 7
    assert len(session.calls) == 2


def test_dry_run_writes_files_and_sends_nothing(tmp_path):
    session = FakeSession([])
    client = PrintifyClient(None, None, dry_run=True, dryrun_dir=tmp_path, session=session)
    res = client.create_product({"title": "x"})
    assert res["_dry_run"] and res["id"].startswith("dryrun-product-")
    client.publish_product("p1")
    client.delete_product("p1")
    assert session.calls == []
    assert len(list(tmp_path.glob("*.json"))) == 3


def test_reads_without_token_raise():
    with pytest.raises(DryRunNotAllowed):
        PrintifyClient(None, dry_run=True, session=FakeSession([])).get_shops()


def test_live_needs_token():
    with pytest.raises(ValueError):
        PrintifyClient(None, 1, dry_run=False)


# ---------------------------------------------------------------- catalog sync


class FakeCatalogClient:
    def get_blueprint(self, bp):
        return {"id": bp, "title": f"Blueprint {bp}"}

    def get_print_providers(self, bp):
        return [{"id": 99, "title": "Printful"}] if bp != 68 else [{"id": 1, "title": "Other"}]

    def get_variants(self, bp, pp):
        return [
            {"id": 1, "title": "Black / S", "options": {"color": "Black", "size": "S"},
             "placeholders": [{"position": "front", "width": 4500, "height": 5400},
                              {"position": "back", "width": 4500, "height": 5400}]},
            {"id": 2, "title": "Pink / S", "options": {"color": "Pink", "size": "S"},
             "placeholders": [{"position": "front", "width": 4500, "height": 5400}]},
            {"id": 3, "title": "12″ x 18″", "options": {"size": "12″ x 18″"},
             "placeholders": [{"position": "front", "width": 3600, "height": 5400}]},
        ]


def test_sync_filters_variants_and_reports_wrong_provider(tmp_path):
    out = tmp_path / "cat.json"
    catalog, problems = sync_catalog(FakeCatalogClient(), PRODUCTS, out)
    assert catalog.is_live_data
    assert "mug_11oz" not in catalog.products
    assert any("mug_11oz" in p and "1 Other" in p for p in problems)
    tee = catalog.get("tshirt_unisex")
    assert [v.id for v in tee.variants] == [1]  # Pink filtered out
    assert [v.id for v in catalog.get("poster_matte").variants] == [3]


# ---------------------------------------------------------------- builder


def test_plan_groups_variants_and_checks_dpi(tmp_path, design, sample_catalog):
    svc = ShopService(PrintifyClient(dry_run=True, dryrun_dir=tmp_path / "dry"),
                      sample_catalog, Ledger(tmp_path / "l.json"), tmp_path / "pf")
    tee = svc.plan(design, "tshirt_unisex")
    assert tee.ok
    assert len(tee.print_files) == 1 and len(tee.print_files[0].variant_ids) == 10
    poster = svc.plan(design, "poster_matte")
    assert not poster.ok and any("DPI" in e for e in poster.errors)
    poster = svc.plan(design, "poster_matte", drop_low_dpi=True)
    assert poster.ok and [v.title for v in poster.variants] == ["12″ x 18″"]
    payload = poster.to_payload({str(pf.path): "img1" for pf in poster.print_files})
    assert payload["print_areas"][0]["placeholders"][0]["images"][0]["id"] == "img1"
    assert payload["variants"][0]["price"] == retail_price_cents(1100, 60, 500, 99)


def test_back_placeholder_left_empty(tmp_path, design):
    catalog, _ = sync_catalog(FakeCatalogClient(), PRODUCTS, tmp_path / "c.json")
    svc = ShopService(PrintifyClient(dry_run=True, dryrun_dir=tmp_path / "d"),
                      catalog, Ledger(tmp_path / "l.json"), tmp_path / "pf")
    plan = svc.plan(design, "tshirt_unisex")
    assert [pf.position for pf in plan.print_files] == ["front"]


# ---------------------------------------------------------------- service


def test_dry_run_draft_is_idempotent(tmp_path, design, sample_catalog):
    svc = ShopService(PrintifyClient(dry_run=True, dryrun_dir=tmp_path / "dry"),
                      sample_catalog, Ledger(tmp_path / "l.json"), tmp_path / "pf")
    plan = svc.plan(design, "mug_11oz")
    first = svc.create_draft(plan)
    again = svc.create_draft(plan)
    assert first.status == "dry_run"
    assert again.status == "exists" and again.product_id == first.product_id


def test_live_refuses_sample_catalog(tmp_path, design, sample_catalog):
    client = PrintifyClient("tok", 7, dry_run=False, session=FakeSession([]))
    svc = ShopService(client, sample_catalog, Ledger(tmp_path / "l.json"), tmp_path / "pf")
    with pytest.raises(ShopError, match="ukázkového"):
        svc.create_draft(svc.plan(design, "mug_11oz"))


def test_live_draft_uploads_creates_and_reprices(tmp_path, design):
    catalog = live_catalog(tmp_path)
    session = FakeSession([
        ("POST", "/uploads/images.json", FakeResponse(200, {"id": "img9"})),
        ("POST", "/shops/7/products.json", FakeResponse(200, {"id": "prod1"})),
        ("GET", "/shops/7/products/prod1.json",
         FakeResponse(200, {"id": "prod1", "variants": [{"id": 940001, "cost": 612}]})),
        ("PUT", "/shops/7/products/prod1.json", FakeResponse(200, {"id": "prod1"})),
    ])
    svc = ShopService(PrintifyClient("tok", 7, dry_run=False, session=session),
                      catalog, Ledger(tmp_path / "l.json"), tmp_path / "pf")
    res = svc.create_draft(svc.plan(design, "mug_11oz"))
    assert res.status == "created" and res.product_id == "prod1"
    assert res.prices == {940001: retail_price_cents(612, 80, 500, 99)}
    methods = [c["method"] for c in session.calls]
    assert methods == ["POST", "POST", "GET", "PUT"]
    assert "publish" not in " ".join(c["url"] for c in session.calls)


def test_publish_needs_confirmation(tmp_path, sample_catalog):
    svc = ShopService(PrintifyClient(dry_run=True, dryrun_dir=tmp_path),
                      sample_catalog, Ledger(tmp_path / "l.json"), tmp_path / "pf")
    with pytest.raises(ShopError):
        svc.publish("p1")
    assert svc.publish("p1", confirm=True)["_dry_run"]


# ---------------------------------------------------------------- pipeline adapter


def test_worker_creates_dry_run_product_row(test_db, test_config, tmp_path, design, monkeypatch, sample_catalog):
    from artomate.db.models import Asset, AssetType, Job, Product
    from artomate.workers.printify_worker import PrintifyWorker

    monkeypatch.chdir(tmp_path)
    with test_db.session_scope() as s:
        job = Job(theme="blue wave", input_source="manual", keywords=["ocean"])
        s.add(job)
        s.flush()
        asset = Asset(job_id=job.id, asset_type=AssetType.HERO, storage_path=str(design))
        s.add(asset)
        s.flush()
    worker = PrintifyWorker(test_config, live=False)
    worker.service.catalog = sample_catalog
    rows = worker.create_product_for_job(job, asset, ["mug", "poster"])
    assert {r.printify_status for r in rows} == {"dry_run"}
    assert rows[0].printify_product_id.startswith("dryrun-product-")
    with test_db.session_scope() as s:
        assert s.query(Product).count() == 2
    with pytest.raises(Exception):
        worker.publish_product(rows[0])  # needs confirm=True
