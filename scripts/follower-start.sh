#!/bin/bash
# Starts a PostgreSQL follower (standby) container.
# On the first start the data directory is empty, so we copy it from the leader.
# On later starts the copy already exists and we only start PostgreSQL.
set -e   # stop the script immediately if any command fails

# PG_VERSION exists only if a database has already been created here
if [ ! -s "$PGDATA/PG_VERSION" ]; then

  echo "Waiting for the leader..."
  # pg_isready checks if the leader accepts connections --> retry every second
  until pg_isready -h "$LEADER_HOST" -p 5432; do
    sleep 1
  done

  echo "Copying data from the leader..."
  # pg_basebackup options:
  #   -h  host to copy from (the leader)
  #   -p  port inside the Docker network
  #   -U  account used to log in (replication-only account)
  #   -D  directory where the copy is written
  #   -R  write the settings that make this server a follower (read-only)
  #   -X stream  also copy the write-ahead log (WAL) during the copy
  # gosu runs the command as the postgres user, which owns the data directory
  gosu postgres env PGPASSWORD="$REPLICATOR_PASSWORD" \
    pg_basebackup -h "$LEADER_HOST" -p 5432 -U replicator \
    -D "$PGDATA" -R -X stream
fi

# Start PostgreSQL as the postgres user.
# exec replaces this script with the server so Docker stops it cleanly.
exec gosu postgres postgres