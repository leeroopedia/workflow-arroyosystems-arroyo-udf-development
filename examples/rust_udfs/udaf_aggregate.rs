// Example: User-Defined Aggregate Function (UDAF)
//
// Demonstrates a custom aggregation function that receives vectors
// of values (one per group) and returns a single aggregate result.
// UDAFs use Vec<T> argument types, which Arroyo detects during parsing
// to register them as aggregate functions with DataFusion.
//
// Usage in SQL:
//   SELECT sensor_id, weighted_average(value, weight)
//   FROM sensor_readings
//   GROUP BY sensor_id, hop(interval '10 seconds', interval '1 minute');
//
// Source pattern: arroyo-udf-common/src/parse.rs (vec_inner_type detection)

use arroyo_udf_plugin::udf;

#[udf]
pub fn weighted_average(values: Vec<f64>, weights: Vec<f64>) -> f64 {
    if values.is_empty() || weights.is_empty() {
        return 0.0;
    }

    let total_weight: f64 = weights.iter().sum();
    if total_weight == 0.0 {
        return 0.0;
    }

    let weighted_sum: f64 = values
        .iter()
        .zip(weights.iter())
        .map(|(v, w)| v * w)
        .sum();

    weighted_sum / total_weight
}
