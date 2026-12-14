"""Printify REST API v1 client with a built-in dry-run mode.

Design rules (see ROZBOR.md, section A):

* Images are uploaded with a JSON body: ``{"file_name", "url"}`` or
  ``{"file_name", "contents": <base64>}``. Base64 is only accepted for small
  files, so larger files must be reachable by URL.
* Publishing sends booleans (``{"title": true, ...}``), not strings.
* Only safe requests (GET, and PUT which is idempotent) are retried. A POST
  that creates a product is never retried automatically, because a timeout
  after the server accepted it would otherwise create a duplicate.
* ``get_shops`` and the catalog endpoints do not need a shop id.
* In dry-run mode every write is recorded as a JSON file and a fake id is
  returned. Catalog reads in dry-run mode need a token (they are reads), and
  without one they raise ``DryRunNotAllowed`` so the caller can fall back to
  the local catalog file.
"""

from __future__ import annotations

import base64
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import requests
from loguru import logger

BASE_URL = "https://api.printify.com/v1"
# Printify rejects base64 uploads above roughly 5 MB; stay well under it.
MAX_BASE64_BYTES = 4 * 1024 * 1024
DEFAULT_DRYRUN_DIR = Path("exports/printify_dryrun")
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class PrintifyError(RuntimeError):
    """A Printify API call failed."""

    def __init__(self, message: str, status: Optional[int] = None, body: Any = None):
        super().__init__(message)
        self.status = status
        self.body = body


class DryRunNotAllowed(PrintifyError):
    """The call needs the live API (a token) and the client has none."""


