CREATE SUBSCRIPTION users_subscription_no
    CONNECTION 'host=fi-leader port=5432 dbname=nordtix user=replicator password=${REPLICATOR_PASSWORD}'
    PUBLICATION users_publication;