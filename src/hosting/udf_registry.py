"""
UDF registry and runtime metadata management.

Mirrors the UDF loading and registration patterns from Arroyo's
arroyo-udf-host/src/lib.rs, which handles loading compiled UDF
shared libraries and registering them with DataFusion's function
registry for use in SQL queries.

In Arroyo's architecture:
1. UdfDylib::new() loads a .so/.dylib via dlopen2
2. SyncUdfDylib wraps it as a DataFusion ScalarUDFImpl
3. AsyncUdfDylib provides start/send/drain_results for streaming
4. The schema provider registers all UDFs before query compilation

This module provides a Python-side registry for tracking UDF metadata
and their lifecycle states.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional

from ..parsing.type_mapping import NullableType
from ..parsing.udf_parser import UdfType

logger = logging.getLogger(__name__)


class UdfState(Enum):
    """Lifecycle state of a registered UDF."""

    DRAFT = "draft"
    VALIDATING = "validating"
    COMPILING = "compiling"
    REGISTERED = "registered"
    FAILED = "failed"


@dataclass
class RegisteredUdf:
    """A UDF registered in the Arroyo system.

    Combines parsed metadata with runtime information like compilation
    artifacts and database identifiers.

    Attributes:
        id: Public identifier (from Arroyo API).
        name: SQL function name.
        language: "rust" or "python".
        definition: Full source code.
        description: Human-readable description.
        args: Argument types.
        ret_type: Return type.
        udf_type: Sync or Async.
        state: Current lifecycle state.
        dylib_url: URL of compiled artifact (Rust only).
        created_at: Creation timestamp.
        updated_at: Last update timestamp.
    """

    id: str
    name: str
    language: str
    definition: str
    description: str
    args: list[NullableType]
    ret_type: NullableType
    udf_type: UdfType
    state: UdfState = UdfState.DRAFT
    dylib_url: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class UdfRegistry:
    """In-memory registry for tracking UDF metadata.

    Provides lookup and management operations for UDFs throughout
    their lifecycle from creation to deletion.

    This mirrors the role of Arroyo's database-backed UDF storage
    (accessed via udfs.rs API endpoints) combined with the in-memory
    function registry used during query compilation.
    """

    def __init__(self) -> None:
        self._udfs: dict[str, RegisteredUdf] = {}

    def register(self, udf: RegisteredUdf) -> None:
        """Register or update a UDF in the registry.

        Args:
            udf: The UDF to register.
        """
        self._udfs[udf.id] = udf
        logger.info("Registered UDF '%s' (id=%s, state=%s)", udf.name, udf.id, udf.state.value)

    def get(self, udf_id: str) -> Optional[RegisteredUdf]:
        """Look up a UDF by its public ID.

        Args:
            udf_id: The UDF's public identifier.

        Returns:
            The RegisteredUdf if found, None otherwise.
        """
        return self._udfs.get(udf_id)

    def get_by_name(self, name: str) -> Optional[RegisteredUdf]:
        """Look up a UDF by its SQL function name.

        In Arroyo, UDF names must be unique within an organization.
        This mirrors the name-based lookup used by the SQL planner's
        schema provider.

        Args:
            name: The SQL function name.

        Returns:
            The first matching RegisteredUdf, or None.
        """
        for udf in self._udfs.values():
            if udf.name == name:
                return udf
        return None

    def list_all(self) -> list[RegisteredUdf]:
        """List all registered UDFs.

        Returns:
            List of all UDFs sorted by name.
        """
        return sorted(self._udfs.values(), key=lambda u: u.name)

    def delete(self, udf_id: str) -> bool:
        """Remove a UDF from the registry.

        In Arroyo, deletion requires that no running pipelines reference
        the UDF (enforced at the API level, udfs.rs:L155-L174).

        Args:
            udf_id: The UDF's public identifier.

        Returns:
            True if the UDF was found and removed, False otherwise.
        """
        if udf_id in self._udfs:
            udf = self._udfs.pop(udf_id)
            logger.info("Deleted UDF '%s' (id=%s)", udf.name, udf_id)
            return True
        return False

    def update_state(self, udf_id: str, state: UdfState) -> None:
        """Update the lifecycle state of a UDF.

        Args:
            udf_id: The UDF's public identifier.
            state: The new state.

        Raises:
            KeyError: If the UDF is not found.
        """
        if udf_id not in self._udfs:
            raise KeyError(f"UDF not found: {udf_id}")
        self._udfs[udf_id].state = state
        self._udfs[udf_id].updated_at = datetime.utcnow()
        logger.info(
            "Updated UDF '%s' state to %s",
            self._udfs[udf_id].name,
            state.value,
        )
