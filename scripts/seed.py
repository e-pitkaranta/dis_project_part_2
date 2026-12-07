import os
import psycopg
import bcrypt
from psycopg.types.json import Jsonb

# Opens connection to FI-leader
connection = psycopg.connect(host="localhost", port=5433, dbname="nordtix", user="nordtix", password=os.environ["POSTGRES_PASSWORD"])

# Remove old event data so that the script can be run again safely.
connection.execute("TRUNCATE ticket_type, event RESTART IDENTITY CASCADE")

# Makes hash password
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

# Add information to users table
# for name, email, country, role in users:
#     connection.execute(
#         "INSERT INTO users (name, email, password_hash, country, role) VALUES (%s, %s, %s, %s, %s)",
#         (name, email, password_hash, country, role))


# Insert every Finnish event and then its ticket types.
for name, event_type, venue, starts_at, duration_min, age_limit, extra_info, ticket_types in fi_events:
    # Organizer 4 (Matti) and country FI are the same for all Finnish events.
    # RETURNING event_id gives back the id that the database just created.
    result = connection.execute(
        "INSERT INTO event (organizer_id, name, type, country, venue, starts_at, duration_min, age_limit, extra_info) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING event_id",
        (4, name, event_type, "FI", venue, starts_at, duration_min, age_limit, Jsonb(extra_info)))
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

connection.close()
