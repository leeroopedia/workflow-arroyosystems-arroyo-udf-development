#!/usr/bin/env python3
"""
Run the complete UDF development workflow end-to-end.

Demonstrates all five steps of the Arroyo UDF Development workflow:
1. Write UDF Source Code (reads from file)
2. Validate UDF (client-side parsing)
3. Compile & Register UDF (via API, if available)
4. Use UDF in SQL Pipeline (generates SQL example)
5. Monitor & Iterate (shows management commands)

Usage:
    # Client-side only (no Arroyo instance required)
    python scripts/run_workflow.py examples/rust_udfs/sync_scalar.rs

    # Full workflow with Arroyo API
    python scripts/run_workflow.py examples/rust_udfs/sync_scalar.rs \\
        --api-url http://localhost:8000

    # With all options
    python scripts/run_workflow.py examples/rust_udfs/async_http_lookup.rs \\
        --api-url http://localhost:8000 \\
        --description "Geolocate IP addresses via HTTP API"
"""

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.udf_parser import UdfLanguage, UdfType, parse_udf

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


def generate_sql_example(name: str, args: list, ret_type: str, is_async: bool) -> str:
    """Generate an example SQL query using the UDF."""
    arg_names = [f"col{i+1}" for i in range(len(args))]
    arg_list = ", ".join(arg_names)

    return f"""\
-- Example SQL using the '{name}' UDF
SELECT {name}({arg_list}) AS result
FROM my_source_table;"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "source_file",
        type=Path,
        help="Path to the UDF source file",
    )
    parser.add_argument(
        "--language",
        choices=["rust", "python"],
        default=None,
        help="UDF language (auto-detected if omitted)",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help="Arroyo API URL for full workflow (optional)",
    )
    parser.add_argument(
        "--api-token",
        default=None,
        help="Bearer token for Arroyo API",
    )
    parser.add_argument(
        "--description",
        default="",
        help="UDF description",
    )
    args = parser.parse_args()

    if not args.source_file.exists():
        logger.error("File not found: %s", args.source_file)
        sys.exit(1)

    definition = args.source_file.read_text()
    language = (
        UdfLanguage(args.language) if args.language else detect_language(args.source_file)
    )

    # Step 1: Write UDF Source Code
    logger.info("=" * 60)
    logger.info("STEP 1: Write UDF Source Code")
    logger.info("=" * 60)
    logger.info("Source file: %s", args.source_file)
    logger.info("Language: %s", language.value)
    logger.info("Source length: %d bytes", len(definition))
    logger.info("")

    # Step 2: Validate UDF
    logger.info("=" * 60)
    logger.info("STEP 2: Validate UDF")
    logger.info("=" * 60)
    try:
        parsed = parse_udf(definition, language)
    except ValueError as e:
        logger.error("Validation failed: %s", e)
        sys.exit(1)

    udf = parsed.udf
    logger.info("Function name: %s", udf.name)
    logger.info("Execution type: %s", udf.udf_type.value)
    logger.info("Arguments: %d", len(udf.args))
    for i, arg in enumerate(udf.args):
        nullable = " (nullable)" if arg.nullable else ""
        logger.info("  [%d] %s%s", i, arg.data_type.value, nullable)
    logger.info("Return type: %s%s",
                udf.ret_type.data_type.value,
                " (nullable)" if udf.ret_type.nullable else "")
    if udf.is_aggregate:
        logger.info("Function type: UDAF (aggregate)")
    if udf.async_options:
        logger.info("Async config: ordered=%s, timeout=%dms, concurrency=%d",
                     udf.async_options.ordered,
                     udf.async_options.timeout_ms,
                     udf.async_options.max_concurrency)
    if parsed.dependencies:
        logger.info("Dependencies: %s", ", ".join(parsed.dependencies.keys()))
    logger.info("Client-side validation passed.")
    logger.info("")

    # Step 3: Compile & Register UDF
    logger.info("=" * 60)
    logger.info("STEP 3: Compile & Register UDF")
    logger.info("=" * 60)
    if args.api_url:
        from src.api.udf_client import ArroyoUdfClient

        client = ArroyoUdfClient(api_url=args.api_url, api_token=args.api_token)

        logger.info("Validating via API...")
        val_result = client.validate(definition, language.value)
        if not val_result.is_valid:
            logger.error("API validation failed:")
            for err in val_result.errors:
                logger.error("  %s", err)
            sys.exit(1)
        logger.info("API validation passed.")

        logger.info("Compiling and registering...")
        try:
            global_udf = client.create(
                definition=definition,
                language=language.value,
                description=args.description,
            )
            logger.info("Registered: id=%s, name=%s", global_udf.id, global_udf.name)
            if global_udf.dylib_url:
                logger.info("Dylib URL: %s", global_udf.dylib_url)
        except Exception as e:
            logger.error("Registration failed: %s", e)
            sys.exit(1)
    else:
        logger.info("Skipping API registration (no --api-url provided).")
        logger.info("To register, run with: --api-url http://localhost:8000")
    logger.info("")

    # Step 4: Use UDF in SQL Pipeline
    logger.info("=" * 60)
    logger.info("STEP 4: Use UDF in SQL Pipeline")
    logger.info("=" * 60)
    sql = generate_sql_example(
        udf.name,
        udf.args,
        udf.ret_type.data_type.value,
        udf.udf_type == UdfType.ASYNC,
    )
    logger.info("Example SQL query:")
    for line in sql.splitlines():
        logger.info("  %s", line)
    logger.info("")

    # Step 5: Monitor & Iterate
    logger.info("=" * 60)
    logger.info("STEP 5: Monitor & Iterate")
    logger.info("=" * 60)
    logger.info("Management commands:")
    logger.info("  List UDFs:   python scripts/list_udfs.py --api-url <URL>")
    logger.info("  Validate:    python scripts/validate_udf.py <file>")
    logger.info("  Register:    python scripts/register_udf.py <file> --api-url <URL>")
    logger.info("")
    logger.info("Workflow completed successfully.")


if __name__ == "__main__":
    main()
