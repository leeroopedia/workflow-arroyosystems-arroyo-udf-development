-- Example: Using an Async UDF in a SQL Pipeline
--
-- Async UDFs are invoked like regular functions in SQL, but Arroyo
-- internally executes them in a dedicated operator that manages:
--   - Concurrent in-flight requests
--   - Per-invocation timeouts
--   - Result ordering (if configured)
--
-- The `geolocate` UDF (examples/rust_udfs/async_http_lookup.rs) performs
-- HTTP lookups to resolve IP addresses to geographic locations.

CREATE TABLE network_events (
    event_id TEXT,
    ip_address TEXT,
    event_type TEXT,
    timestamp TIMESTAMP
) WITH (
    connector = 'kafka',
    topic = 'network-events',
    format = 'json',
    bootstrap_servers = 'localhost:9092',
    type = 'source'
);

CREATE TABLE enriched_events (
    event_id TEXT,
    ip_address TEXT,
    location TEXT,
    event_type TEXT,
    timestamp TIMESTAMP
) WITH (
    connector = 'kafka',
    topic = 'enriched-events',
    format = 'json',
    bootstrap_servers = 'localhost:9092',
    type = 'sink'
);

INSERT INTO enriched_events
SELECT
    event_id,
    ip_address,
    geolocate(ip_address) AS location,
    event_type,
    timestamp
FROM network_events;
