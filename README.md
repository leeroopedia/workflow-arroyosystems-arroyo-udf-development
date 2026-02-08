# Arroyo UDF Development Workflow

> Write, validate, compile, and use custom User-Defined Functions (UDFs) in Arroyo SQL streaming pipelines.

## Overview

### What is this?

This repository documents the end-to-end workflow for extending [Arroyo](https://github.com/ArroyoSystems/arroyo)'s SQL streaming engine with custom functions. When Arroyo's built-in SQL functions don't cover your data transformation needs, you can write UDFs in Rust or Python that become callable directly from SQL queries running on streaming data.

### Why use this?

Arroyo provides a rich set of built-in SQL functions, but real-world streaming pipelines often need domain-specific logic: custom log parsing, external API enrichment, proprietary algorithms, or format conversions. Without UDFs, you would need to pre-process data outside the streaming pipeline or modify Arroyo's source code. UDFs let you inject custom logic directly into the SQL execution engine while maintaining Arroyo's performance and fault-tolerance guarantees.

### When to use this?

Use this workflow when you need to:

- Add custom scalar transformations (parsing, formatting, computation)
- Call external services from within a streaming pipeline (geocoding, enrichment APIs)
- Implement domain-specific aggregation logic (custom statistics, approximate algorithms)
- Process data in formats not natively supported (CBOR, custom binary protocols)

**Example use cases:**

- Parse custom log formats and extract structured fields in a streaming pipeline
- Enrich events with geolocation data by calling an external HTTP API asynchronously
- Compute weighted rolling averages using a custom aggregation function
- Mask PII fields using organization-specific rules before writing to a sink

---

## Quick Start

### Prerequisites

- Python 3.10+
- An Arroyo cluster (for API registration) or just the local tools for offline validation
- For Rust UDFs: Rust toolchain installed on the Arroyo compiler service host

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-arroyosystems-arroyo-udf-development.git
cd workflow-arroyosystems-arroyo-udf-development
pip install -r requirements.txt
```

### Basic Usage

```bash
# Validate a Rust UDF locally (no Arroyo instance needed)
python scripts/validate_udf.py examples/rust_udfs/sync_scalar.rs

# Run the full workflow demonstration
python scripts/run_workflow.py examples/rust_udfs/sync_scalar.rs

# Register a UDF with a running Arroyo instance
python scripts/register_udf.py examples/rust_udfs/sync_scalar.rs \
    --api-url http://localhost:8000
```

---

## Project Structure

```
workflow-arroyosystems-arroyo-udf-development/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   └── workflow_config.yaml        # API connection and default settings
├── src/
│   ├── __init__.py
│   ├── parsing/                    # Step 1-2: UDF source parsing & validation
│   │   ├── __init__.py
│   │   ├── type_mapping.py         # Rust/Python → Arrow type conversion
│   │   └── udf_parser.py          # Extract function metadata from source
│   ├── compilation/                # Step 3: Compilation client
│   │   ├── __init__.py
│   │   └── compiler_client.py      # Compiler service interaction
│   ├── hosting/                    # Step 4: Runtime registry
│   │   ├── __init__.py
│   │   └── udf_registry.py        # UDF lifecycle tracking
│   └── api/                        # Step 3-5: REST API client
│       ├── __init__.py
│       └── udf_client.py          # CRUD operations for UDFs
├── examples/
│   ├── rust_udfs/                  # Rust UDF source examples
│   │   ├── sync_scalar.rs         # Basic sync scalar UDF
│   │   ├── sync_nullable.rs       # Nullable argument handling
│   │   ├── sync_with_deps.rs      # External Cargo dependencies
│   │   ├── async_http_lookup.rs   # Async UDF with HTTP I/O
│   │   └── udaf_aggregate.rs      # User-defined aggregate function
│   ├── python_udfs/                # Python UDF source examples
│   │   ├── scalar_udf.py          # Basic Python scalar UDF
│   │   └── arrow_batch_udf.py     # Batch-processing Arrow UDF
│   └── sql_queries/                # SQL examples using UDFs
│       ├── use_sync_udf.sql       # Sync UDF in a pipeline
│       ├── use_async_udf.sql      # Async UDF in a pipeline
│       └── use_udaf.sql           # UDAF with windowed aggregation
├── scripts/
│   ├── validate_udf.py            # Validate a UDF source file
│   ├── register_udf.py            # Compile and register via API
│   ├── list_udfs.py               # List registered UDFs
│   └── run_workflow.py            # Full workflow demonstration
└── tests/
    ├── __init__.py
    ├── test_type_mapping.py       # Type conversion tests
    ├── test_udf_parser.py         # Parser tests
    └── test_udf_registry.py       # Registry tests
```

**Why this structure?** The repository is organized to mirror the five steps of the UDF development workflow. The `src/` modules map to workflow stages (parsing → compilation → hosting → API), the `examples/` directory provides ready-to-use UDF templates for each supported pattern, and `scripts/` offers CLI entry points for each workflow action. This lets users follow the workflow linearly while having access to the underlying components for integration into their own tooling.

---

## Configuration

Settings are defined in `config/workflow_config.yaml` and can be overridden via CLI arguments.

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `api.url` | Arroyo API server URL | `http://localhost:8000` |
| `api.token` | Bearer token for authentication | (empty) |
| `api.timeout` | HTTP request timeout (seconds) | `120` |
| `udf.default_language` | Default UDF language | `rust` |
| `async_udf.ordered` | Maintain input order for async UDFs | `false` |
| `async_udf.timeout_ms` | Per-invocation async timeout | `5000` |
| `async_udf.max_concurrency` | Max in-flight async operations | `100` |

---

## Detailed Usage

### Step-by-Step Guide

#### Step 1: Write UDF Source Code

Write a function in Rust or Python. For Rust, annotate with `#[udf]` and declare dependencies in a TOML comment block:

```rust
/*
[dependencies]
serde_json = "1.0"
*/

use arroyo_udf_plugin::udf;

#[udf]
pub fn parse_json_field(json_str: String, field_path: String) -> Option<String> {
    let value: serde_json::Value = serde_json::from_str(&json_str).ok()?;
    let mut current = &value;
    for key in field_path.split('.') {
        current = current.get(key)?;
    }
    Some(current.to_string())
}
```

For Python, use the `@udf` decorator:

```python
from arroyo_udf import udf

@udf
def mask_email(email: str) -> str:
    local, domain = email.split("@", 1)
    return f"{local[0]}***@{domain}"
```

See `examples/rust_udfs/` and `examples/python_udfs/` for complete templates.

#### Step 2: Validate the UDF

```bash
# Client-side validation (parses and checks types)
python scripts/validate_udf.py my_udf.rs

# JSON output for programmatic use
python scripts/validate_udf.py my_udf.rs --json

# Server-side validation (full cargo check)
python scripts/validate_udf.py my_udf.rs --api-url http://localhost:8000
```

#### Step 3: Compile and Register

```bash
python scripts/register_udf.py my_udf.rs \
    --api-url http://localhost:8000 \
    --description "Parse JSON fields from string columns"
```

For Rust UDFs, this triggers the Arroyo compiler service to:
1. Create a temporary Cargo crate with your source and dependencies
2. Run `cargo build --release` to compile a shared library
3. Upload the `.so`/`.dylib` to the configured storage backend
4. Persist the UDF metadata in the Arroyo database

#### Step 4: Use in SQL Pipeline

Reference the function by name in any Arroyo SQL query:

```sql
SELECT
    event_id,
    parse_json_field(payload, 'user.name') AS user_name
FROM events;
```

For async UDFs, Arroyo automatically routes execution through a dedicated async operator that manages concurrency, timeouts, and result ordering.

#### Step 5: Monitor and Iterate

```bash
# List all registered UDFs
python scripts/list_udfs.py --api-url http://localhost:8000

# Update a UDF by re-registering with new source
python scripts/register_udf.py my_udf_v2.rs --api-url http://localhost:8000
```

UDF execution metrics are visible through Arroyo's operator-level Prometheus counters (messages sent/received, bytes processed).

### Supported UDF Types

| Type | Language | Use Case | Example |
|------|----------|----------|---------|
| Sync Scalar | Rust | Fast per-record transformations | `examples/rust_udfs/sync_scalar.rs` |
| Sync Nullable | Rust | NULL-safe transformations | `examples/rust_udfs/sync_nullable.rs` |
| Sync + Deps | Rust | Using external crates | `examples/rust_udfs/sync_with_deps.rs` |
| Async | Rust | External I/O (HTTP, DB) | `examples/rust_udfs/async_http_lookup.rs` |
| UDAF | Rust | Custom aggregations | `examples/rust_udfs/udaf_aggregate.rs` |
| Scalar | Python | Quick prototyping | `examples/python_udfs/scalar_udf.py` |
| Arrow Batch | Python | Vectorized operations | `examples/python_udfs/arrow_batch_udf.py` |

### Async UDF Options

Async UDFs support three configuration attributes via the `#[udf(...)]` macro:

| Attribute | Type | Description |
|-----------|------|-------------|
| `ordered` | flag | Maintain input record order in output |
| `timeout` | string | Per-invocation timeout (e.g., `"5s"`, `"500ms"`) |
| `allowed_in_flight` | integer | Maximum concurrent async operations |

```rust
#[udf(ordered, timeout = "5s", allowed_in_flight = 50)]
pub async fn geolocate(ip: String) -> Option<String> { ... }
```

---

## Development

### Running Tests

```bash
pytest tests/ -v
```

### Code Style

This project follows standard Python conventions (PEP 8). Rust UDF examples follow Arroyo's coding conventions.

---

## Architecture Reference

The UDF system in Arroyo involves several components:

| Component | Source Location | Role |
|-----------|----------------|------|
| `#[udf]` proc macro | `arroyo-udf-macros/src/lib.rs` | Generates FFI entry points from annotated Rust functions |
| `@udf` decorator | `arroyo-udf-python/python/arroyo_udf.py` | Registers Python functions for discovery |
| UDF Parser | `arroyo-udf-common/src/parse.rs` | Extracts type signatures and validates against Arrow types |
| Compiler Service | `arroyo-compiler-service/src/lib.rs` | Compiles Rust UDFs to shared libraries via Cargo |
| UDF Host | `arroyo-udf-host/src/lib.rs` | Loads dylibs via dlopen2, wraps as DataFusion ScalarUDFs |
| Async Operator | `arroyo-worker/src/arrow/async_udf.rs` | Manages concurrency, ordering, and checkpointing for async UDFs |
| REST API | `arroyo-api/src/udfs.rs` | CRUD endpoints for UDF registration and management |

---

## References

- [Arroyo Repository](https://github.com/ArroyoSystems/arroyo)
- [Arroyo Documentation](https://doc.arroyo.dev)
- [Apache Arrow Data Types](https://arrow.apache.org/docs/format/CDataInterface.html)
- [DataFusion UDF Documentation](https://datafusion.apache.org/library-user-guide/adding-udfs.html)

---

## License

This project is provided as a reference implementation for educational purposes. See the [Arroyo repository](https://github.com/ArroyoSystems/arroyo) for the original source code and its license terms.
