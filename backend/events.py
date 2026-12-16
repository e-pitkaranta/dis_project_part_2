"""Reads events from the country-specific databases and combines the results.

The backend sends the query to each selected country's database, combines
the returned events into one list and sorts them by start time.
"""
from backend.db_connections import get_connection
from psycopg.rows import dict_row
from concurrent.futures import ThreadPoolExecutor
from backend.orders import cancel_expired_reservations

def fetch_events_from_country(country, search_text=None, event_type=None):
    """Fetches upcoming events from one country's leader database.
        if the leader is down, the events are read from the country's follower.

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

    with get_connection(country, allow_follower=True) as connection:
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


def get_ticket_types(country, event_id):
    """Fetches the ticket types of one event and how many tickets are left.

    Expired reservations are cancelled first, so that their tickets are
    counted as available again.

    Args:
        country: country code of the event's database ("FI", "SE" or "NO").
        event_id: id of the event.

    Returns:
        A list of ticket types as dictionaries, cheapest first. Each has
        ticket_type_id, name, price, is_seated (True for seated ticket types)
        and available (free seats or standing tickets left).
    """
    cancel_expired_reservations(country)

    with get_connection(country) as connection:
        cursor = connection.cursor(row_factory=dict_row)

        ticket_types_query = """
        SELECT tt.ticket_type_id, tt.name, tt.price,
               EXISTS (SELECT 1 FROM seat s WHERE s.ticket_type_id = tt.ticket_type_id) AS is_seated,
               tt.quantity - tt.sold AS standing_left,
               (SELECT count(*)
                FROM seat s
                WHERE s.ticket_type_id = tt.ticket_type_id
                AND NOT EXISTS (SELECT 1 FROM ticket t WHERE t.seat_id = s.seat_id)) AS free_seats
        FROM ticket_type tt
        WHERE tt.event_id = %s
        ORDER BY tt.price
        """
        cursor.execute(ticket_types_query, [event_id])
        rows = cursor.fetchall()

    ticket_types = []
    for row in rows:
        if row["is_seated"]:
            available = row["free_seats"]
        else:
            available = row["standing_left"]

        ticket_type = {
            "ticket_type_id": row["ticket_type_id"],
            "name": row["name"],
            "price": row["price"],
            "is_seated": row["is_seated"],
            "available": available,
        }
        ticket_types.append(ticket_type)

    return ticket_types


def get_seats(country, ticket_type_id):
    """Fetches the seats of a seated ticket type and whether each seat is taken.

    Expired reservations are cancelled first, so that their seats are shown
    as free. Used to draw the seat map.

    Args:
        country: country code of the event's database ("FI", "SE" or "NO").
        ticket_type_id: id of the seated ticket type.

    Returns:
        A list of seats as dictionaries, in seat_id order. Each has seat_id,
        label (e.g. "Row 1, seat 3") and is_taken (True if a ticket uses the seat).
    """
    cancel_expired_reservations(country)

    with get_connection(country) as connection:
        cursor = connection.cursor(row_factory=dict_row)

        seats_query = """
        SELECT s.seat_id, s.label,
               EXISTS (SELECT 1 FROM ticket t WHERE t.seat_id = s.seat_id) AS is_taken
        FROM seat s
        WHERE s.ticket_type_id = %s
        ORDER BY s.seat_id
        """
        cursor.execute(seats_query, [ticket_type_id])
        seats = cursor.fetchall()

    return seats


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


    # Test 4: ticket types of one event (Helsinki Winter Concert).
    print("\n--- Ticket types of Helsinki Winter Concert ---")
    events = browse_events(["FI"], search_text="Helsinki Winter")
    event_id = events[0]["event_id"]
    ticket_types = get_ticket_types("FI", event_id)
    for ticket_type in ticket_types:
        print(f"{ticket_type['name']}: {ticket_type['price']} €, "
              f"seated: {ticket_type['is_seated']}, available: {ticket_type['available']}")


    # Test 5: seats of the seated ticket type.
    for ticket_type in ticket_types:
        if ticket_type["is_seated"]:
            seats = get_seats("FI", ticket_type["ticket_type_id"])
            taken_count = 0
            for seat in seats:
                if seat["is_taken"]:
                    taken_count = taken_count + 1
            print(f"\n--- Seats of {ticket_type['name']} ---")
            print(f"{len(seats)} seats, {taken_count} taken, {len(seats) - taken_count} free")
            print("First 3 seats:")
            for seat in seats[:3]:
                print(f"  {seat['label']}: taken = {seat['is_taken']}")