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

def get_connection(country):
    """Opens a connection to the leader database of the given country.

    Args:
        country: country code "FI", "SE" or "NO" (lowercase also works if needed).

    Returns:
        An open psycopg connection to the leader of that country.

    Raises:
        ValueError: if the country code is not FI, SE or NO.
    """
    country = country.upper()
    
    if country not in LEADER_PORTS:
        raise ValueError(f"Unknown country: {country}")
    
    connection = psycopg.connect(host="localhost", port=LEADER_PORTS[country], dbname="nordtix", user="nordtix", password=os.environ["POSTGRES_PASSWORD"])
    return connection

if __name__ == "__main__":

    for country in LEADER_PORTS:
        connection = get_connection(country)
        result = connection.execute("SELECT count(*) FROM event")
        event_count = result.fetchone()[0]
        print(f"{country}: {event_count} events")
        connection.close()