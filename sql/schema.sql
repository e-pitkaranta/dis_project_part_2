-- The same six tables are created on every leader (FI, SE and NO).
-- users is created in FI and copied to SE and NO with logical replication.
-- The other tables hold only the events of the database's own country.

CREATE TABLE users (
    user_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL, 
    country TEXT NOT NULL CHECK (country IN ('FI', 'SE', 'NO')), 
    role TEXT NOT NULL CHECK (role IN ('customer', 'organizer', 'ticket_checker', 'administrator'))
);

CREATE TABLE event (
    event_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    organizer_id INT NOT NULL REFERENCES users(user_id),
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    country TEXT NOT NULL CHECK (country IN ('FI', 'SE', 'NO')),
    venue TEXT NOT NULL,
    starts_at TIMESTAMP NOT NULL,
    duration_min INT,
    age_limit INT,
    extra_info JSONB
);

CREATE TABLE ticket_type (
    ticket_type_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id INT NOT NULL REFERENCES event(event_id),
    name TEXT NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    quantity INT NOT NULL,
    sold INT NOT NULL DEFAULT 0,
    CHECK (sold <= quantity)
);

CREATE TABLE seat (
    seat_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_type_id INT NOT NULL REFERENCES ticket_type(ticket_type_id),
    label TEXT NOT NULL,
    UNIQUE (ticket_type_id, label)
);

CREATE TABLE orders (
    order_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(user_id),
    event_id INT NOT NULL REFERENCES event(event_id),
    ordered_at TIMESTAMP NOT NULL DEFAULT now(),
    status TEXT NOT NULL CHECK (status IN ('pending', 'confirmed', 'cancelled')),
    total_price NUMERIC(10, 2) NOT NULL
);

CREATE TABLE ticket (
    ticket_id INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id INT NOT NULL REFERENCES orders(order_id),
    ticket_type_id INT NOT NULL REFERENCES ticket_type(ticket_type_id),
    seat_id INT UNIQUE REFERENCES seat(seat_id),
    code TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('reserved', 'confirmed', 'used'))
);