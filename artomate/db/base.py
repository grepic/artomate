"""Shared declarative base.

Several utility modules import ``Base`` from here; the real definition lives in
``artomate.db.models`` so that every table is registered on one metadata object.
"""

from artomate.db.models import Base

__all__ = ["Base"]
