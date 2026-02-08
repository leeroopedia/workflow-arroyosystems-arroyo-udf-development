-- Example: Using a Sync Scalar UDF in a SQL Pipeline
--
-- After registering the `double_value` UDF (examples/rust_udfs/sync_scalar.rs),
-- it becomes available as a standard SQL function in Arroyo queries.
--
-- This pipeline reads from a Kafka topic, applies the UDF to transform
-- the `amount` field, and writes results to another topic.

CREATE TABLE transactions (
    transaction_id TEXT,
    amount BIGINT,
    timestamp TIMESTAMP
) WITH (
    connector = 'kafka',
    topic = 'transactions',
    format = 'json',
    bootstrap_servers = 'localhost:9092',
    type = 'source'
);

CREATE TABLE doubled_amounts (
    transaction_id TEXT,
    original_amount BIGINT,
    doubled_amount BIGINT,
    processed_at TIMESTAMP
) WITH (
    connector = 'kafka',
    topic = 'doubled-amounts',
    format = 'json',
    bootstrap_servers = 'localhost:9092',
    type = 'sink'
);

INSERT INTO doubled_amounts
SELECT
    transaction_id,
    amount AS original_amount,
    double_value(amount) AS doubled_amount,
    NOW() AS processed_at
FROM transactions;
