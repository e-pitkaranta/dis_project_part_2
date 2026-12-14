"""Reads events from the country-specific databases and combines the results.

The backend sends the query to each selected country's database, combines
the returned events into one list and sorts them by start time.
"""
from backend.db_connections import get_connection
from psycopg.rows import dict_row
from concurrent.futures import ThreadPoolExecutor

def fetch_events_from_country(country, search_text=None, event_type=None):
    """Fetches upcoming events from one country's leader database.

    Args:
        country: country code "FI", "SE" or "NO".
        search_text: optional text to search from event names (case-insensitive).
        event_type: optional event type, e.g. "concert", "festival" or "play".

    Returns:
        A list of events as dictionaries, sorted by start time. Each event has
        event_id, name, type, country, venue, starts_at and min_price
        (the cheapest ticket price of the event).
    """
    conditions = ["e.starts_at >= now()"]
    params = []

    if search_text:
        conditions.append("e.name ILIKE %s")
        params.append(f"%{search_text}%")

    if event_type:
        conditions.append("e.type = %s")
        params.append(event_type)

    where_clause = " AND ".join(conditions)

    # Query for event search.
    search_query = f"""
    SELECT  e.event_id, e.name, e.type, e.country, e.venue, e.starts_at, MIN(tt.price) AS min_price
    FROM event e JOIN ticket_type tt ON tt.event_id = e.event_id
    WHERE {where_clause}
    GROUP BY e.event_id
    ORDER BY e.starts_at
    """

    with get_connection(country) as connection:
        cursor = connection.cursor(row_factory=dict_row)
        cursor.execute(search_query, params)
        rows = cursor.fetchall()

    return rows

def browse_events(countries, search_text=None, event_type=None):
    """Fetches upcoming events from several countries and combines them into one list.

    The queries are sent to the countries' databases in parallel, so the
    total time is the response time of the slowest database, not the sum.

    Args:
        countries: list of country codes, e.g. ["SE", "NO"].
        search_text: optional text to search from event names (case-insensitive).
        event_type: optional event type, e.g. "concert", "festival" or "play".

    Returns:
        A list of events from all the given countries as dictionaries,
        sorted by start time. Each event has the same fields as in
        fetch_events_from_country.
    """

    all_events = []

    with ThreadPoolExecutor() as executor:
        futures = []
        
        for country in countries:
            future = executor.submit(fetch_events_from_country, country, search_text, event_type)
            futures.append(future)

        for future in futures:
            rows = future.result()
            all_events.extend(rows)

    all_events.sort(key=get_start_time)

    return all_events

def get_start_time(event):
    """Returns the start time of an event. Used as the sort key in browse_events."""
    
    return event["starts_at"]

if __name__ == "__main__":
    # Test 1: browse two countries, results should be mixed and sorted by time.
    print("--- SE + NO ---")
    events = browse_events(["SE", "NO"])
    for event in events:
        print(f"{event['starts_at']}  {event['country']}  {event['name']}  from {event['min_price']} €")

    # Test 2: text search across all three countries.
    print("\n--- All countries, search 'jazz' ---")
    events = browse_events(["FI", "SE", "NO"], search_text="jazz")
    for event in events:
        print(f"{event['starts_at']}  {event['country']}  {event['name']}  from {event['min_price']} €")

    # Test 3: filter by event type in one country.
    print("\n--- FI, type 'play' ---")
    events = browse_events(["FI"], event_type="play")
    for event in events:
        print(f"{event['starts_at']}  {event['country']}  {event['name']}  from {event['min_price']} €")