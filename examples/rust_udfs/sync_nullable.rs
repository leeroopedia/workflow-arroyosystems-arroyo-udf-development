// Example: Synchronous Scalar UDF with Nullable Arguments
//
// Demonstrates handling of nullable (Option) types. When SQL data may
// contain NULL values, the Rust function should accept Option<T> arguments
// and return Option<T> to properly propagate nulls.
//
// Usage in SQL:
//   SELECT parse_status_code(response_code) FROM http_logs;
//
// Source pattern: arroyo-udf-common/src/parse.rs (rust_to_arrow with Option)

use arroyo_udf_plugin::udf;

#[udf]
pub fn parse_status_code(code: Option<i32>) -> Option<String> {
    code.map(|c| match c {
        200..=299 => "success".to_string(),
        300..=399 => "redirect".to_string(),
        400..=499 => "client_error".to_string(),
        500..=599 => "server_error".to_string(),
        _ => format!("unknown_{}", c),
    })
}
