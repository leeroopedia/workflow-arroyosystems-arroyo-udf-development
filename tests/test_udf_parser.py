"""Tests for UDF source code parsing."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.type_mapping import ArrowDataType, NullableType
from src.parsing.udf_parser import (
    UdfLanguage,
    UdfType,
    parse_rust_dependencies,
    parse_rust_udf,
    parse_python_udf,
    parse_udf,
)


class TestRustDependencyParsing:
    """Tests for extracting TOML dependencies from Rust UDF comments."""

    def test_simple_dependencies(self) -> None:
        source = '''
/*
[dependencies]
serde = "1.0"
serde_json = "1.0"
*/

use arroyo_udf_plugin::udf;

#[udf]
pub fn my_fn(x: i64) -> i64 { x }
'''
        deps = parse_rust_dependencies(source)
        assert "serde" in deps
        assert "serde_json" in deps

    def test_no_dependencies(self) -> None:
        source = '''
use arroyo_udf_plugin::udf;

#[udf]
pub fn my_fn(x: i64) -> i64 { x }
'''
        deps = parse_rust_dependencies(source)
        assert deps == {}

    def test_complex_dependencies(self) -> None:
        source = '''
/*
[dependencies]
reqwest = { version = "0.11", features = ["json"] }
tokio = "1.0"
*/

#[udf]
pub fn my_fn(x: i64) -> i64 { x }
'''
        deps = parse_rust_dependencies(source)
        assert "reqwest" in deps
        assert "tokio" in deps


class TestRustUdfParsing:
    """Tests for parsing Rust UDF source code."""

    def test_sync_scalar_udf(self) -> None:
        source = '''
use arroyo_udf_plugin::udf;

#[udf]
pub fn double(x: i64) -> i64 {
    x * 2
}
'''
        parsed = parse_rust_udf(source)
        assert parsed.udf.name == "double"
        assert parsed.udf.udf_type == UdfType.SYNC
        assert len(parsed.udf.args) == 1
        assert parsed.udf.args[0] == NullableType.not_null(ArrowDataType.INT64)
        assert parsed.udf.ret_type == NullableType.not_null(ArrowDataType.INT64)
        assert parsed.udf.is_aggregate is False
        assert parsed.language == UdfLanguage.RUST

    def test_nullable_args(self) -> None:
        source = '''
#[udf]
pub fn safe_divide(a: f64, b: Option<f64>) -> Option<f64> {
    b.filter(|&v| v != 0.0).map(|v| a / v)
}
'''
        parsed = parse_rust_udf(source)
        assert parsed.udf.name == "safe_divide"
        assert len(parsed.udf.args) == 2
        assert parsed.udf.args[0].nullable is False
        assert parsed.udf.args[1].nullable is True
        assert parsed.udf.ret_type.nullable is True

    def test_async_udf(self) -> None:
        source = '''
#[udf(ordered, timeout = "5s", allowed_in_flight = 50)]
pub async fn lookup(key: String) -> Option<String> {
    None
}
'''
        parsed = parse_rust_udf(source)
        assert parsed.udf.name == "lookup"
        assert parsed.udf.udf_type == UdfType.ASYNC
        assert parsed.udf.async_options is not None
        assert parsed.udf.async_options.ordered is True
        assert parsed.udf.async_options.timeout_ms == 5000
        assert parsed.udf.async_options.max_concurrency == 50

    def test_string_args(self) -> None:
        source = '''
#[udf]
pub fn concat(a: String, b: String) -> String {
    format!("{}{}", a, b)
}
'''
        parsed = parse_rust_udf(source)
        assert parsed.udf.name == "concat"
        assert len(parsed.udf.args) == 2
        assert all(a.data_type == ArrowDataType.UTF8 for a in parsed.udf.args)

    def test_no_udf_annotation(self) -> None:
        source = '''
pub fn not_a_udf(x: i64) -> i64 { x }
'''
        with pytest.raises(ValueError, match="No #\\[udf\\]"):
            parse_rust_udf(source)


class TestPythonUdfParsing:
    """Tests for parsing Python UDF source code."""

    def test_basic_python_udf(self) -> None:
        source = '''
from arroyo_udf import udf

@udf
def my_len(s: str) -> int:
    return len(s) if s else 0
'''
        parsed = parse_python_udf(source)
        assert parsed.udf.name == "my_len"
        assert parsed.language == UdfLanguage.PYTHON
        assert len(parsed.udf.args) == 1
        assert parsed.udf.args[0].data_type == ArrowDataType.UTF8

    def test_no_udf_decorator(self) -> None:
        source = '''
def not_a_udf(x: int) -> int:
    return x
'''
        with pytest.raises(ValueError, match="No @udf"):
            parse_python_udf(source)

    def test_syntax_error(self) -> None:
        source = "def broken(:"
        with pytest.raises(ValueError, match="syntax error"):
            parse_python_udf(source)


class TestParseUdfDispatch:
    """Tests for the parse_udf() dispatch function."""

    def test_rust_dispatch(self) -> None:
        source = '#[udf]\npub fn f(x: i32) -> i32 { x }'
        parsed = parse_udf(source, UdfLanguage.RUST)
        assert parsed.language == UdfLanguage.RUST

    def test_python_dispatch(self) -> None:
        source = 'from arroyo_udf import udf\n\n@udf\ndef f(x: int) -> int:\n    return x'
        parsed = parse_udf(source, UdfLanguage.PYTHON)
        assert parsed.language == UdfLanguage.PYTHON
