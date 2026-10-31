#!/usr/bin/env python3
"""Deprecated image downloader.

The former downloader mapped unrelated generic photos to product SKUs and
could upload those mismatches to the database. Catalog reference images are
now curated locally; this command intentionally performs no downloads or DB
writes. Add only reviewed, product-specific sources before re-enabling it.
"""

if __name__ == "__main__":
    raise SystemExit(
        "Image fetching is disabled: the old source map contained mismatched "
        "products. Use the reviewed local catalog photos instead."
    )
