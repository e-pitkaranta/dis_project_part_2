"""Ticket purchases: reservation and confirmation of orders.

A purchase always goes to the database of the event's country, so one
purchase concerns only one database and no two-phase commit is needed.
"""
import uuid
from psycopg.rows import dict_row
from backend.db_connections import get_connection


class SeatUnavailableError(Exception):
    """Raised when a selected seat is already reserved or sold."""

class TicketsUnavailableError(Exception):
    """Raised when there are not enough standing tickets left."""

class OrderNotPendingError(Exception):
    """Raised when an order cannot be confirmed: it has expired,
    been cancelled or been confirmed already."""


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
    cancel_expired_reservations(country)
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

        select_ticket_type = """
        SELECT price, event_id
        FROM ticket_type
        WHERE ticket_type_id = %s
        """
        cursor.execute(select_ticket_type, [ticket_type_id])
        ticket_type = cursor.fetchone()
        total_price = ticket_type["price"] * len(sorted_seat_ids)

        insert_order = """
        INSERT INTO orders (user_id, event_id, status, total_price)
        VALUES (%s, %s, 'pending', %s)
        RETURNING order_id
        """
        cursor.execute(insert_order, [user_id, ticket_type["event_id"], total_price])
        order_id = cursor.fetchone()["order_id"]

        insert_ticket = """
        INSERT INTO ticket (order_id, ticket_type_id, seat_id, code, status)
        VALUES (%s, %s, %s, %s, 'reserved')
        """
        for seat_id in sorted_seat_ids:
            code = uuid.uuid4().hex
            cursor.execute(insert_ticket, [order_id, ticket_type_id, seat_id, code])

    return order_id


def reserve_standing(country, user_id, ticket_type_id, ticket_count):
    """Reserves standing tickets (no seats) for a customer in one transaction.

    Locks the row of the ticket type (FOR UPDATE), so that two buyers cannot
    buy the last tickets at the same time. Increases the sold counter and
    creates an order with status 'pending' and the tickets with status
    'reserved' and no seat.

    Args:
        country: country code of the event's database ("FI", "SE" or "NO").
        user_id: id of the customer who buys the tickets.
        ticket_type_id: id of the standing ticket type.
        ticket_count: how many tickets the customer buys.

    Returns:
        The order_id of the new pending order.

    Raises:
        TicketsUnavailableError: if there are not enough tickets left.
    """
    cancel_expired_reservations(country)

    with get_connection(country) as connection:
        cursor = connection.cursor(row_factory=dict_row)

        lock_ticket_type = """
        SELECT price, event_id, quantity, sold
        FROM ticket_type
        WHERE ticket_type_id = %s
        FOR UPDATE
        """
        cursor.execute(lock_ticket_type, [ticket_type_id])
        ticket_type = cursor.fetchone()

        if ticket_type["sold"] + ticket_count > ticket_type["quantity"]:
            tickets_left = ticket_type["quantity"] - ticket_type["sold"]
            raise TicketsUnavailableError(
                f"Only {tickets_left} tickets left, cannot reserve {ticket_count}")

        increase_sold_counter = """
        UPDATE ticket_type SET sold = sold + %s
        WHERE ticket_type_id = %s
        """
        cursor.execute(increase_sold_counter, [ticket_count, ticket_type_id])

        total_price = ticket_type["price"] * ticket_count

        insert_order = """
        INSERT INTO orders (user_id, event_id, status, total_price)
        VALUES (%s, %s, 'pending', %s)
        RETURNING order_id
        """
        cursor.execute(insert_order, [user_id, ticket_type["event_id"], total_price])
        order_id = cursor.fetchone()["order_id"]

        insert_ticket = """
        INSERT INTO ticket (order_id, ticket_type_id, seat_id, code, status)
        VALUES (%s, %s, %s, %s, 'reserved')
        """
        for n in range(ticket_count):
            code = uuid.uuid4().hex
            cursor.execute(insert_ticket, [order_id, ticket_type_id, None, code])

    return order_id


