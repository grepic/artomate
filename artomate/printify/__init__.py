"""Printify shop: catalog, product builder and a safe API client.

Everything here defaults to *dry run*: requests are written to
``exports/printify_dryrun/`` instead of being sent, so nothing can reach the
live shop until the owner switches to live mode on purpose.
"""

from artomate.printify.client import PrintifyClient, PrintifyError, DryRunNotAllowed

__all__ = ["PrintifyClient", "PrintifyError", "DryRunNotAllowed"]
