// Example: Synchronous Scalar UDF
//
// A simple Rust UDF that doubles an integer value.
// This is the most basic UDF type - it receives individual values
// and returns a single result synchronously.
//
// Usage in SQL:
//   SELECT double_value(amount) FROM transactions;
//
// Source pattern: arroyo-udf-macros/src/lib.rs (sync path)

use arroyo_udf_plugin::udf;

#[udf]
pub fn double_value(x: i64) -> i64 {
    x * 2
}
