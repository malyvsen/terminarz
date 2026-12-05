"""One-time passcodes for manual logins."""

from .cli import main
from .generate import generate_code

__all__ = ["generate_code", "main"]