class PrintifyClient:
    """Minimal, explicit Printify client.

    Args:
        api_token: Personal access token from Printify (Account > Connections).
        shop_id: Shop to write to. Only needed for shop endpoints.
        dry_run: When True (the default) nothing is written to Printify.
        dryrun_dir: Where dry-run request files go.
        session: Optional ``requests.Session`` (tests inject a fake one).
        max_retries: Retries for GET/PUT on 429/5xx and connection errors.
    """

    def __init__(
        self,
        api_token: Optional[str] = None,
        shop_id: Optional[int | str] = None,
        dry_run: bool = True,
        dryrun_dir: Path | str = DEFAULT_DRYRUN_DIR,
        session: Optional[requests.Session] = None,
        max_retries: int = 3,
        timeout: int = 30,
        user_agent: str = "artomate-printify/2.0",
    ):
        self.api_token = api_token
        self.shop_id = str(shop_id) if shop_id else None
        self.dry_run = dry_run
        self.dryrun_dir = Path(dryrun_dir)
        self.max_retries = max_retries
        self.timeout = timeout
        self.session = session or requests.Session()
        self._headers = {"User-Agent": user_agent}
        if api_token:
            self._headers["Authorization"] = f"Bearer {api_token}"
        if not dry_run and not api_token:
            raise ValueError("Live mode needs a Printify API token")

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    @classmethod
    def from_config(cls, config=None, dry_run: Optional[bool] = None, **kwargs) -> "PrintifyClient":
        """Build a client from ``Config``. Dry run unless asked otherwise."""
        if config is None:
            from artomate.core.config import get_config

            config = get_config()
        return cls(
            api_token=config.printify_api_token,
            shop_id=config.printify_shop_id,
            dry_run=True if dry_run is None else dry_run,
            timeout=getattr(config, "printify_api_timeout", 30),
            **kwargs,
        )

    @property
    def has_token(self) -> bool:
        return bool(self.api_token)

    # ------------------------------------------------------------------
    # Low level
    # ------------------------------------------------------------------

    def _shop_path(self, suffix: str) -> str:
        if not self.shop_id:
            if self.dry_run:
                return f"/shops/{{shop_id}}{suffix}"
            raise PrintifyError("Printify shop id is not configured (PRINTIFY_SHOP_ID)")
        return f"/shops/{self.shop_id}{suffix}"

    def _record_dry_run(self, method: str, endpoint: str, body: Any) -> Path:
        self.dryrun_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        name = endpoint.strip("/").replace("/", "_").replace(".json", "")
        path = self.dryrun_dir / f"{stamp}_{method}_{name}.json"
        record = {"method": method, "url": f"{BASE_URL}{endpoint}", "body": body}
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        logger.info(f"[dry-run] {method} {endpoint} -> {path}")
        return path

    def _request(
        self,
        method: str,
        endpoint: str,
        body: Optional[dict] = None,
        params: Optional[dict] = None,
    ) -> Any:
        """Send one request. Retries only GET and PUT."""
        if not self.api_token:
            raise DryRunNotAllowed(
                f"{method} {endpoint} needs a Printify API token", status=None
            )
        url = f"{BASE_URL}{endpoint}"
        retryable = method in ("GET", "PUT")
        attempts = (self.max_retries + 1) if retryable else 1
        last_error: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                resp = self.session.request(
                    method,
                    url,
                    json=body,
                    params=params,
                    headers=self._headers,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:  # connection, timeout
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                raise PrintifyError(f"{method} {endpoint} failed: {exc}") from exc

            if resp.status_code in RETRYABLE_STATUS and attempt + 1 < attempts:
                wait = float(resp.headers.get("Retry-After", 2 ** attempt))
                time.sleep(min(wait, 30))
                continue
            if resp.status_code >= 400:
                try:
                    detail = resp.json()
                except ValueError:
                    detail = resp.text
                raise PrintifyError(
                    f"{method} {endpoint} -> HTTP {resp.status_code}: {detail}",
                    status=resp.status_code,
                    body=detail,
                )
            if not resp.content:
                return {}
            return resp.json()
        raise PrintifyError(f"{method} {endpoint} failed: {last_error}")

    def _write(self, method: str, endpoint: str, body: Optional[dict], fake: dict) -> Any:
        """A request that changes the shop. Recorded instead of sent in dry run."""
        if self.dry_run:
            path = self._record_dry_run(method, endpoint, body)
            return {**fake, "_dry_run": True, "_dry_run_file": str(path)}
        return self._request(method, endpoint, body=body)

    # ------------------------------------------------------------------
    # Account / catalog (reads)
    # ------------------------------------------------------------------

    def get_shops(self) -> list[dict]:
        return self._request("GET", "/shops.json")

    def list_blueprints(self) -> list[dict]:
        return self._request("GET", "/catalog/blueprints.json")

    def get_blueprint(self, blueprint_id: int) -> dict:
        return self._request("GET", f"/catalog/blueprints/{blueprint_id}.json")

    def get_print_providers(self, blueprint_id: int) -> list[dict]:
        return self._request("GET", f"/catalog/blueprints/{blueprint_id}/print_providers.json")

    def get_variants(self, blueprint_id: int, print_provider_id: int) -> list[dict]:
        data = self._request(
            "GET",
            f"/catalog/blueprints/{blueprint_id}/print_providers/{print_provider_id}/variants.json",
            params={"show-out-of-stock": 0},
        )
        return data.get("variants", data) if isinstance(data, dict) else data

    def get_shipping(self, blueprint_id: int, print_provider_id: int) -> dict:
        return self._request(
            "GET",
            f"/catalog/blueprints/{blueprint_id}/print_providers/{print_provider_id}/shipping.json",
        )

    # ------------------------------------------------------------------
    # Uploads
    # ------------------------------------------------------------------

    def upload_image(
        self,
        file_name: str,
        url: Optional[str] = None,
        path: Optional[Path | str] = None,
    ) -> dict:
        """Upload an image to the media library.

        Give either a public ``url`` (any size) or a local ``path`` (sent as
        base64, so it must be small). Returns Printify's upload record with
        ``id``, ``width``, ``height``.
        """
        if bool(url) == bool(path):
            raise ValueError("Give exactly one of url= or path=")
        if url:
            body: dict[str, Any] = {"file_name": file_name, "url": url}
            preview = body
        else:
            data = Path(path).read_bytes()
            if len(data) > MAX_BASE64_BYTES:
                raise PrintifyError(
                    f"{file_name} is {len(data) / 1e6:.1f} MB; Printify only accepts "
                    f"base64 uploads under ~5 MB. Host the file and pass url= instead."
                )
            body = {"file_name": file_name, "contents": base64.b64encode(data).decode("ascii")}
            preview = {"file_name": file_name, "contents": f"<base64 {len(data)} bytes of {path}>"}

        if self.dry_run:
            rec = self._record_dry_run("POST", "/uploads/images.json", preview)
            width = height = None
            if path:
                try:
                    from PIL import Image

                    with Image.open(path) as im:
                        width, height = im.size
                except Exception:  # pragma: no cover - preview only
                    pass
            return {
                "id": f"dryrun-upload-{uuid.uuid4().hex[:12]}",
                "file_name": file_name,
                "width": width,
                "height": height,
                "_dry_run": True,
                "_dry_run_file": str(rec),
            }
        return self._request("POST", "/uploads/images.json", body=body)

    # ------------------------------------------------------------------
    # Products
    # ------------------------------------------------------------------

    def list_products(self, page: int = 1, limit: int = 50) -> dict:
        return self._request("GET", self._shop_path("/products.json"), params={"page": page, "limit": limit})

    def get_product(self, product_id: str) -> dict:
        return self._request("GET", self._shop_path(f"/products/{product_id}.json"))

    def create_product(self, payload: dict) -> dict:
        """Create a product. It stays unpublished (a draft) in Printify.

        Never retried automatically: check ``list_products`` before trying
        again after a timeout.
        """
        return self._write(
            "POST",
            self._shop_path("/products.json"),
            payload,
            fake={"id": f"dryrun-product-{uuid.uuid4().hex[:12]}", "title": payload.get("title")},
        )

    def update_product(self, product_id: str, payload: dict) -> dict:
        return self._write(
            "PUT", self._shop_path(f"/products/{product_id}.json"), payload, fake={"id": product_id}
        )

    def publish_product(
        self,
        product_id: str,
        title: bool = True,
        description: bool = True,
        images: bool = True,
        variants: bool = True,
        tags: bool = True,
        key_features: bool = True,
        shipping_template: bool = True,
    ) -> dict:
        """Ask Printify to push the product to the connected sales channel."""
        body = {
            "title": title,
            "description": description,
            "images": images,
            "variants": variants,
            "tags": tags,
            "keyFeatures": key_features,
            "shipping_template": shipping_template,
        }
        return self._write(
            "POST", self._shop_path(f"/products/{product_id}/publish.json"), body, fake={"id": product_id}
        )

    def delete_product(self, product_id: str) -> dict:
        return self._write(
            "DELETE", self._shop_path(f"/products/{product_id}.json"), None, fake={"id": product_id}
        )
