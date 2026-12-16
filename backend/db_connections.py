"""Opens connections to the leader databases of each country (FI, SE, NO).

The backend uses this module to find the right database for each country,
so that other files do not need to know the ports.
"""

import os
import psycopg


LEADER_PORTS = {
    "FI": 5433,
    "SE": 5435,
    "NO": 5437
}

FOLLOWER_PORTS = {
    "FI": 5434,
    "SE": 5436,
    "NO": 5438
}


def get_connection(country, allow_follower=False):
    """Opens a connection to the leader database of the given country.

    If allow_follower is True and the leader does not answer, the connection
    is opened to the country's follower instead. The follower is read-only,
    so only functions that only read data may allow it.

    Args:
        country: country code "FI", "SE" or "NO" (lowercase also works if needed).
        allow_follower: True if a read-only follower is good enough
        when the leader is down (default False).

    Returns:
        An open psycopg connection to the leader (or to the follower).

    Raises:
        ValueError: if the country code is not FI, SE or NO.
        psycopg.OperationalError: if the database cannot be reached.
    """
    country = country.upper()

    if country not in LEADER_PORTS:
        raise ValueError(f"Unknown country: {country}")

    try:
        connection = psycopg.connect(host="localhost", port=LEADER_PORTS[country], dbname="nordtix",
                                     user="nordtix", password=os.environ["POSTGRES_PASSWORD"],
                                     connect_timeout=2)
    except psycopg.OperationalError:
        # The leader does not answer. Readers may use the follower, writers may not.
        if not allow_follower:
            raise
        connection = psycopg.connect(host="localhost", port=FOLLOWER_PORTS[country], dbname="nordtix",
                                     user="nordtix", password=os.environ["POSTGRES_PASSWORD"],
                                     connect_timeout=2)
    return connection

if __name__ == "__main__":

    for country in LEADER_PORTS:
        connection = get_connection(country)
        result = connection.execute("SELECT count(*) FROM event")
        event_count = result.fetchone()[0]
        print(f"{country}: {event_count} events")
        connection.close()