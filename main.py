import argparse, os, uuid
from dotenv import load_dotenv
load_dotenv()
p = argparse.ArgumentParser()
p.add_argument("--live", metavar="CID", help="type one customer's replies yourself, e.g. C01")
p.add_argument("--fail", action="store_true", help="use a bad model name to record a failed trace")
args = p.parse_args()
if args.fail:
    os.environ["GEMINI_MODEL"] = "gemini-does-not-exist"

from langgraph.types import Command
import db
from data.mock import VISITS
from graph import app, fill_waiting_list

SQL = """SELECT t.name, s.slot, c.name, s.status, s.reason FROM schedule s
JOIN technicians t ON t.id=s.technician_id JOIN customers c ON c.id=s.customer_id
WHERE s.visit_date = %s ORDER BY t.name, s.slot"""
CASES = {"C03": 1, "C04": 2, "C05": 3, "C06": 4, "C07": 5, "C08": 6, "C09": 7, "C10": 8}

db.reset()
results = []
for cid, name, *_, keys, replies in VISITS:
    if args.live and cid != args.live or args.fail and cid != "C01":
        continue
    print(f"\n=== {cid} {name} ===")
    config = {"configurable": {"thread_id": str(uuid.uuid4())}, "run_name": f"visit-{cid}"}
    out = app.invoke({"cid": cid, "keys": keys, "replies": replies, "live": bool(args.live)}, config)
    if "__interrupt__" in out:
        print(f"  >> HUMAN HANDOFF: {out['human']}")
        note = input("  Operator note: ") if args.live else "queued for operator"
        app.invoke(Command(resume=note), config)
    print(f"  DECISION: {out['outcome']}")
    if cid in CASES:
        results.append(f"| {CASES[cid]} | {cid} | {out['outcome']} | {'yes' if out.get('human') else 'no'} |")

if not args.live:
    fill_waiting_list()
print("\n=== Tomorrow's schedule (SQL) ===")
for row in db.q(SQL, db.TOMORROW):
    print(" | ".join(row))
print("\n=== Sent to a human (MongoDB) ===")
for d in db.mongo.decisions.find({"sent_to_human": True, "reason": {"$exists": True}}, {"_id": 0, "customer_id": 1, "reason": 1}):
    print(d)
print("\nSample saved document:", db.mongo.extractions.find_one({}, {"_id": 0}))
if not args.live and not args.fail:
    open("RESULTS.md", "w", encoding="utf-8").write("# Test case results\n\n| Case | Customer | What the system did | Human |\n|---|---|---|---|\n" + "\n".join(sorted(results)) + "\n")
