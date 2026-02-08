"""
Rust-to-Arrow type mapping for UDF signature validation.

Mirrors the type conversion logic in Arroyo's `rust_to_arrow()` function
(arroyo-udf-common/src/parse.rs) which maps Rust primitive types to
Apache Arrow data types during UDF parsing.

This module provides a Python-side implementation useful for:
- Validating UDF signatures before submitting to the compiler service
- Generating documentation for supported types
- Building UDF templates with correct type annotations
"""

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class ArrowDataType(Enum):
    """Apache Arrow data types supported in Arroyo UDFs.

    These correspond to the Arrow types that Arroyo's UDF system can
    marshal across the FFI boundary between the host process and
    dynamically loaded UDF shared libraries.
    """

    BOOLEAN = "Boolean"
    INT8 = "Int8"
    INT16 = "Int16"
    INT32 = "Int32"
    INT64 = "Int64"
    UINT8 = "UInt8"
    UINT16 = "UInt16"
    UINT32 = "UInt32"
    UINT64 = "UInt64"
    FLOAT16 = "Float16"
    FLOAT32 = "Float32"
    FLOAT64 = "Float64"
    UTF8 = "Utf8"
    BINARY = "Binary"
    TIMESTAMP_MICROSECOND = "Timestamp(Microsecond)"
    DURATION_MICROSECOND = "Duration(Microsecond)"


@dataclass(frozen=True)
class NullableType:
    """An Arrow data type with nullability information.

    Mirrors Arroyo's `NullableType` struct from parse.rs.
    When a Rust UDF argument is `Option<T>`, the corresponding Arrow
    type is marked as nullable.

    Attributes:
        data_type: The Arrow data type.
        nullable: Whether the value can be null (from Option<T>).
    """

    data_type: ArrowDataType
    nullable: bool

    @classmethod
    def not_null(cls, data_type: ArrowDataType) -> "NullableType":
        """Create a non-nullable type."""
        return cls(data_type=data_type, nullable=False)

    @classmethod
    def null(cls, data_type: ArrowDataType) -> "NullableType":
        """Create a nullable type."""
        return cls(data_type=data_type, nullable=True)


# Mapping from Rust type names to Arrow data types.
# This mirrors the match arms in Arroyo's rust_to_arrow() function.
RUST_TO_ARROW: dict[str, ArrowDataType] = {
    "bool": ArrowDataType.BOOLEAN,
    "i8": ArrowDataType.INT8,
    "i16": ArrowDataType.INT16,
    "i32": ArrowDataType.INT32,
    "i64": ArrowDataType.INT64,
    "u8": ArrowDataType.UINT8,
    "u16": ArrowDataType.UINT16,
    "u32": ArrowDataType.UINT32,
    "u64": ArrowDataType.UINT64,
    "f16": ArrowDataType.FLOAT16,
    "f32": ArrowDataType.FLOAT32,
    "f64": ArrowDataType.FLOAT64,
    "String": ArrowDataType.UTF8,
    "&str": ArrowDataType.UTF8,
    "Vec<u8>": ArrowDataType.BINARY,
    "&[u8]": ArrowDataType.BINARY,
    "SystemTime": ArrowDataType.TIMESTAMP_MICROSECOND,
    "Duration": ArrowDataType.DURATION_MICROSECOND,
}

# Mapping from Python/PyArrow type annotations to Arrow data types.
# Used for validating Python UDF type hints.
PYTHON_TO_ARROW: dict[str, ArrowDataType] = {
    "bool": ArrowDataType.BOOLEAN,
    "int": ArrowDataType.INT64,
    "float": ArrowDataType.FLOAT64,
    "str": ArrowDataType.UTF8,
    "bytes": ArrowDataType.BINARY,
    "pa.int8()": ArrowDataType.INT8,
    "pa.int16()": ArrowDataType.INT16,
    "pa.int32()": ArrowDataType.INT32,
    "pa.int64()": ArrowDataType.INT64,
    "pa.uint8()": ArrowDataType.UINT8,
    "pa.uint16()": ArrowDataType.UINT16,
    "pa.uint32()": ArrowDataType.UINT32,
    "pa.uint64()": ArrowDataType.UINT64,
    "pa.float16()": ArrowDataType.FLOAT16,
    "pa.float32()": ArrowDataType.FLOAT32,
    "pa.float64()": ArrowDataType.FLOAT64,
    "pa.utf8()": ArrowDataType.UTF8,
    "pa.binary()": ArrowDataType.BINARY,
}


def rust_to_arrow(rust_type: str) -> Optional[NullableType]:
    """Convert a Rust type string to an Arrow NullableType.

    Handles Option<T> wrapper for nullable types. This mirrors
    the logic in Arroyo's rust_to_arrow() at parse.rs:L61-L133.

    Args:
        rust_type: A Rust type string, e.g. "i32", "Option<String>",
                   "Vec<u8>".

    Returns:
        NullableType if the type is supported, None otherwise.

    Examples:
        >>> rust_to_arrow("i32")
        NullableType(data_type=<ArrowDataType.INT32: 'Int32'>, nullable=False)

        >>> rust_to_arrow("Option<i32>")
        NullableType(data_type=<ArrowDataType.INT32: 'Int32'>, nullable=True)

        >>> rust_to_arrow("String")
        NullableType(data_type=<ArrowDataType.UTF8: 'Utf8'>, nullable=False)
    """
    rust_type = rust_type.strip()

    # Handle Option<T> wrapper
    if rust_type.startswith("Option<") and rust_type.endswith(">"):
        inner = rust_type[7:-1].strip()
        arrow_type = RUST_TO_ARROW.get(inner)
        if arrow_type is None:
            logger.warning("Unsupported Rust type inside Option: %s", inner)
            return None
        return NullableType.null(arrow_type)

    arrow_type = RUST_TO_ARROW.get(rust_type)
    if arrow_type is None:
        logger.warning("Unsupported Rust type: %s", rust_type)
        return None
    return NullableType.not_null(arrow_type)


def python_to_arrow(python_type: str) -> Optional[NullableType]:
    """Convert a Python type annotation to an Arrow NullableType.

    Args:
        python_type: A Python type string, e.g. "int", "str",
                     "pa.int32()".

    Returns:
        NullableType if the type is supported, None otherwise.

    Examples:
        >>> python_to_arrow("int")
        NullableType(data_type=<ArrowDataType.INT64: 'Int64'>, nullable=False)

        >>> python_to_arrow("str")
        NullableType(data_type=<ArrowDataType.UTF8: 'Utf8'>, nullable=False)
    """
    python_type = python_type.strip()

    # Handle Optional[T]
    if python_type.startswith("Optional[") and python_type.endswith("]"):
        inner = python_type[9:-1].strip()
        arrow_type = PYTHON_TO_ARROW.get(inner)
        if arrow_type is None:
            logger.warning("Unsupported Python type inside Optional: %s", inner)
            return None
        return NullableType.null(arrow_type)

    arrow_type = PYTHON_TO_ARROW.get(python_type)
    if arrow_type is None:
        logger.warning("Unsupported Python type: %s", python_type)
        return None
    return NullableType.not_null(arrow_type)
