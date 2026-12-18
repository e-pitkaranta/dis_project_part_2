# NordTix prototype

NordTix is a prototype of an event ticketing service for Finland, Sweden and Norway.
Each country has its own PostgreSQL database, and the service lets users browse events across countries and buy tickets.

## Requirements

- Linux, macOS or Windows with WSL2 (tested on Ubuntu in WSL2)
- Docker with Docker Compose
- Python 3.12 (with `pip`)

## Libraries

- [PostgreSQL 18](https://www.postgresql.org/) (official Docker image `postgres:18`)
- [psycopg 3](https://www.psycopg.org/): PostgreSQL driver for Python
- [bcrypt](https://pypi.org/project/bcrypt/): password hashing
- [Streamlit](https://streamlit.io/): user interface

## Installation

```bash
cp .env.example .env            # then set POSTGRES_PASSWORD and REPLICATOR_PASSWORD
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
bash scripts/setup.sh
```

The `.env` file holds the database passwords. It is not in the repository, so create it from `.env.example` and choose any passwords.

`scripts/setup.sh` builds the whole system from an empty state.
It starts the containers, creates the tables, sets up replication and adds the mock data.
To start again from scratch, run `docker compose down -v` first.

## Running

The Python code reads the database password from the environment, so load `.env` first:

```bash
source .venv/bin/activate
set -a; source .env; set +a
streamlit run app.py
```

## Databases

Six PostgreSQL 18 containers (`docker-compose.yml`), one leader and one follower per country:

| Country | Leader | Follower |
|---|---|---|
| FI | `fi-leader` (port 5433) | `fi-follower` (port 5434) |
| SE | `se-leader` (port 5435) | `se-follower` (port 5436) |
| NO | `no-leader` (port 5437) | `no-follower` (port 5438) |

Every leader has the same six tables (`sql/schema.sql`): `users`, `event`, `ticket_type`, `seat`, `orders` and `ticket`.

Mock data (`scripts/seed.py`):
- 28 users
- 15 events (5 per country), each with two ticket types: one standing and one seated, or two seated
- About 2,200 seats
- 30 confirmed orders (10 per country) with their tickets

## Partitioning

The data is partitioned by the event's country.
An event, its ticket types, seats, orders and tickets are stored only in the database of that country.
A purchase therefore touches only one database, so no distributed transaction is needed.

Event and ticket type ids are kept unique across the countries with id ranges:
- FI starts from 1
- SE starts from 1,000,000 (`sql/id_ranges_se.sql`)
- NO starts from 2,000,000 (`sql/id_ranges_no.sql`)

## Replication

- **Followers:** each leader streams its WAL to its follower with synchronous replication (`sql/sync_replication.sql`).
  A commit is confirmed only after the follower has received it, so a confirmed purchase is not lost if the leader fails.
  The followers are read-only copies created with `pg_basebackup` (`scripts/follower-start.sh`).
  If the leader does not answer, read-only queries (browsing, login) use the follower instead.
  A follower can also be promoted to a new leader if its leader fails (not automated in the prototype).
- **Users:** the `users` table is created only in the FI leader and copied to the SE and NO leaders with logical replication.
  FI has the publication `users_publication` and SE/NO have the subscriptions.
  A user can therefore log in against any country's database.
  In the user interface, "Your location" chooses which country's database is used for the login.

## Implemented scenarios

1. **Browsing events from several countries** (`backend/events.py`).
   The search is sent to the selected countries' databases in parallel (`ThreadPoolExecutor`).
   The results are combined into one list sorted by start time.
   The total time is that of the slowest database, not the sum.
2. **Buying a ticket** (`backend/orders.py`).
   - The seats (or, for standing tickets, the ticket type row) are locked with `SELECT ... FOR UPDATE`, so two customers cannot buy the same seat or the last tickets at the same time.
   - The purchase is first a reservation: a `pending` order with `reserved` tickets.
   - Paying confirms the order and its tickets.
   - A reservation not paid within 10 minutes expires. The order is cancelled and its seats and tickets go back on sale.

## Test users

All test users have the password `salasana123`. Only customers can buy tickets.

| Email | Role | Country |
|---|---|---|
| `laura.nieminen@example.com` | customer | FI |
| `erik.johansson@example.com` | customer | SE |
| `ingrid.solberg@example.com` | customer | NO |
| `matti.virtanen@example.com` | organizer | FI |
| `sara.korhonen@example.com` | ticket_checker | FI |
| `admin@nordtix.example` | administrator | FI |

The full list is in `scripts/seed.py`.

## Tests

Each backend module has tests that run when the module is started directly.
Run them from the project root with `.env` loaded:

```bash
python -m backend.events   # browsing, search, filters, ticket types and seats
python -m backend.orders   # reservation, confirmation, expiry and two buyers competing for one seat
python -m backend.auth     # login, also against the NO database
```

To check replication on the FI leader:

```bash
docker compose exec fi-leader psql -U nordtix -d nordtix -c "SELECT application_name, state, sync_state FROM pg_stat_replication"
```

`walreceiver` is the follower (`sync`).
`users_subscription_se` and `users_subscription_no` are the logical subscriptions (`async`).
Replace `fi-leader` with `se-leader` or `no-leader` to check the other countries. They show only their own follower, because the users table is published only from Finland.

To test the failover, stop a leader with `docker compose stop fi-leader`.
Finnish events can still be browsed, but buying tickets to them shows a message.
Start it again with `docker compose start fi-leader`.

## Differences from the Part 1 design

- **Failover:** if a leader is down, browsing and login read from the country's follower. Ticket sales in that country stop until the leader is back, because the follower is read-only. Promoting the follower to a new leader is not automated.
- **Payment:** the external payment service is simulated with a "Pay" button.
- **Access control:** roles are checked in the application (only customers can buy). The database views from Part 1 are not implemented.
- **Scenarios:** browsing and buying are implemented. Registration, event creation and ticket checking are not.
- **Orders:** one order contains one ticket type. The data model supports several.
- **Expiry:** expired reservations are cleaned up when a reservation is made or the tickets of an event are viewed, not by a background job.

## Video

[NordTix prototype demo (YouTube)](https://youtu.be/LISÄÄ_LINKKI)

## Use of AI

Claude (Anthropic) was used as a programming tutor: to explain concepts, give hints and code skeletons, and write docstrings and tests.
With this help I built the database setup (Docker, schema, partitioning, replication) and the core of the backend (`events.py`, `orders.py`) step by step.
The design and the decisions on what to build are my own. The code of some parts was written mostly by Claude: `auth.py`, the ticket type and seat queries, the Streamlit user interface, the follower fallback, `scripts/setup.sh` and this README.
I reviewed and tested all of the code, and I can explain how each part works.