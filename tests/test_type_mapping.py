"""Tests for Rust/Python to Arrow type mapping."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.type_mapping import (
    ArrowDataType,
    NullableType,
    python_to_arrow,
    rust_to_arrow,
)


class TestRustToArrow:
    """Tests for rust_to_arrow() type conversion."""

    def test_primitive_types(self) -> None:
        assert rust_to_arrow("i32") == NullableType.not_null(ArrowDataType.INT32)
        assert rust_to_arrow("i64") == NullableType.not_null(ArrowDataType.INT64)
        assert rust_to_arrow("u32") == NullableType.not_null(ArrowDataType.UINT32)
        assert rust_to_arrow("u64") == NullableType.not_null(ArrowDataType.UINT64)
        assert rust_to_arrow("f32") == NullableType.not_null(ArrowDataType.FLOAT32)
        assert rust_to_arrow("f64") == NullableType.not_null(ArrowDataType.FLOAT64)
        assert rust_to_arrow("bool") == NullableType.not_null(ArrowDataType.BOOLEAN)

    def test_string_types(self) -> None:
        assert rust_to_arrow("String") == NullableType.not_null(ArrowDataType.UTF8)
        assert rust_to_arrow("&str") == NullableType.not_null(ArrowDataType.UTF8)

    def test_binary_types(self) -> None:
        assert rust_to_arrow("Vec<u8>") == NullableType.not_null(ArrowDataType.BINARY)
        assert rust_to_arrow("&[u8]") == NullableType.not_null(ArrowDataType.BINARY)

    def test_temporal_types(self) -> None:
        assert rust_to_arrow("SystemTime") == NullableType.not_null(
            ArrowDataType.TIMESTAMP_MICROSECOND
        )
        assert rust_to_arrow("Duration") == NullableType.not_null(
            ArrowDataType.DURATION_MICROSECOND
        )

    def test_optional_types(self) -> None:
        assert rust_to_arrow("Option<i32>") == NullableType.null(ArrowDataType.INT32)
        assert rust_to_arrow("Option<String>") == NullableType.null(ArrowDataType.UTF8)
        assert rust_to_arrow("Option<f64>") == NullableType.null(ArrowDataType.FLOAT64)

    def test_unsupported_type(self) -> None:
        assert rust_to_arrow("HashMap<String, i32>") is None
        assert rust_to_arrow("CustomType") is None

    def test_whitespace_handling(self) -> None:
        assert rust_to_arrow("  i32  ") == NullableType.not_null(ArrowDataType.INT32)
        assert rust_to_arrow("Option< i32 >") == NullableType.null(ArrowDataType.INT32)


class TestPythonToArrow:
    """Tests for python_to_arrow() type conversion."""

    def test_builtin_types(self) -> None:
        assert python_to_arrow("int") == NullableType.not_null(ArrowDataType.INT64)
        assert python_to_arrow("float") == NullableType.not_null(ArrowDataType.FLOAT64)
        assert python_to_arrow("str") == NullableType.not_null(ArrowDataType.UTF8)
        assert python_to_arrow("bool") == NullableType.not_null(ArrowDataType.BOOLEAN)
        assert python_to_arrow("bytes") == NullableType.not_null(ArrowDataType.BINARY)

    def test_pyarrow_types(self) -> None:
        assert python_to_arrow("pa.int32()") == NullableType.not_null(ArrowDataType.INT32)
        assert python_to_arrow("pa.float64()") == NullableType.not_null(ArrowDataType.FLOAT64)
        assert python_to_arrow("pa.utf8()") == NullableType.not_null(ArrowDataType.UTF8)

    def test_optional_types(self) -> None:
        assert python_to_arrow("Optional[int]") == NullableType.null(ArrowDataType.INT64)
        assert python_to_arrow("Optional[str]") == NullableType.null(ArrowDataType.UTF8)

    def test_unsupported_type(self) -> None:
        assert python_to_arrow("dict") is None
        assert python_to_arrow("list") is None
