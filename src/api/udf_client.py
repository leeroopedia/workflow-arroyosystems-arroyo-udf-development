"""
HTTP client for the Arroyo UDF REST API.

Provides a high-level interface to the CRUD operations exposed by
Arroyo's UDF API endpoints (arroyo-api/src/udfs.rs).

Endpoints covered:
- POST /v1/udfs           - Create (compile and register) a UDF
- GET  /v1/udfs           - List all registered UDFs
- DELETE /v1/udfs/{id}    - Delete a UDF
- POST /v1/udfs/validate  - Validate a UDF without persisting
"""

import logging
from dataclasses import dataclass
from typing import Optional

import requests

logger = logging.getLogger(__name__)


@dataclass
class GlobalUdf:
    """A globally registered UDF as returned by the Arroyo API.

    Mirrors the GlobalUdf response type from Arroyo's API.

    Attributes:
        id: Public identifier.
        prefix: SQL namespace prefix.
        name: Function name.
        definition: Full source code.
        description: Human-readable description.
        dylib_url: URL of compiled artifact.
        language: "rust" or "python".
        created_at: ISO 8601 creation timestamp.
        updated_at: ISO 8601 last update timestamp.
    """

    id: str
    prefix: str
    name: str
    definition: str
    description: str
    dylib_url: Optional[str]
    language: str
    created_at: str
    updated_at: str


@dataclass
class ValidationResult:
    """Result of UDF validation.

    Attributes:
        udf_name: Parsed function name (None if parsing failed).
        errors: List of validation/compilation errors.
    """

    udf_name: Optional[str]
    errors: list[str]

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0


class ArroyoUdfClient:
    """Client for the Arroyo UDF REST API.

    Provides methods for the full UDF lifecycle: create, validate,
    list, and delete UDFs.

    Args:
        api_url: Base URL of the Arroyo API server.
        api_token: Bearer token for authentication.
        timeout: HTTP request timeout in seconds.

    Examples:
        >>> client = ArroyoUdfClient("http://localhost:8000", api_token="my-token")
        >>> result = client.validate(
        ...     definition='#[udf] pub fn double(x: i64) -> i64 { x * 2 }',
        ...     language="rust"
        ... )
        >>> result.is_valid
        True
    """

    def __init__(
        self,
        api_url: str = "http://localhost:8000",
        api_token: Optional[str] = None,
        timeout: int = 120,
    ) -> None:
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout
        self._session = requests.Session()
        self._session.headers["Content-Type"] = "application/json"
        if api_token:
            self._session.headers["Authorization"] = f"Bearer {api_token}"

    def validate(self, definition: str, language: str = "rust") -> ValidationResult:
        """Validate a UDF without persisting.

        Calls POST /v1/udfs/validate. For Rust UDFs, this performs a
        full `cargo check` via the compiler service.

        See: arroyo-api/src/udfs.rs:L274-L289

        Args:
            definition: Full UDF source code.
            language: "rust" or "python".

        Returns:
            ValidationResult with parsed name and any errors.
        """
        url = f"{self.api_url}/v1/udfs/validate"
        payload = {"definition": definition, "language": language}

        logger.info("Validating %s UDF via API...", language)
        try:
            resp = self._session.post(url, json=payload, timeout=self.timeout)
            data = resp.json()
            return ValidationResult(
                udf_name=data.get("udf_name"),
                errors=data.get("errors", []),
            )
        except requests.RequestException as e:
            return ValidationResult(udf_name=None, errors=[str(e)])

    def create(
        self,
        definition: str,
        language: str = "rust",
        prefix: str = "",
        description: str = "",
    ) -> GlobalUdf:
        """Create (compile and register) a global UDF.

        Calls POST /v1/udfs. For Rust UDFs, this triggers full compilation
        via the compiler service, uploads the dylib to storage, and
        persists the metadata in the database.

        See: arroyo-api/src/udfs.rs:L60-L117

        Args:
            definition: Full UDF source code.
            language: "rust" or "python".
            prefix: Optional SQL namespace prefix.
            description: Human-readable description.

        Returns:
            GlobalUdf with the created UDF's metadata.

        Raises:
            requests.HTTPError: If the API returns an error status.
        """
        url = f"{self.api_url}/v1/udfs"
        payload = {
            "definition": definition,
            "language": language,
            "prefix": prefix,
            "description": description,
        }

        logger.info("Creating %s UDF via API...", language)
        resp = self._session.post(url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()

        return GlobalUdf(
            id=data["id"],
            prefix=data.get("prefix", ""),
            name=data["name"],
            definition=data["definition"],
            description=data.get("description", ""),
            dylib_url=data.get("dylib_url"),
            language=data["language"],
            created_at=data["created_at"],
            updated_at=data["updated_at"],
        )

    def list_udfs(self) -> list[GlobalUdf]:
        """List all registered global UDFs.

        Calls GET /v1/udfs.

        See: arroyo-api/src/udfs.rs:L128-L141

        Returns:
            List of GlobalUdf objects.
        """
        url = f"{self.api_url}/v1/udfs"

        logger.info("Listing UDFs via API...")
        resp = self._session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()

        return [
            GlobalUdf(
                id=item["id"],
                prefix=item.get("prefix", ""),
                name=item["name"],
                definition=item["definition"],
                description=item.get("description", ""),
                dylib_url=item.get("dylib_url"),
                language=item["language"],
                created_at=item["created_at"],
                updated_at=item["updated_at"],
            )
            for item in data.get("data", [])
        ]

    def delete(self, udf_id: str) -> None:
        """Delete a global UDF.

        Calls DELETE /v1/udfs/{id}. The UDF must not be referenced
        by any running pipelines.

        See: arroyo-api/src/udfs.rs:L155-L174

        Args:
            udf_id: The public ID of the UDF to delete.

        Raises:
            requests.HTTPError: If the UDF is not found or is in use.
        """
        url = f"{self.api_url}/v1/udfs/{udf_id}"

        logger.info("Deleting UDF %s via API...", udf_id)
        resp = self._session.delete(url, timeout=self.timeout)
        resp.raise_for_status()
