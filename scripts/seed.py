# Adds the mock data: users to FI (replicated to SE and NO), and events,
# ticket types, seats and orders to each country's own database.
# Run by scripts/setup.sh. Needs POSTGRES_PASSWORD from .env.
import os
import random
import time
import uuid
import psycopg
import bcrypt
from psycopg.types.json import Jsonb

# Connections to the leaders of FI, SE and NO
connection_fi = psycopg.connect(host="localhost", port=5433, dbname="nordtix", user="nordtix", password=os.environ["POSTGRES_PASSWORD"])
connection_se = psycopg.connect(host="localhost", port=5435, dbname="nordtix", user="nordtix", password=os.environ["POSTGRES_PASSWORD"])
connection_no = psycopg.connect(host="localhost", port=5437, dbname="nordtix", user="nordtix", password=os.environ["POSTGRES_PASSWORD"])

# All test users get the same password, salasana123, stored as a bcrypt hash
password_hash = bcrypt.hashpw("salasana123".encode(), bcrypt.gensalt()).decode()

users = [
    # (name, email, country, role)
    ("Admin Nordtix", "admin@nordtix.example", "FI", "administrator"),

    ("Matti Virtanen", "matti.virtanen@example.com", "FI", "organizer"),
    ("Anna Lindqvist", "anna.lindqvist@example.com", "SE", "organizer"),
    ("Ola Hansen", "ola.hansen@example.com", "NO", "organizer"),

    ("Sara Korhonen", "sara.korhonen@example.com", "FI", "ticket_checker"),
    ("Jonas Berg", "jonas.berg@example.com", "SE", "ticket_checker"),

    ("Laura Nieminen", "laura.nieminen@example.com", "FI", "customer"),
    ("Juhani Mäkinen", "juhani.makinen@example.com", "FI", "customer"),
    ("Aino Heikkinen", "aino.heikkinen@example.com", "FI", "customer"),
    ("Mikko Laine", "mikko.laine@example.com", "FI", "customer"),
    ("Tiina Koskinen", "tiina.koskinen@example.com", "FI", "customer"),
    ("Pekka Järvinen", "pekka.jarvinen@example.com", "FI", "customer"),
    ("Sanna Lehtonen", "sanna.lehtonen@example.com", "FI", "customer"),
    ("Ville Salminen", "ville.salminen@example.com", "FI", "customer"),

    ("Erik Johansson", "erik.johansson@example.com", "SE", "customer"),
    ("Maria Nilsson", "maria.nilsson@example.com", "SE", "customer"),
    ("Lars Eriksson", "lars.eriksson@example.com", "SE", "customer"),
    ("Sofia Karlsson", "sofia.karlsson@example.com", "SE", "customer"),
    ("Oskar Persson", "oskar.persson@example.com", "SE", "customer"),
    ("Emma Olsson", "emma.olsson@example.com", "SE", "customer"),
    ("Anders Svensson", "anders.svensson@example.com", "SE", "customer"),

    ("Ingrid Solberg", "ingrid.solberg@example.com", "NO", "customer"),
    ("Magnus Andersen", "magnus.andersen@example.com", "NO", "customer"),
    ("Kari Johansen", "kari.johansen@example.com", "NO", "customer"),
    ("Henrik Larsen", "henrik.larsen@example.com", "NO", "customer"),
    ("Nora Berg", "nora.berg@example.com", "NO", "customer"),
    ("Lars Pedersen", "lars.pedersen@example.com", "NO", "customer"),
    ("Thea Kristiansen", "thea.kristiansen@example.com", "NO", "customer"),
]

fi_events = [
    # (name, type, venue, starts_at, duration_min, age_limit, extra_info, ticket_types)
    # ticket type: (name, price, quantity, rows, seats_per_row); 0 rows = standing tickets
    ("Helsinki Winter Concert", "concert", "Helsinki Ice Hall", "2027-02-14 19:00", 150, 0,
     {"stages": 1},
     [("Standard", 49.90, 500, 0, 0), ("VIP", 129.00, 60, 6, 10)]),

    ("Tampere Summer Night Festival", "festival", "Tampere Stadium", "2027-07-09 16:00", 600, 16,
     {"stages": 3, "camping": True},
     [("Standard", 79.00, 4000, 0, 0), ("VIP", 189.00, 300, 10, 30)]),

    ("Hamlet at Turku City Theatre", "play", "Turku City Theatre", "2027-03-20 18:30", 170, 12,
     {"program": "Hamlet", "intermission_min": 20},
     [("Stalls", 65.00, 120, 8, 15), ("Balcony", 45.00, 60, 4, 15)]),

    ("Oulu Rock Night", "concert", "Oulu Arena", "2027-04-10 20:00", 180, 18,
     {"stages": 1, "support_acts": 2},
     [("Standard", 55.00, 1500, 0, 0), ("VIP", 140.00, 80, 8, 10)]),

    ("Kuopio Jazz Evening", "concert", "Kuopio Music Centre", "2027-05-22 19:00", 120, 0,
     {"genre": "jazz"},
     [("General", 39.00, 200, 0, 0), ("Premium", 79.00, 100, 5, 20)]),
]

