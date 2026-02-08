#!/usr/bin/env python3
"""
Compile and register a UDF with the Arroyo API.

Submits UDF source code to the Arroyo API, which compiles it (for Rust)
and stores it as a globally available function for SQL queries.

Usage:
    python scripts/register_udf.py examples/rust_udfs/sync_scalar.rs \\
        --api-url http://localhost:8000

    python scripts/register_udf.py examples/python_udfs/scalar_udf.py \\
        --language python --api-url http://localhost:8000

    python scripts/register_udf.py my_udf.rs \\
        --api-url http://localhost:8000 \\
        --description "Custom JSON parser for log events"
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.api.udf_client import ArroyoUdfClient
from src.parsing.udf_parser import UdfLanguage

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def detect_language(file_path: Path) -> str:
    """Detect UDF language from file extension."""
    suffix = file_path.suffix.lower()
    if suffix == ".rs":
        return "rust"
    elif suffix == ".py":
        return "python"
    else:
        raise ValueError(f"Cannot detect language from extension: {suffix}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "source_file",
        type=Path,
        help="Path to the UDF source file (.rs or .py)",
    )
    parser.add_argument(
        "--api-url",
        required=True,
        help="Arroyo API base URL (e.g. http://localhost:8000)",
    )
    parser.add_argument(
        "--api-token",
        default=None,
        help="Bearer token for Arroyo API authentication",
    )
    parser.add_argument(
        "--language",
        choices=["rust", "python"],
        default=None,
        help="UDF language (auto-detected from extension if omitted)",
    )
    parser.add_argument(
        "--prefix",
        default="",
        help="SQL namespace prefix for the UDF",
    )
    parser.add_argument(
        "--description",
        default="",
        help="Human-readable description of the UDF",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Only validate, do not register",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON",
    )
    args = parser.parse_args()

    if not args.source_file.exists():
        logger.error("File not found: %s", args.source_file)
        sys.exit(1)

    definition = args.source_file.read_text()
    language = args.language or detect_language(args.source_file)
    client = ArroyoUdfClient(api_url=args.api_url, api_token=args.api_token)

    if args.validate_only:
        logger.info("Validating %s UDF from %s...", language, args.source_file)
        result = client.validate(definition, language)
        if result.is_valid:
            logger.info("Validation passed: function name = %s", result.udf_name)
        else:
            logger.error("Validation failed:")
            for err in result.errors:
                logger.error("  %s", err)
            sys.exit(1)
        return

    logger.info("Compiling and registering %s UDF from %s...", language, args.source_file)
    try:
        udf = client.create(
            definition=definition,
            language=language,
            prefix=args.prefix,
            description=args.description,
        )
    except Exception as e:
        logger.error("Registration failed: %s", e)
        sys.exit(1)

    if args.json:
        print(
            json.dumps(
                {
                    "id": udf.id,
                    "name": udf.name,
                    "language": udf.language,
                    "dylib_url": udf.dylib_url,
                    "created_at": udf.created_at,
                },
                indent=2,
            )
        )
    else:
        logger.info("UDF registered successfully:")
        logger.info("  ID:        %s", udf.id)
        logger.info("  Name:      %s", udf.name)
        logger.info("  Language:  %s", udf.language)
        logger.info("  Dylib URL: %s", udf.dylib_url)
        logger.info("  Created:   %s", udf.created_at)


if __name__ == "__main__":
    main()
