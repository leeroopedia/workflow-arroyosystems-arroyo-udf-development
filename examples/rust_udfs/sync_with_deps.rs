// Example: Synchronous UDF with External Dependencies
//
// Demonstrates how to declare Cargo dependencies using the TOML
// block comment syntax. The compiler service extracts these
// dependencies and adds them to the generated Cargo.toml.
//
// Usage in SQL:
//   SELECT parse_json_field(payload, 'user.name') FROM events;
//
// Source pattern: arroyo-udf-host/src/lib.rs (parse_dependencies)

/*
[dependencies]
serde_json = "1.0"
*/

use arroyo_udf_plugin::udf;
use serde_json::Value;

#[udf]
pub fn parse_json_field(json_str: String, field_path: String) -> Option<String> {
    let value: Value = serde_json::from_str(&json_str).ok()?;

    // Navigate the dot-separated path
    let mut current = &value;
    for key in field_path.split('.') {
        current = current.get(key)?;
    }

    match current {
        Value::String(s) => Some(s.clone()),
        other => Some(other.to_string()),
    }
}
