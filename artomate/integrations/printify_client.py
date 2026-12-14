"""Compatibility import. The Printify client now lives in ``artomate.printify``.

The previous client here sent image uploads as multipart (Printify expects
JSON), sent string values when publishing, and retried product creation,
which could create duplicates. It has been replaced.
"""

from artomate.printify.client import DryRunNotAllowed, PrintifyClient, PrintifyError

__all__ = ["DryRunNotAllowed", "PrintifyClient", "PrintifyError", "get_printify_client"]


def get_printify_client(dry_run: bool | None = None) -> PrintifyClient:
    """Client from config. Dry run unless PRINTIFY_LIVE=true (or dry_run=False)."""
    from artomate.core.config import get_config

    config = get_config()
    if dry_run is None:
        dry_run = not config.printify_live
    return PrintifyClient.from_config(config, dry_run=dry_run)
