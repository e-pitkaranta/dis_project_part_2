-- Synchronous replication: each leader waits for its follower.
-- Run once on each of the three leaders (fi, se, no).
-- 'walreceiver' is the follower's connection name, so the logical
-- subscriptions (users) never count as the synchronous standby.
ALTER SYSTEM SET synchronous_standby_names = 'walreceiver';
SELECT pg_reload_conf();