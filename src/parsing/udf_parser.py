"""
UDF source code parser for Rust and Python UDFs.

Mirrors the parsing logic in Arroyo's ParsedUdfFile::try_parse()
(arroyo-udf-host/src/lib.rs:L60-L93) and ParsedUdf::try_parse()
(arroyo-udf-common/src/parse.rs:L257-L349).

This module extracts function metadata (name, arguments, return type,
dependencies) from UDF source code strings, enabling client-side
validation before submitting to the Arroyo API.
"""

import ast
import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .type_mapping import NullableType, python_to_arrow, rust_to_arrow

logger = logging.getLogger(__name__)


class UdfLanguage(Enum):
    """Supported UDF languages."""

    RUST = "rust"
    PYTHON = "python"


class UdfType(Enum):
    """UDF execution mode."""

    SYNC = "sync"
    ASYNC = "async"


@dataclass
class AsyncOptions:
    """Configuration for async UDFs.

    Mirrors Arroyo's AsyncOptions struct. These are parsed from the
    #[udf(...)] attribute on async Rust functions.

    Attributes:
        ordered: Whether to maintain input order in output.
        timeout_ms: Per-invocation timeout in milliseconds.
        max_concurrency: Maximum number of in-flight async calls.
    """

    ordered: bool = False
    timeout_ms: int = 5000
    max_concurrency: int = 100


@dataclass
class ParsedUdf:
    """Parsed UDF function metadata.

    Mirrors Arroyo's ParsedUdf struct from parse.rs.

    Attributes:
        name: Function name (becomes the SQL function name).
        args: List of argument types.
        ret_type: Return type.
        udf_type: Sync or Async execution mode.
        async_options: Configuration for async UDFs (None if sync).
        is_aggregate: Whether this is a UDAF (has Vec<T> arguments).
    """

    name: str
    args: list[NullableType]
    ret_type: NullableType
    udf_type: UdfType = UdfType.SYNC
    async_options: Optional[AsyncOptions] = None
    is_aggregate: bool = False


@dataclass
class ParsedUdfFile:
    """Complete parsed UDF file with metadata and dependencies.

    Mirrors Arroyo's ParsedUdfFile struct from arroyo-udf-host/src/lib.rs.

    Attributes:
        udf: Parsed function metadata.
        definition: The full source code string.
        dependencies: TOML dependency table (Rust) or pip requirements (Python).
        language: The UDF language.
    """

    udf: ParsedUdf
    definition: str
    dependencies: dict[str, str] = field(default_factory=dict)
    language: UdfLanguage = UdfLanguage.RUST


# Regex for extracting TOML dependencies from Rust UDF comment blocks.
# Matches: /*\n[dependencies]\n...\n*/
_RUST_DEPS_PATTERN = re.compile(
    r"/\*\s*\n(\[dependencies\]\s*\n[\s\S]*?)\*/", re.MULTILINE
)

# Regex for extracting the #[udf] annotated function signature.
_RUST_UDF_FN_PATTERN = re.compile(
    r"#\[udf(?:\(([^)]*)\))?\]\s*"
    r"pub\s+(async\s+)?fn\s+(\w+)\s*\(([^)]*)\)\s*->\s*([^\s{]+(?:<[^>]+>)?)",
    re.MULTILINE,
)

# Regex for extracting individual Rust function arguments.
_RUST_ARG_PATTERN = re.compile(r"(\w+)\s*:\s*(.+)")


def parse_rust_dependencies(definition: str) -> dict[str, str]:
    """Extract TOML dependencies from a Rust UDF source comment block.

    Arroyo Rust UDFs declare dependencies in a block comment at the
    top of the file using TOML format:

        /*
        [dependencies]
        serde = "1.0"
        reqwest = { version = "0.11", features = ["json"] }
        */

    Args:
        definition: Full Rust UDF source code.

    Returns:
        Dictionary mapping crate names to version strings.
    """
    match = _RUST_DEPS_PATTERN.search(definition)
    if not match:
        return {}

    deps: dict[str, str] = {}
    toml_text = match.group(1)
    for line in toml_text.splitlines():
        line = line.strip()
        if line.startswith("[") or not line:
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            deps[key.strip()] = value.strip().strip('"')
    return deps