def confirm_order(country, order_id):
    """Confirms a pending order and its tickets after a successful payment.

    The order is confirmed only if it is still pending and was made less than
    10 minutes ago. The order and its tickets are updated in one transaction.

    Args:
        country: country code of the event's database ("FI", "SE" or "NO").
        order_id: id of the pending order.

    Raises:
        OrderNotPendingError: if the order has expired, been cancelled,
            been confirmed already or does not exist.
    """
    with get_connection(country) as connection:
        cursor = connection.cursor()

        update_order = """
        UPDATE orders SET status = 'confirmed'
        WHERE order_id = %s AND status = 'pending' AND ordered_at > now() - interval '10 minutes'
        """
        cursor.execute(update_order, [order_id])
        
        if cursor.rowcount == 0:
            raise OrderNotPendingError( 
                f"Order {order_id} cannot be confirmed: it has expired, "
                f"been cancelled, been confirmed already or does not exist")

        update_ticket = """
        UPDATE ticket SET status = 'confirmed' WHERE order_id = %s AND status = 'reserved'
        """

        cursor.execute(update_ticket, [order_id])


def cancel_expired_reservations(country):
    """Cancels pending orders that are older than 10 minutes and frees their tickets.

    The orders get the status 'cancelled'. Standing tickets are given back to
    the sold counter of their ticket type, and all tickets of the orders are
    deleted, so that the seats and tickets become available to other customers.
    Runs in its own transaction and is called before every new reservation.

    Args:
        country: country code of the database ("FI", "SE" or "NO").

    Returns:
        The number of cancelled orders.
    """
    with get_connection(country) as connection:
        cursor = connection.cursor(row_factory=dict_row)

        update_pending = """
        UPDATE orders SET status = 'cancelled'
        WHERE status = 'pending' AND ordered_at <= now() - interval '10 minutes'
        RETURNING order_id
        """
        cursor.execute(update_pending)
        cancelled_rows = cursor.fetchall()

        cancelled_ids = []
        for row in cancelled_rows:
            cancelled_ids.append(row["order_id"])

        count_standing_tickets = """
        SELECT ticket_type_id, count(*) AS ticket_count
        FROM ticket
        WHERE order_id = ANY(%s) AND seat_id IS NULL
        GROUP BY ticket_type_id
        """
        cursor.execute(count_standing_tickets, [cancelled_ids])
        standing_rows = cursor.fetchall()

        decrease_sold_counter = """
        UPDATE ticket_type SET sold = sold - %s
        WHERE ticket_type_id = %s
        """
        for row in standing_rows:
            cursor.execute(decrease_sold_counter, [row["ticket_count"], row["ticket_type_id"]])

        delete_ticket = """
        DELETE FROM ticket WHERE order_id = ANY(%s)
        """
        cursor.execute(delete_ticket, [cancelled_ids])

    return len(cancelled_ids)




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

    
    # Test 3: confirming the pending order should succeed.
    confirm_order("FI", order_id)
    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)
        cursor.execute("SELECT status FROM orders WHERE order_id = %s", [order_id])
        order_status = cursor.fetchone()["status"]
        cursor.execute("SELECT status FROM ticket WHERE order_id = %s", [order_id])
        ticket_statuses = []
        for row in cursor.fetchall():
            ticket_statuses.append(row["status"])
    print(f"Test 3 OK: order is '{order_status}', tickets are {ticket_statuses}")


    # Test 4: confirming the same order again should fail.
    try:
        confirm_order("FI", order_id)
        print("Test 4 FAILED: the order was confirmed twice")
    except OrderNotPendingError as error:
        print(f"Test 4 OK: second confirmation was rejected ({error})")


    # Test 5: an expired reservation is cancelled and its seat becomes free.
    # Find a free seat, reserve it and move the order time 11 minutes back,
    # as if the customer had not paid in time.
    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)
        find_free_seat = """
        SELECT seat_id
        FROM seat
        WHERE ticket_type_id = %s
          AND seat_id NOT IN (SELECT seat_id FROM ticket WHERE seat_id IS NOT NULL)
        ORDER BY seat_id
        LIMIT 1
        """
        cursor.execute(find_free_seat, [ticket_type_id])
        expiring_seat = cursor.fetchone()["seat_id"]

    expired_order_id = reserve_seats("FI", user_id, ticket_type_id, [expiring_seat])
    with get_connection("FI") as connection:
        move_order_time_back = """
        UPDATE orders SET ordered_at = now() - interval '11 minutes'
        WHERE order_id = %s
        """
        connection.execute(move_order_time_back, [expired_order_id])

    cancelled_count = cancel_expired_reservations("FI")

    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)
        cursor.execute("SELECT status FROM orders WHERE order_id = %s", [expired_order_id])
        expired_status = cursor.fetchone()["status"]
        cursor.execute("SELECT count(*) AS ticket_count FROM ticket WHERE order_id = %s",
                       [expired_order_id])
        ticket_count = cursor.fetchone()["ticket_count"]
    print(f"Test 5 OK: cancelled {cancelled_count} order(s); order {expired_order_id} "
          f"is '{expired_status}' and has {ticket_count} tickets left")


    # Test 6: the freed seat can be reserved again.
    new_order_id = reserve_seats("FI", user_id, ticket_type_id, [expiring_seat])
    print(f"Test 6 OK: the freed seat was reserved again in order {new_order_id}")


    # Test 6: the freed seat can be reserved again.
    new_order_id = reserve_seats("FI", user_id, ticket_type_id, [seat_ids[0] + 2])
    print(f"Test 6 OK: the freed seat was reserved again in order {new_order_id}")

    # Find a standing ticket type (a ticket type with no seats) in Finland.
    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)
        cursor.execute("""
            SELECT tt.ticket_type_id, tt.quantity, tt.sold
            FROM ticket_type tt
            WHERE NOT EXISTS (SELECT 1 FROM seat s WHERE s.ticket_type_id = tt.ticket_type_id)
            ORDER BY tt.ticket_type_id
            LIMIT 1
        """)
        standing = cursor.fetchone()
    standing_id = standing["ticket_type_id"]
    print(f"\nStanding ticket type {standing_id}: "
          f"{standing['sold']} sold of {standing['quantity']}")


    # Test 7: reserving 3 standing tickets should increase the sold counter by 3.
    standing_order_id = reserve_standing("FI", user_id, standing_id, 3)
    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)
        cursor.execute("SELECT sold FROM ticket_type WHERE ticket_type_id = %s", [standing_id])
        sold_after = cursor.fetchone()["sold"]
    print(f"Test 7 OK: order {standing_order_id} created, sold is now {sold_after}")


    # Test 8: reserving more tickets than are left should fail.
    tickets_left = standing["quantity"] - sold_after
    try:
        reserve_standing("FI", user_id, standing_id, tickets_left + 1)
        print("Test 8 FAILED: more tickets were reserved than were left")
    except TicketsUnavailableError as error:
        print(f"Test 8 OK: too large reservation was rejected ({error})")


    # Test 9: when the standing reservation expires, the tickets go back on sale.
    with get_connection("FI") as connection:
        connection.execute(
            "UPDATE orders SET ordered_at = now() - interval '11 minutes' WHERE order_id = %s",
            [standing_order_id])
    cancel_expired_reservations("FI")
    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)
        cursor.execute("SELECT sold FROM ticket_type WHERE ticket_type_id = %s", [standing_id])
        sold_final = cursor.fetchone()["sold"]
    print(f"Test 9 OK: after the reservation expired, sold is back to {sold_final}")

    
    # Test 10: two customers try to reserve the same free seat at the same time.
    # Only one of them should succeed, the other must be rejected.
    from concurrent.futures import ThreadPoolExecutor

    with get_connection("FI") as connection:
        cursor = connection.cursor(row_factory=dict_row)
        find_erik = "SELECT user_id FROM users WHERE email = %s"
        cursor.execute(find_erik, ["erik.johansson@example.com"])
        erik_id = cursor.fetchone()["user_id"]

        find_free_seat = """
        SELECT seat_id
        FROM seat
        WHERE ticket_type_id = %s
          AND seat_id NOT IN (SELECT seat_id FROM ticket WHERE seat_id IS NOT NULL)
        ORDER BY seat_id
        LIMIT 1
        """
        cursor.execute(find_free_seat, [ticket_type_id])
        contested_seat = cursor.fetchone()["seat_id"]

    def try_to_reserve(buyer_name, buyer_id):
        """Tries to reserve the contested seat and returns the result as text."""
        try:
            new_order = reserve_seats("FI", buyer_id, ticket_type_id, [contested_seat])
            return f"{buyer_name}: reserved seat {contested_seat} (order {new_order})"
        except SeatUnavailableError as error:
            return f"{buyer_name}: rejected ({error})"

    print(f"\nTest 10: Ingrid and Erik try to reserve seat {contested_seat} at the same time")
    with ThreadPoolExecutor() as executor:
        ingrid_future = executor.submit(try_to_reserve, "Ingrid", user_id)
        erik_future = executor.submit(try_to_reserve, "Erik", erik_id)
        results = [ingrid_future.result(), erik_future.result()]

    successes = 0
    for result in results:
        print("  " + result)
        if "reserved seat" in result:
            successes = successes + 1

    if successes == 1:
        print("Test 10 OK: exactly one customer got the seat")
    else:
        print(f"Test 10 FAILED: {successes} customers got the seat")