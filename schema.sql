DROP TABLE IF EXISTS schedule, call_responses, waiting_list, visits, technicians, customers;
CREATE TABLE customers (id TEXT PRIMARY KEY, name TEXT NOT NULL, phone TEXT, do_not_call BOOLEAN DEFAULT FALSE);
CREATE TABLE technicians (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE visits (id SERIAL PRIMARY KEY, customer_id TEXT REFERENCES customers, visit_date DATE, appliance TEXT, status TEXT DEFAULT 'booked');
CREATE TABLE waiting_list (position INT PRIMARY KEY, customer_id TEXT REFERENCES customers, preferred_slot TEXT, appliance TEXT);
CREATE TABLE call_responses (id SERIAL PRIMARY KEY, customer_id TEXT REFERENCES customers, attempt INT, key_pressed TEXT, outcome TEXT, at TIMESTAMPTZ DEFAULT now());
CREATE TABLE schedule (id SERIAL PRIMARY KEY, visit_date DATE NOT NULL, slot TEXT NOT NULL,
  technician_id TEXT NOT NULL REFERENCES technicians, customer_id TEXT NOT NULL REFERENCES customers,
  status TEXT NOT NULL, reason TEXT NOT NULL,
  UNIQUE (visit_date, slot, technician_id),   -- no double booking
  UNIQUE (visit_date, customer_id));