def parse_rust_udf(definition: str) -> ParsedUdfFile:
    """Parse a Rust UDF source file into structured metadata.

    Extracts the function name, argument types, return type, async
    options, and TOML dependencies from Rust source code annotated
    with #[udf].

    Args:
        definition: Full Rust UDF source code string.

    Returns:
        ParsedUdfFile with extracted metadata.

    Raises:
        ValueError: If the source does not contain a valid #[udf] function.

    Examples:
        >>> source = '''
        ... #[udf]
        ... pub fn double(x: i64) -> i64 {
        ...     x * 2
        ... }
        ... '''
        >>> parsed = parse_rust_udf(source)
        >>> parsed.udf.name
        'double'
        >>> len(parsed.udf.args)
        1
    """
    match = _RUST_UDF_FN_PATTERN.search(definition)
    if not match:
        raise ValueError(
            "No #[udf] annotated function found in source. "
            "Expected: #[udf] pub fn name(args) -> ReturnType { ... }"
        )

    attrs_str = match.group(1) or ""
    is_async = match.group(2) is not None
    fn_name = match.group(3)
    args_str = match.group(4)
    ret_str = match.group(5)

    # Parse arguments
    args: list[NullableType] = []
    is_aggregate = False
    if args_str.strip():
        for arg_str in args_str.split(","):
            arg_match = _RUST_ARG_PATTERN.search(arg_str.strip())
            if not arg_match:
                continue
            type_str = arg_match.group(2).strip()

            # Detect Vec<T> for aggregate functions
            if type_str.startswith("Vec<") and type_str.endswith(">"):
                inner = type_str[4:-1].strip()
                arrow_type = rust_to_arrow(inner)
                is_aggregate = True
            else:
                arrow_type = rust_to_arrow(type_str)

            if arrow_type is None:
                raise ValueError(f"Unsupported argument type: {type_str}")
            args.append(arrow_type)

    # Parse return type
    ret_type = rust_to_arrow(ret_str.strip())
    if ret_type is None:
        raise ValueError(f"Unsupported return type: {ret_str}")

    # Parse async options from #[udf(ordered, timeout="10ms", allowed_in_flight=100)]
    async_options = None
    udf_type = UdfType.SYNC
    if is_async:
        udf_type = UdfType.ASYNC
        async_options = AsyncOptions()
        if "ordered" in attrs_str:
            async_options.ordered = True
        timeout_match = re.search(r'timeout\s*=\s*"(\d+)(ms|s)"', attrs_str)
        if timeout_match:
            value = int(timeout_match.group(1))
            unit = timeout_match.group(2)
            async_options.timeout_ms = value if unit == "ms" else value * 1000
        concurrency_match = re.search(r"allowed_in_flight\s*=\s*(\d+)", attrs_str)
        if concurrency_match:
            async_options.max_concurrency = int(concurrency_match.group(1))

    dependencies = parse_rust_dependencies(definition)

    parsed_udf = ParsedUdf(
        name=fn_name,
        args=args,
        ret_type=ret_type,
        udf_type=udf_type,
        async_options=async_options,
        is_aggregate=is_aggregate,
    )

    return ParsedUdfFile(
        udf=parsed_udf,
        definition=definition,
        dependencies=dependencies,
        language=UdfLanguage.RUST,
    )


def parse_python_udf(definition: str) -> ParsedUdfFile:
    """Parse a Python UDF source file into structured metadata.

    Extracts the function name, argument types, and return type from
    Python source code decorated with @udf.

    Args:
        definition: Full Python UDF source code string.

    Returns:
        ParsedUdfFile with extracted metadata.

    Raises:
        ValueError: If the source does not contain a valid @udf function.

    Examples:
        >>> source = '''
        ... from arroyo_udf import udf
        ... import pyarrow as pa
        ...
        ... @udf
        ... def my_len(s: str) -> int:
        ...     return len(s) if s else 0
        ... '''
        >>> parsed = parse_python_udf(source)
        >>> parsed.udf.name
        'my_len'
    """
    try:
        tree = ast.parse(definition)
    except SyntaxError as e:
        raise ValueError(f"Python syntax error: {e}") from e

    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue

        # Check for @udf decorator
        has_udf_decorator = any(
            (isinstance(d, ast.Name) and d.id == "udf")
            or (isinstance(d, ast.Attribute) and d.attr == "udf")
            for d in node.decorator_list
        )
        if not has_udf_decorator:
            continue

        fn_name = node.name

        # Parse argument types from annotations
        args: list[NullableType] = []
        for arg in node.args.args:
            if arg.annotation is not None:
                type_str = ast.unparse(arg.annotation)
                arrow_type = python_to_arrow(type_str)
                if arrow_type is not None:
                    args.append(arrow_type)

        # Parse return type
        ret_type = NullableType.not_null(
            __import__(
                "src.parsing.type_mapping", fromlist=["ArrowDataType"]
            ).ArrowDataType.UTF8
        )
        if node.returns is not None:
            type_str = ast.unparse(node.returns)
            parsed_ret = python_to_arrow(type_str)
            if parsed_ret is not None:
                ret_type = parsed_ret

        parsed_udf = ParsedUdf(
            name=fn_name,
            args=args,
            ret_type=ret_type,
            udf_type=UdfType.SYNC,
        )

        return ParsedUdfFile(
            udf=parsed_udf,
            definition=definition,
            dependencies={},
            language=UdfLanguage.PYTHON,
        )

    raise ValueError(
        "No @udf decorated function found in source. "
        "Expected: @udf\\ndef name(args) -> ReturnType: ..."
    )


def parse_udf(definition: str, language: UdfLanguage) -> ParsedUdfFile:
    """Parse a UDF source file based on the specified language.

    Args:
        definition: Full UDF source code string.
        language: The UDF language (Rust or Python).

    Returns:
        ParsedUdfFile with extracted metadata.

    Raises:
        ValueError: If the source cannot be parsed.
    """
    if language == UdfLanguage.RUST:
        return parse_rust_udf(definition)
    elif language == UdfLanguage.PYTHON:
        return parse_python_udf(definition)
    else:
        raise ValueError(f"Unsupported language: {language}")
