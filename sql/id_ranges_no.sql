-- Norwegian ids start from 2 000 000, so they never overlap with FI or SE ids.
ALTER TABLE event ALTER COLUMN event_id RESTART WITH 2000000;
ALTER TABLE ticket_type ALTER COLUMN ticket_type_id RESTART WITH 2000000;