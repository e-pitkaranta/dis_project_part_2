-- Run on the SE leader. Copies the users table from the FI leader.
-- scripts/setup.sh fills in the password placeholder from .env before running this.
CREATE SUBSCRIPTION users_subscription_se
    CONNECTION 'host=fi-leader port=5432 dbname=nordtix user=replicator password=${REPLICATOR_PASSWORD}'
    PUBLICATION users_publication;