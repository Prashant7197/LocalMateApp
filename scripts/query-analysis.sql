CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
SELECT calls, round(total_exec_time::numeric, 2) AS total_ms,
       round(mean_exec_time::numeric, 2) AS mean_ms, rows,
       left(query, 240) AS query
FROM pg_stat_statements
WHERE dbid = (SELECT oid FROM pg_database WHERE datname = current_database())
ORDER BY total_exec_time DESC LIMIT 30;

-- Run EXPLAIN (ANALYZE, BUFFERS, WAL, SETTINGS) on captured slow queries in staging.
-- Never run ANALYZE on unknown mutation statements in production.
