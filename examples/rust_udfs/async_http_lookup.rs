// Example: Asynchronous UDF for HTTP Lookups
//
// Demonstrates an async UDF that performs non-blocking I/O.
// Async UDFs are executed in a dedicated operator that manages
// concurrency, timeouts, and result ordering.
//
// Key async UDF attributes:
//   - ordered: Maintain input record order in output
//   - timeout: Per-invocation timeout (e.g., "5s", "500ms")
//   - allowed_in_flight: Max concurrent async operations
//
// Usage in SQL:
//   SELECT ip_address, geolocate(ip_address) as location
//   FROM network_events;
//
// Source pattern:
//   Macro: arroyo-udf-macros/src/lib.rs (async path, L373-L404)
//   Operator: arroyo-worker/src/arrow/async_udf.rs (AsyncUdfOperator)

/*
[dependencies]
reqwest = { version = "0.11", features = ["json"] }
serde = { version = "1.0", features = ["derive"] }
serde_json = "1.0"
*/

use arroyo_udf_plugin::udf;

#[udf(ordered, timeout = "5s", allowed_in_flight = 50)]
pub async fn geolocate(ip_address: String) -> Option<String> {
    let url = format!("https://ipapi.co/{}/json/", ip_address);

    let resp = reqwest::get(&url).await.ok()?;
    let data: serde_json::Value = resp.json().await.ok()?;

    let city = data.get("city")?.as_str()?;
    let country = data.get("country_name")?.as_str()?;

    Some(format!("{}, {}", city, country))
}
