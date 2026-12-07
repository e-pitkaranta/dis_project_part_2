import os
import psycopg
import bcrypt

# Opens connection to FI-leader
connection = psycopg.connect(host="localhost", port=5433, dbname="nordtix", user="nordtix", password=os.environ["POSTGRES_PASSWORD"])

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

for name, email, country, role in users:
    connection.execute(
        "INSERT INTO users (name, email, password_hash, country, role) VALUES (%s, %s, %s, %s, %s)",
        (name, email, password_hash, country, role))

connection.commit()

connection.close()
