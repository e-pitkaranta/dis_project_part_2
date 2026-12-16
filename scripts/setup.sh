#!/bin/bash
# Builds the whole NordTix system from an empty state with one command:
#   docker compose down -v      (only if an old system exists)
#   scripts/setup.sh
# Run it from any folder, with the Python packages of requirements.txt installed.
set -e   # stop the script immediately if any command fails

# Work in the project root, so that the relative paths below work
cd "$(dirname "$0")/.."

# Load POSTGRES_PASSWORD and REPLICATOR_PASSWORD from .env.
# set -a exports them, so that docker compose and seed.py also see them.
set -a
source .env
set +a

LEADERS="fi-leader se-leader no-leader"
FOLLOWERS="fi-follower se-follower no-follower"


# Runs SQL in a container. The SQL is read from stdin (a file or a heredoc).
# ON_ERROR_STOP makes psql fail on the first error, so set -e stops the script.
run_sql() {
  container=$1
  shift
  docker compose exec -T "$container" \
    psql -U nordtix -d nordtix -q -v ON_ERROR_STOP=1 "$@"
}

# Runs one query in a container and prints only the result value.
query_value() {
  container=$1
  query=$2
  docker compose exec -T "$container" psql -U nordtix -d nordtix -Atc "$query"
}

# Waits until the server in the container accepts TCP connections.
# TCP (-h 127.0.0.1) is used on purpose: during its first start the image
# runs a temporary server that only listens on a socket, and we must not
# send SQL to that one.
wait_for_server() {
  container=$1
  until docker compose exec -T "$container" pg_isready -h 127.0.0.1 -U nordtix -q; do
    sleep 1
  done
}


echo "== 1. Starting the leaders"
docker compose up -d $LEADERS
for leader in $LEADERS; do
  wait_for_server "$leader"
done

# The script expects empty databases: stop if the schema already exists.
table_exists_query="SELECT to_regclass('users') IS NOT NULL"
if [ "$(query_value fi-leader "$table_exists_query")" = "t" ]; then
  echo "The database already exists. Run 'docker compose down -v' first."
  exit 1
fi


echo "== 2. Creating the tables on every leader"
# Every country has the same six tables. Events, tickets and orders
# are stored only in the database of the event's country.
for leader in $LEADERS; do
  run_sql "$leader" < sql/schema.sql
done


echo "== 3. Setting the id ranges of SE and NO"
# FI starts from 1, SE from 1 000 000 and NO from 2 000 000, so that
# event and ticket type ids are unique across all three databases.
run_sql se-leader < sql/id_ranges_se.sql
run_sql no-leader < sql/id_ranges_no.sql


echo "== 4. Creating the replicator role on every leader"
# The followers (pg_basebackup) and the users subscriptions log in as
# this role. psql replaces :'password' with the quoted password.
create_replicator_role="CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD :'password';"
for leader in $LEADERS; do
  echo "$create_replicator_role" | run_sql "$leader" -v password="$REPLICATOR_PASSWORD"
done


echo "== 5. Allowing replication connections in pg_hba.conf"
# The default pg_hba.conf of the image allows normal connections from
# other containers, but not replication connections, which pg_basebackup
# and streaming replication need. pg_reload_conf() applies the change.
hba_line="host replication replicator all scram-sha-256"
reload_config="SELECT pg_reload_conf();"
for leader in $LEADERS; do
  docker compose exec -T "$leader" bash -c "echo '$hba_line' >> \"\$PGDATA/pg_hba.conf\""
  echo "$reload_config" | run_sql "$leader"
done


echo "== 6. Publishing the users table on the FI leader"
# Users are created only in Finland and copied to SE and NO with logical
# replication. The replicator role needs SELECT for the first copy.
run_sql fi-leader < sql/replication_fi.sql


echo "== 7. Subscribing to the users table on SE and NO"
# The subscription files contain the text ${REPLICATOR_PASSWORD}.
# It is replaced with the real password before the SQL is sent.
for country in se no; do
  subscription_sql=$(cat "sql/subscription_$country.sql")
  subscription_sql=${subscription_sql//'${REPLICATOR_PASSWORD}'/$REPLICATOR_PASSWORD}
  echo "$subscription_sql" | run_sql "$country-leader"
done


echo "== 8. Starting the followers"
# Started only now, because follower-start.sh copies the leader with
# pg_basebackup as the replicator role, so the role and the pg_hba line
# must exist. The copy also includes the tables and id ranges.
docker compose up -d $FOLLOWERS
for follower in $FOLLOWERS; do
  wait_for_server "$follower"
done

# Wait until each leader sees its follower streaming WAL.
streaming_query="SELECT count(*) FROM pg_stat_replication WHERE application_name = 'walreceiver' AND state = 'streaming'"
for leader in $LEADERS; do
  until [ "$(query_value "$leader" "$streaming_query")" = "1" ]; do
    sleep 1
  done
done


echo "== 9. Turning on synchronous replication"
# Done after the followers are streaming: a synchronous leader waits for
# its follower on every commit, so without a follower commits would hang.
for leader in $LEADERS; do
  run_sql "$leader" < sql/sync_replication.sql
done


echo "== 10. Adding the mock data"
python scripts/seed.py


echo "== Done. Replication state on the FI leader:"
replication_state_query="SELECT application_name, state, sync_state FROM pg_stat_replication"
query_value fi-leader "$replication_state_query"
