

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
