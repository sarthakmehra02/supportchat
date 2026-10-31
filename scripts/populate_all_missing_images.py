#!/usr/bin/env python3
"""Deprecated image generator.

The previous version created cropped duplicates and associated unrelated
Wikimedia images with product SKUs. This command is intentionally disabled.
"""

if __name__ == "__main__":
    raise SystemExit(
        "Image population is disabled: generated crops are not independent "
        "product references. Use reviewed catalog photos instead."
    )
