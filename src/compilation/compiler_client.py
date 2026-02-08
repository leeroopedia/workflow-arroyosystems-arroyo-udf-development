"""
Client for the Arroyo compiler service.

Mirrors the interaction with Arroyo's CompileService gRPC service
(arroyo-compiler-service/src/lib.rs) which handles UDF compilation
into shared libraries.

In production Arroyo, the compiler service:
1. Receives UDF source code and dependencies via gRPC
2. Creates a temporary Cargo crate with the UDF
3. Runs `cargo check` (validation) or `cargo build --release` (full build)
4. Uploads the compiled dylib to object storage
5. Returns the storage URL or compilation errors

This module provides an HTTP client that talks to the Arroyo API,
which proxies to the compiler service internally.
"""

import hashlib
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import requests

logger = logging.getLogger(__name__)


class CompilationMode(Enum):
    """Compilation mode for UDF builds."""

    CHECK = "check"  # Validate only (cargo check)
    BUILD = "build"  # Full build (cargo build --release)


@dataclass
class CompilationResult:
    """Result of a UDF compilation attempt.

    Attributes:
        success: Whether compilation succeeded.
        errors: List of compilation error messages.
        dylib_url: URL of the compiled shared library (if success).
        cached: Whether the result was served from cache.
    """

    success: bool
    errors: list[str]
    dylib_url: Optional[str] = None
    cached: bool = False


@dataclass
class UdfCrate:
    """Represents a UDF as a compilable Rust crate.

    Mirrors Arroyo's UdfCrate protobuf message.

    Attributes:
        name: Crate/function name.
        definition: Full Rust source code.
        dependencies: TOML dependency strings.
    """

    name: str
    definition: str
    dependencies: dict[str, str]


def compute_dylib_cache_key(name: str, definition: str) -> str:
    """Compute the cache key for a compiled UDF dylib.

    Mirrors Arroyo's dylib_path() function from
    arroyo-compiler-service/src/lib.rs:L242-L248.

    The key is based on a hash of the definition, so identical source
    code produces the same cache key regardless of when it was compiled.

    Args:
        name: UDF function name.
        definition: Full source code.

    Returns:
        Cache key string in format "udfs/{name}_{hash}".
    """
    digest = hashlib.sha256(definition.encode("utf-8")).hexdigest()[:16]
    return f"udfs/{name}_{digest}"


class CompilerClient:
    """Client for compiling UDFs via the Arroyo API.

    This client interacts with the Arroyo REST API to validate and
    compile UDF source code. The API internally delegates to the
    compiler service (gRPC) for Rust UDFs.

    Args:
        api_url: Base URL of the Arroyo API (e.g. "http://localhost:8000").
        api_token: Bearer token for authentication.
        timeout: Request timeout in seconds.
    """

    def __init__(
        self,
        api_url: str = "http://localhost:8000",
        api_token: Optional[str] = None,
        timeout: int = 120,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        if api_token:
            self.session.headers["Authorization"] = f"Bearer {api_token}"

    def validate(self, definition: str, language: str = "rust") -> CompilationResult:
        """Validate a UDF without persisting it.

        Submits the UDF to the /v1/udfs/validate endpoint, which performs
        full compilation (cargo check for Rust) to catch errors early.

        This mirrors Arroyo's validate_udf endpoint at udfs.rs:L274-L289.

        Args:
            definition: Full UDF source code.
            language: "rust" or "python".

        Returns:
            CompilationResult with success status and any errors.
        """
        url = f"{self.api_url}/v1/udfs/validate"
        payload = {
            "definition": definition,
            "language": language,
        }

        logger.info("Validating %s UDF...", language)
        try:
            resp = self.session.post(url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()

            errors = data.get("errors", [])
            return CompilationResult(
                success=len(errors) == 0,
                errors=errors,
            )
        except requests.RequestException as e:
            logger.error("Validation request failed: %s", e)
            return CompilationResult(
                success=False,
                errors=[str(e)],
            )

    def compile_and_register(
        self,
        definition: str,
        language: str = "rust",
        prefix: str = "",
        description: str = "",
    ) -> CompilationResult:
        """Compile and register a UDF as a global function.

        Submits the UDF to the /v1/udfs endpoint, which:
        1. Parses and validates the source code
        2. Compiles it (Rust: cargo build, Python: syntax check)
        3. Uploads the artifact to storage
        4. Persists the UDF metadata in the database

        This mirrors Arroyo's create_udf endpoint at udfs.rs:L60-L117.

        Args:
            definition: Full UDF source code.
            language: "rust" or "python".
            prefix: Optional SQL namespace prefix for the UDF.
            description: Human-readable description.

        Returns:
            CompilationResult with success status and dylib URL.
        """
        url = f"{self.api_url}/v1/udfs"
        payload = {
            "definition": definition,
            "language": language,
            "prefix": prefix,
            "description": description,
        }

        logger.info("Compiling and registering %s UDF...", language)
        try:
            resp = self.session.post(url, json=payload, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()

            return CompilationResult(
                success=True,
                errors=[],
                dylib_url=data.get("dylib_url"),
            )
        except requests.HTTPError as e:
            error_data = {}
            try:
                error_data = e.response.json()
            except Exception:
                pass
            errors = error_data.get("errors", [str(e)])
            logger.error("Compilation failed: %s", errors)
            return CompilationResult(success=False, errors=errors)
        except requests.RequestException as e:
            logger.error("Compilation request failed: %s", e)
            return CompilationResult(success=False, errors=[str(e)])