se_events = [
    ("Stockholm Midsummer Festival", "festival", "Gärdet Arena", "2027-06-25 15:00", 540, 16,
     {"stages": 4, "camping": False},
     [("Standard", 85.00, 3000, 0, 0), ("VIP", 195.00, 200, 10, 20)]),

    ("Gothenburg Symphony Night", "concert", "Gothenburg Concert Hall", "2027-03-05 19:00", 130, 0,
     {"genre": "classical"},
     [("Stalls", 75.00, 150, 10, 15), ("Balcony", 55.00, 80, 4, 20)]),

    ("Malmö Pop Night", "concert", "Malmö Arena", "2027-04-17 20:00", 150, 12,
     {"stages": 1, "support_acts": 1},
     [("Standard", 60.00, 2000, 0, 0), ("VIP", 150.00, 100, 10, 10)]),

    ("Uppsala Student Revue", "play", "Uppsala Theatre", "2027-05-08 18:00", 140, 12,
     {"program": "Revue", "intermission_min": 15},
     [("Stalls", 40.00, 90, 6, 15), ("Balcony", 28.00, 50, 5, 10)]),

    ("Lund Folk Evening", "concert", "Lund Concert Hall", "2027-02-27 19:30", 110, 0,
     {"genre": "folk"},
     [("General", 35.00, 250, 0, 0), ("Premium", 70.00, 60, 6, 10)]),
]

no_events = [
    ("Oslo Fjord Festival", "festival", "Oslo Harbour Park", "2027-08-13 15:00", 660, 16,
     {"stages": 3, "camping": True},
     [("Standard", 95.00, 3500, 0, 0), ("VIP", 220.00, 250, 10, 25)]),

    ("Bergen Jazz Weekend", "concert", "Bergen Concert Hall", "2027-05-29 19:00", 150, 0,
     {"genre": "jazz"},
     [("Stalls", 70.00, 140, 7, 20), ("Balcony", 50.00, 60, 3, 20)]),

    ("Trondheim Rock Night", "concert", "Trondheim Arena", "2027-03-27 20:00", 180, 18,
     {"stages": 1, "support_acts": 2},
     [("Standard", 65.00, 1800, 0, 0), ("VIP", 160.00, 90, 9, 10)]),

    ("A Doll's House at Stavanger Theatre", "play", "Stavanger Theatre", "2027-04-24 18:30", 160, 12,
     {"program": "A Doll's House", "intermission_min": 20},
     [("Stalls", 72.00, 100, 10, 10), ("Balcony", 48.00, 60, 4, 15)]),

    ("Tromsø Northern Lights Concert", "concert", "Tromsø Culture House", "2027-01-30 20:00", 110, 0,
     {"genre": "chamber"},
     [("General", 45.00, 180, 0, 0), ("Premium", 90.00, 60, 6, 10)]),
]

def seed_users(connection):
    """Inserts the users into the Finnish database.

    Users are created only in Finland. Logical replication copies them
    to the Swedish and Norwegian databases.
    """
    # ON CONFLICT skips users that already exist, so the script can be run again.
    insert_user = """
    INSERT INTO users (name, email, password_hash, country, role)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (email) DO NOTHING
    """
    for name, email, country, role in users:
        connection.execute(insert_user, (name, email, password_hash, country, role))

    connection.commit()

def wait_for_users(connection, expected_count):
    """Waits until logical replication has copied all users to this database.

    Events and orders refer to users, so they can be added only after this.
    Stops with an error if the users have not arrived in 30 seconds.
    """
    count_users = "SELECT count(*) FROM users"

    for attempt in range(30):
        result = connection.execute(count_users)
        user_count = result.fetchone()[0]
        if user_count >= expected_count:
            return
        time.sleep(1)

    raise RuntimeError(f"Users were not replicated: {user_count} of {expected_count} arrived")

