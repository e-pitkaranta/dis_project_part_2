"""Ticket purchases: reservation and confirmation of orders.

A purchase always goes to the database of the event's country, so one
purchase concerns only one database and no two-phase commit is needed.
"""
import uuid
from psycopg.rows import dict_row
from backend.db_connections import get_connection


class SeatUnavailableError(Exception):
    """Raised when a selected seat is already reserved or sold."""


def reserve_seats(country, user_id, ticket_type_id, seat_ids):
    """Reserves the selected seats for a customer in one transaction.

    Locks the seats in seat_id order (FOR UPDATE), so that two buyers cannot
    reserve the same seats at the same time and deadlocks are avoided.
    Creates an order with status 'pending' and one ticket per seat with
    status 'reserved'.

    Args:
        country: country code of the event's database ("FI", "SE" or "NO").
        user_id: id of the customer who buys the tickets.
        ticket_type_id: id of the seated ticket type.
        seat_ids: list of the selected seat ids.

    Returns:
        The order_id of the new pending order.

    Raises:
        SeatUnavailableError: if a seat does not exist for this ticket type
        or is already reserved or sold.
    """

    sorted_seat_ids = sorted(seat_ids)

    with get_connection(country) as connection:
        cursor = connection.cursor(row_factory=dict_row)

        lock_seats_query = """
            SELECT s.seat_id
            FROM seat s
            WHERE s.seat_id = ANY(%s) AND s.ticket_type_id = %s
            ORDER BY s.seat_id
            FOR UPDATE
        """
        cursor.execute(lock_seats_query, [sorted_seat_ids, ticket_type_id])
        locked_seats = cursor.fetchall()


        if len(locked_seats) != len(sorted_seat_ids):
            raise SeatUnavailableError(
                f"Some of the seats {sorted_seat_ids} do not belong to ticket type {ticket_type_id}")

        taken_seats_query = """
            SELECT t.seat_id
            FROM ticket t
            WHERE t.seat_id = ANY(%s)
        """
        cursor.execute(taken_seats_query, [sorted_seat_ids])
        taken_rows = cursor.fetchall()

        if taken_rows:
            taken_ids = []
            for row in taken_rows:
                taken_ids.append(row["seat_id"])
            raise SeatUnavailableError(f"Seats already reserved or sold: {taken_ids}")


        cursor.execute(
            "SELECT price, event_id FROM ticket_type WHERE ticket_type_id = %s",
            [ticket_type_id])
        ticket_type = cursor.fetchone()
        total_price = ticket_type["price"] * len(sorted_seat_ids)

        cursor.execute("""
            INSERT INTO orders (user_id, event_id, status, total_price)
            VALUES (%s, %s, 'pending', %s)
            RETURNING order_id
        """, [user_id, ticket_type["event_id"], total_price])
        order_id = cursor.fetchone()["order_id"]


        for seat_id in sorted_seat_ids:
            code = uuid.uuid4().hex   # unique code for the QR code
            cursor.execute("""
                INSERT INTO ticket (order_id, ticket_type_id, seat_id, code, status)
                VALUES (%s, %s, %s, %s, 'reserved')
            """, [order_id, ticket_type_id, seat_id, code])

    return order_id

if __name__ == "__main__":
    # Find test data from the Finnish database: a Norwegian customer (Ingrid)
    # and the first two free seats of one seated ticket type.
    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)

        cursor.execute("SELECT user_id FROM users WHERE email = %s",
                       ["ingrid.solberg@example.com"])
        user_id = cursor.fetchone()["user_id"]

        cursor.execute("""
            SELECT s.ticket_type_id
            FROM seat s
            WHERE s.seat_id NOT IN (SELECT seat_id FROM ticket WHERE seat_id IS NOT NULL)
            ORDER BY s.seat_id
            LIMIT 1
        """)
        ticket_type_id = cursor.fetchone()["ticket_type_id"]

        cursor.execute("""
            SELECT seat_id
            FROM seat
            WHERE ticket_type_id = %s
              AND seat_id NOT IN (SELECT seat_id FROM ticket WHERE seat_id IS NOT NULL)
            ORDER BY seat_id
            LIMIT 2
        """, [ticket_type_id])
        free_seats = cursor.fetchall()

    seat_ids = []
    for seat in free_seats:
        seat_ids.append(seat["seat_id"])
    print(f"Customer {user_id} tries to reserve seats {seat_ids} "
          f"(ticket type {ticket_type_id})")

    # Test 1: reserving free seats should succeed.
    order_id = reserve_seats("FI", user_id, ticket_type_id, seat_ids)
    print(f"Test 1 OK: order {order_id} created with status 'pending'")

    # Test 2: reserving the same seats again should fail.
    try:
        reserve_seats("FI", user_id, ticket_type_id, seat_ids)
        print("Test 2 FAILED: the same seats were reserved twice")
    except SeatUnavailableError as error:
        print(f"Test 2 OK: second reservation was rejected ({error})")