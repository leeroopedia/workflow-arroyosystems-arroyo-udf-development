#!/usr/bin/env python3
"""
Validate a UDF source file.

Performs client-side parsing and optionally submits to the Arroyo API
for full compilation validation.

Usage:
    python scripts/validate_udf.py examples/rust_udfs/sync_scalar.rs
    python scripts/validate_udf.py examples/python_udfs/scalar_udf.py --language python
    python scripts/validate_udf.py my_udf.rs --api-url http://localhost:8000
"""

import argparse
import json
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.udf_parser import UdfLanguage, parse_udf

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def detect_language(file_path: Path) -> UdfLanguage:
    """Detect UDF language from file extension."""
    suffix = file_path.suffix.lower()
    if suffix == ".rs":
        return UdfLanguage.RUST
    elif suffix == ".py":
        return UdfLanguage.PYTHON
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
        "--language",
        choices=["rust", "python"],
        default=None,
        help="UDF language (auto-detected from extension if omitted)",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help="Arroyo API URL for server-side validation (optional)",
    )
    parser.add_argument(
        "--api-token",
        default=None,
        help="Bearer token for Arroyo API authentication",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON",
    )
    args = parser.parse_args()

    # Read source file
    if not args.source_file.exists():
        logger.error("File not found: %s", args.source_file)
        sys.exit(1)

    definition = args.source_file.read_text()
    language = (
        UdfLanguage(args.language) if args.language else detect_language(args.source_file)
    )

    logger.info("Parsing %s UDF from %s...", language.value, args.source_file)

    # Client-side parsing
    try:
        parsed = parse_udf(definition, language)
    except ValueError as e:
        if args.json:
            print(json.dumps({"valid": False, "errors": [str(e)]}))
        else:
            logger.error("Parsing failed: %s", e)
        sys.exit(1)

    udf = parsed.udf
    result = {
        "valid": True,
        "name": udf.name,
        "language": language.value,
        "type": udf.udf_type.value,
        "args": [
            {"type": a.data_type.value, "nullable": a.nullable} for a in udf.args
        ],
        "return_type": {
            "type": udf.ret_type.data_type.value,
            "nullable": udf.ret_type.nullable,
        },
        "is_aggregate": udf.is_aggregate,
        "dependencies": parsed.dependencies,
    }

    if udf.async_options:
        result["async_options"] = {
            "ordered": udf.async_options.ordered,
            "timeout_ms": udf.async_options.timeout_ms,
            "max_concurrency": udf.async_options.max_concurrency,
        }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        logger.info("UDF Name:      %s", udf.name)
        logger.info("Language:      %s", language.value)
        logger.info("Type:          %s", udf.udf_type.value)
        logger.info("Arguments:     %d", len(udf.args))
        for i, arg in enumerate(udf.args):
            nullable = " (nullable)" if arg.nullable else ""
            logger.info("  arg[%d]:     %s%s", i, arg.data_type.value, nullable)
        logger.info("Return Type:   %s", udf.ret_type.data_type.value)
        if udf.is_aggregate:
            logger.info("Aggregate:     yes (UDAF)")
        if udf.async_options:
            logger.info("Async Options:")
            logger.info("  ordered:           %s", udf.async_options.ordered)
            logger.info("  timeout:           %dms", udf.async_options.timeout_ms)
            logger.info("  max_concurrency:   %d", udf.async_options.max_concurrency)
        if parsed.dependencies:
            logger.info("Dependencies:  %s", ", ".join(parsed.dependencies.keys()))
        logger.info("Validation passed.")

    # Server-side validation (optional)
    if args.api_url:
        logger.info("Submitting to Arroyo API for server-side validation...")
        from src.api.udf_client import ArroyoUdfClient

        client = ArroyoUdfClient(api_url=args.api_url, api_token=args.api_token)
        api_result = client.validate(definition, language.value)
        if api_result.is_valid:
            logger.info("Server-side validation passed.")
        else:
            logger.error("Server-side validation failed:")
            for error in api_result.errors:
                logger.error("  %s", error)
            sys.exit(1)


if __name__ == "__main__":
    main()