def seed_events(connection, organizer_id, country, events):
    """Inserts events, ticket types and seats into one country's database."""

    # Remove old event data so that the script can be run again safely.
    connection.execute("TRUNCATE ticket_type, event CASCADE")

    for name, event_type, venue, starts_at, duration_min, age_limit, extra_info, ticket_types in events:
        # RETURNING event_id gives back the id that the database just created.
        result = connection.execute(
            "INSERT INTO event (organizer_id, name, type, country, venue, starts_at, duration_min, age_limit, extra_info) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING event_id",
            (organizer_id, name, event_type, country, venue, starts_at, duration_min, age_limit, Jsonb(extra_info)))
        event_id = result.fetchone()[0]

        # Insert the ticket types of this event using the id we just got.
        for tt_name, price, quantity, rows, seats_per_row in ticket_types:
            result = connection.execute(
                "INSERT INTO ticket_type (event_id, name, price, quantity) VALUES (%s, %s, %s, %s) RETURNING ticket_type_id",
                (event_id, tt_name, price, quantity))
            ticket_type_id = result.fetchone()[0]

            if rows > 0:
                for row in range(1, rows + 1):
                    for seat in range(1, seats_per_row + 1):
                        label = f"Row {row}, seat {seat}"
                        connection.execute(
                            "INSERT INTO seat (ticket_type_id, label) VALUES (%s, %s)",
                            (ticket_type_id, label))
                

    connection.commit()

def seed_orders(connection, count):
    """Creates confirmed orders for random customers and ticket types.

    Args:
        connection: an open connection to one country's leader database.
        count: how many orders to create.
    """
    result = connection.execute(
        "SELECT user_id FROM users WHERE role = 'customer'"
    )
    customers = result.fetchall()

    result = connection.execute(
        "SELECT ticket_type_id, event_id, price FROM ticket_type"
    )
    ticket_types = result.fetchall()

    for i in range(count):
        customer = random.choice(customers)
        ticket_type = random.choice(ticket_types)
        quantity = random.randint(1, 3)

        customer_id = customer[0]
        ticket_type_id = ticket_type[0]
        event_id = ticket_type[1]
        price = ticket_type[2]
        total_price = price * quantity

        result = connection.execute(
            "INSERT INTO orders (user_id, event_id, status, total_price) "
            "VALUES (%s, %s, %s, %s) RETURNING order_id",
            (customer_id, event_id, "confirmed", total_price))
        order_id = result.fetchone()[0]

        # Find free seats for this ticket type (seats that no ticket uses yet).
        # A standing ticket type has no seats, so this list is empty for it.
        result = connection.execute(
            "SELECT seat_id FROM seat WHERE ticket_type_id = %s "
            "AND seat_id NOT IN (SELECT seat_id FROM ticket WHERE seat_id IS NOT NULL) "
            "LIMIT %s",
            (ticket_type_id, quantity))
        free_seats = result.fetchall()

        # Create one ticket for each purchased ticket.
        for n in range(quantity):
            if n < len(free_seats):
                seat_id = free_seats[n][0]
            else:
                seat_id = None  # standing ticket has no seat
            code = uuid.uuid4().hex  # unique random code for the QR code
            connection.execute(
                "INSERT INTO ticket (order_id, ticket_type_id, seat_id, code, status) "
                "VALUES (%s, %s, %s, %s, %s)",
                (order_id, ticket_type_id, seat_id, code, "confirmed"))

        # Update the counter of sold tickets of this ticket type.
        connection.execute(
            "UPDATE ticket_type SET sold = sold + %s WHERE ticket_type_id = %s",
            (quantity, ticket_type_id))

    connection.commit()
    
# Users first, because events and orders refer to them.
seed_users(connection_fi)
wait_for_users(connection_se, len(users))
wait_for_users(connection_no, len(users))

# Organizers: Matti (2) in FI, Anna (3) in SE and Ola (4) in NO.
seed_events(connection_fi, 2, "FI", fi_events)
seed_events(connection_se, 3, "SE", se_events)
seed_events(connection_no, 4, "NO", no_events)

seed_orders(connection_fi, 10)
seed_orders(connection_se, 10)
seed_orders(connection_no, 10)

connection_fi.close()
connection_se.close()
connection_no.close()
