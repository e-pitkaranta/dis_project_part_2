-- Run on the FI leader. Publishes the users table for SE and NO.
-- The replicator role needs SELECT for the first copy of the table.
CREATE PUBLICATION users_publication FOR TABLE users;
GRANT SELECT ON users TO replicator;