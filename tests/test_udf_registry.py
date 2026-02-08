"""Tests for the UDF registry."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.parsing.type_mapping import ArrowDataType, NullableType
from src.parsing.udf_parser import UdfType
from src.hosting.udf_registry import RegisteredUdf, UdfRegistry, UdfState


def _make_udf(udf_id: str = "udf_001", name: str = "my_udf") -> RegisteredUdf:
    """Helper to create a test UDF."""
    return RegisteredUdf(
        id=udf_id,
        name=name,
        language="rust",
        definition="#[udf] pub fn my_udf(x: i64) -> i64 { x }",
        description="Test UDF",
        args=[NullableType.not_null(ArrowDataType.INT64)],
        ret_type=NullableType.not_null(ArrowDataType.INT64),
        udf_type=UdfType.SYNC,
        state=UdfState.REGISTERED,
    )


class TestUdfRegistry:
    """Tests for UdfRegistry operations."""

    def test_register_and_get(self) -> None:
        registry = UdfRegistry()
        udf = _make_udf()
        registry.register(udf)

        result = registry.get("udf_001")
        assert result is not None
        assert result.name == "my_udf"

    def test_get_nonexistent(self) -> None:
        registry = UdfRegistry()
        assert registry.get("nonexistent") is None

    def test_get_by_name(self) -> None:
        registry = UdfRegistry()
        registry.register(_make_udf("id1", "alpha"))
        registry.register(_make_udf("id2", "beta"))

        result = registry.get_by_name("beta")
        assert result is not None
        assert result.id == "id2"

    def test_get_by_name_not_found(self) -> None:
        registry = UdfRegistry()
        assert registry.get_by_name("missing") is None

    def test_list_all(self) -> None:
        registry = UdfRegistry()
        registry.register(_make_udf("id1", "charlie"))
        registry.register(_make_udf("id2", "alpha"))
        registry.register(_make_udf("id3", "bravo"))

        udfs = registry.list_all()
        assert len(udfs) == 3
        assert [u.name for u in udfs] == ["alpha", "bravo", "charlie"]

    def test_delete(self) -> None:
        registry = UdfRegistry()
        registry.register(_make_udf())

        assert registry.delete("udf_001") is True
        assert registry.get("udf_001") is None
        assert registry.delete("udf_001") is False

    def test_update_state(self) -> None:
        registry = UdfRegistry()
        registry.register(_make_udf())

        registry.update_state("udf_001", UdfState.COMPILING)
        udf = registry.get("udf_001")
        assert udf is not None
        assert udf.state == UdfState.COMPILING

    def test_update_state_not_found(self) -> None:
        registry = UdfRegistry()
        with pytest.raises(KeyError):
            registry.update_state("nonexistent", UdfState.FAILED)
