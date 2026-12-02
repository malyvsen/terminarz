"""CMUJ department source catalog and parsers."""

from .catalog import Catalog, CatalogEntry, load_catalog
from .downloading import MissingLocalFileError, UnsafePathError, fetch
from .weeks import TeachingWeeks, UnknownWeekError, load_weeks

__all__ = [
    "Catalog",
    "CatalogEntry",
    "MissingLocalFileError",
    "TeachingWeeks",
    "UnknownWeekError",
    "UnsafePathError",
    "fetch",
    "load_catalog",
    "load_weeks",
]
