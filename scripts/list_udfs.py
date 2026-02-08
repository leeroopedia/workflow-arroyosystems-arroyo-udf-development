#!/usr/bin/env python3
"""
List all registered UDFs from the Arroyo API.

Usage:
    python scripts/list_udfs.py --api-url http://localhost:8000
    python scripts/list_udfs.py --api-url http://localhost:8000 --json
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.api.udf_client import ArroyoUdfClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--api-url",
        required=True,
        help="Arroyo API base URL",
    )
    parser.add_argument(
        "--api-token",
        default=None,
        help="Bearer token for Arroyo API authentication",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON",
    )
    args = parser.parse_args()

    client = ArroyoUdfClient(api_url=args.api_url, api_token=args.api_token)
    udfs = client.list_udfs()

    if args.json:
        print(
            json.dumps(
                [
                    {
                        "id": u.id,
                        "name": u.name,
                        "language": u.language,
                        "description": u.description,
                        "created_at": u.created_at,
                    }
                    for u in udfs
                ],
                indent=2,
            )
        )
    else:
        if not udfs:
            logger.info("No UDFs registered.")
            return

        logger.info("Registered UDFs (%d):", len(udfs))
        logger.info("%-36s  %-20s  %-8s  %s", "ID", "Name", "Language", "Description")
        logger.info("-" * 90)
        for udf in udfs:
            logger.info(
                "%-36s  %-20s  %-8s  %s",
                udf.id,
                udf.name,
                udf.language,
                udf.description[:40] if udf.description else "",
            )


if __name__ == "__main__":
    main()
