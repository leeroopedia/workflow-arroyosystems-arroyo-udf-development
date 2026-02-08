-- Example: Using a UDAF (User-Defined Aggregate Function)
--
-- UDAFs receive groups of values (Vec<T> in Rust) and produce a single
-- aggregate result. They can be used with GROUP BY clauses and
-- Arroyo's window functions (tumble, hop, session).
--
-- The `weighted_average` UDAF (examples/rust_udfs/udaf_aggregate.rs)
-- computes a weighted average over a sliding window.

CREATE TABLE sensor_readings (
    sensor_id TEXT,
    value DOUBLE,
    weight DOUBLE,
    timestamp TIMESTAMP
) WITH (
    connector = 'kafka',
    topic = 'sensor-readings',
    format = 'json',
    bootstrap_servers = 'localhost:9092',
    type = 'source'
);

CREATE TABLE sensor_averages (
    sensor_id TEXT,
    window_start TIMESTAMP,
    window_end TIMESTAMP,
    avg_value DOUBLE,
    reading_count BIGINT
) WITH (
    connector = 'kafka',
    topic = 'sensor-averages',
    format = 'json',
    bootstrap_servers = 'localhost:9092',
    type = 'sink'
);

INSERT INTO sensor_averages
SELECT
    sensor_id,
    hop.start AS window_start,
    hop.end AS window_end,
    weighted_average(value, weight) AS avg_value,
    COUNT(*) AS reading_count
FROM sensor_readings
GROUP BY sensor_id, hop(interval '10 seconds', interval '1 minute');
