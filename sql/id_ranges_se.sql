-- Swedish ids start from 1 000 000, so they never overlap with FI or NO ids.
ALTER TABLE event ALTER COLUMN event_id RESTART WITH 1000000;
ALTER TABLE ticket_type ALTER COLUMN ticket_type_id RESTART WITH 1000000;