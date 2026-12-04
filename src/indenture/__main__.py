"""Module entrypoint for ``python -m indenture``."""

from __future__ import annotations

import sys

from indenture.cli import main

if __name__ == "__main__":
    sys.exit(main())
