import os
from datetime import date, datetime, timedelta, timezone
import psycopg
from pymongo import MongoClient
from data.mock import TECHS, VISITS, WAITLIST

TOMORROW = date.today() + timedelta(days=1)
pg = psycopg.connect(os.environ["POSTGRES_URL"], autocommit=True)
mongo = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=5000).voice_agent

def q(sql, *args):
    cur = pg.execute(sql, args)
    return cur.fetchall() if cur.description else []

def log(collection, **doc):
    mongo[collection].insert_one({**doc, "at": datetime.now(timezone.utc)})

def reset():
    """Fresh schema and mock data so every demo run starts the same way."""
    pg.execute(open("schema.sql").read())
    for c in ("transcripts", "extractions", "decisions"):
        mongo[c].delete_many({})
    for t in TECHS:
        q("INSERT INTO technicians VALUES (%s,%s)", *t)
    for i, (cid, name, slot, tech, appliance, _, _) in enumerate(VISITS):
        q("INSERT INTO customers (id,name,phone) VALUES (%s,%s,%s)", cid, name, f"+91-00000000{i:02}")
        q("INSERT INTO visits (customer_id,visit_date,appliance) VALUES (%s,%s,%s)", cid, TOMORROW, appliance)
        q("INSERT INTO schedule (visit_date,slot,technician_id,customer_id,status,reason) VALUES (%s,%s,%s,%s,'booked','Original booking')",
          TOMORROW, slot, tech, cid)
    for i, (cid, name, slot, appliance) in enumerate(WAITLIST):
        q("INSERT INTO customers (id,name) VALUES (%s,%s)", cid, name)
        q("INSERT INTO waiting_list VALUES (%s,%s,%s,%s)", i + 1, cid, slot, appliance)

def book(cid, slot, status, reason):
    """Put a customer in a slot. Returns the technician id, or None if the slot is full.
    The UNIQUE constraint decides, so two concurrent runs cannot take the same technician slot."""
    with pg.transaction():
        for (tech,) in q("SELECT id FROM technicians ORDER BY id"):
            taken = q("SELECT 1 FROM schedule WHERE visit_date=%s AND slot=%s AND technician_id=%s AND customer_id<>%s",
                      TOMORROW, slot, tech, cid)
            if taken:
                continue
            try:
                with pg.transaction():  # savepoint: on conflict the old booking survives
                    q("DELETE FROM schedule WHERE visit_date=%s AND customer_id=%s", TOMORROW, cid)
                    q("INSERT INTO schedule (visit_date,slot,technician_id,customer_id,status,reason) VALUES (%s,%s,%s,%s,%s,%s)",
                      TOMORROW, slot, tech, cid, status, reason)
                return tech
            except psycopg.errors.UniqueViolation:
                continue
    return None
