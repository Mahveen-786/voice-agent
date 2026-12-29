"""call -> detail -> decision -> (human). One graph run per customer."""
import re
from typing import Optional, TypedDict
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from langsmith import traceable
import db, llm
from data.mock import SLOTS

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
# Keyword backstops: safety and opt-out must not depend on the model alone.
URGENT = re.compile(r"burning|smoke|spark|electric shock|gas leak|jalne|dhua", re.I)
OPT_OUT = re.compile(r"do not call|don't call|stop calling|call mat", re.I)

URGENT_REPLY = "Please switch the appliance off at the mains and do not use it. A person will call you right away."
URGENT_REASON = "URGENT: possible fire or electrical hazard"

class State(TypedDict, total=False):
    cid: str
    keys: list
    replies: list
    live: bool
    choice: str      # confirm | cancel | reschedule | none
    details: dict
    action: str      # keep | move | release
    human: Optional[str]
    urgent: bool
    outcome: str

def say(s, text):
    print(f"  AGENT: {text}")
    db.log("transcripts", customer_id=s["cid"], speaker="agent", text=text)

def hear(s, queue, prompt="  CUSTOMER: "):
    if s.get("live"):
        return input(prompt).strip() or None
    value = queue.pop(0) if queue else None
    print(f"{prompt}{value if value is not None else '(no response)'}")
    return value

def call_agent(s: State):
    if db.q("SELECT do_not_call FROM customers WHERE id=%s", s["cid"])[0][0]:
        return {"choice": "none", "action": "keep", "human": "Customer is on the do-not-call list"}
    keys, silent, wrong = list(s["keys"]), 0, 0
    for attempt in range(1, 6):
        say(s, MENU)
        key = hear(s, keys, "  KEY: ")
        choice = {"1": "confirm", "2": "cancel", "3": "reschedule"}.get(key)
        outcome = choice or ("no_answer" if key is None else "wrong_key")
        db.q("INSERT INTO call_responses (customer_id,attempt,key_pressed,outcome) VALUES (%s,%s,%s,%s)", s["cid"], attempt, key, outcome)
        if choice:
            say(s, {"confirm": "Thank you, noted. A few quick questions.",
                    "cancel": "Your visit is cancelled.",
                    "reschedule": "Sure, let us find another time."}[choice])
            return {"choice": choice, "action": "release" if choice == "cancel" else "keep"}
        silent, wrong = silent + (key is None), wrong + (key is not None)
        if silent == 2:
            return {"choice": "none", "action": "keep", "human": "No answer after 2 attempts; slot held"}
        if wrong == 3:
            break
        if key is not None:
            say(s, "Sorry, that is not a valid option.")
    say(s, "Our team will call you.")
    return {"choice": "none", "action": "keep", "human": "3 wrong keys; needs a person"}

def detail_agent(s: State):
    cid, replies, d = s["cid"], list(s["replies"]), {}
    current = db.q("SELECT slot FROM schedule WHERE customer_id=%s", cid)[0][0]
    notes = []          # reasons for a human; they add up and never overwrite each other
    away, asked_slot = False, False

    def done(action="keep", urgent=False, reason=None):
        reasons = notes + ([reason] if reason else [])
        return {"details": d, "action": action, "urgent": urgent, "human": "; ".join(reasons) or None}

    def safety(said):
        """Keyword checks that work even if the model call fails."""
        if URGENT.search(said):
            say(s, URGENT_REPLY)
            return done(urgent=True, reason=URGENT_REASON)
        if OPT_OUT.search(said):
            return opt_out()

    def opt_out():
        db.q("UPDATE customers SET do_not_call=TRUE WHERE id=%s", cid)
        say(s, "Understood. We will not call you again.")
        return done(reason="Opted out of calls; confirm visit status without an automated call")

    say(s, "Please tell me the appliance problem, a landmark and your preferred time slot.")
    for _ in range(6):
        text = hear(s, replies)
        if text is None:
            break
        try:
            r = llm.extract(text)
        except Exception as e:
            db.log("transcripts", customer_id=cid, speaker="customer", text=text)
            db.log("decisions", customer_id=cid, action="model_error", error=repr(e), sent_to_human=False)
            if stop := safety(text):
                return stop
            say(s, "Sorry, I could not process that. A person will call you.")
            return done(reason="Model error while reading the reply; slot held")
        db.log("extractions", customer_id=cid, input=text, data=r.model_dump())
        db.log("transcripts", customer_id=cid, speaker="customer", text=r.transcript)
        d.update({k: v for k, v in r.model_dump().items() if k in ("problem", "landmark", "slot") and v})

        if r.urgent:
            say(s, URGENT_REPLY)
            return done(urgent=True, reason=URGENT_REASON)
        if stop := safety(f"{text} {r.transcript}"):
            return stop
        if r.intent == "do_not_call":
            return opt_out()
        if r.intent == "cancel":
            say(s, "Your visit is cancelled.")
            return done("release", reason=None)
        if r.other_day:
            return done("release", reason="Wants a day other than tomorrow")
        if r.intent == "not_home":
            # a different time in the same reply is a move; otherwise ask for one
            away = not r.slot
            if away:
                d.pop("slot", None)
                say(s, "No problem. Which other time would suit you?")
                continue
        if r.intent == "question":
            try:
                a = llm.answer(r.transcript)
            except Exception as e:
                db.log("decisions", customer_id=cid, action="model_error", error=repr(e), sent_to_human=False)
                a = llm.Answer(found=False, answer="")
            say(s, a.answer if a.found else "I do not have that information. A person will get back to you.")
            if not a.found:
                notes.append(f"Unanswered question: {r.transcript}")
            continue
        if r.slot_vague and not r.slot:
            d.pop("slot", None)
            if asked_slot:
                break
            asked_slot = True
            say(s, f"Which exact slot: {', '.join(SLOTS)}?")
            continue
        if r.slot:
            away = False    # they gave a new time
        if all(k in d for k in ("problem", "landmark", "slot")):
            break
        missing = [k for k in ("problem", "landmark", "slot") if k not in d]
        say(s, f"Could you also tell me the {' and '.join(missing)}?")

    wanted = d.get("slot")
    if away:
        return done("release", reason="Said they will not be home after confirming; agree a new time")
    if wanted and wanted != current:
        return done("move")
    if not wanted and (asked_slot or s["choice"] == "reschedule"):
        return done(reason="Preferred time is unclear")
    if not d and not notes:
        return done(reason="No details received")
    return done()

def decision_agent(s: State):
    cid, action, human = s["cid"], s["action"], s.get("human")
    if action == "release":
        db.q("DELETE FROM schedule WHERE customer_id=%s", cid)
        outcome = human or "Cancelled by customer; slot freed"
    elif action == "move":
        slot = s["details"]["slot"]
        if db.book(cid, slot, "confirmed", f"Moved to {slot} at customer's request"):
            moved = f"Moved to {slot}: a technician was free"
            outcome = f"{human}; {moved}" if human else moved
        else:
            free = [x for x in SLOTS if db.q("SELECT count(*) FROM schedule WHERE slot=%s", x)[0][0] < 3]
            say(s, f"{slot} is full. Open slots are {', '.join(free) or 'none'}. A person will confirm with you.")
            full = f"Asked for full slot {slot}; old booking held"
            human = outcome = f"{human}; {full}" if human else full
    else:
        outcome = human or "Confirmed by customer"
    status = "needs_human" if human else "confirmed"
    db.q("UPDATE schedule SET status=%s, reason=%s WHERE customer_id=%s", status, outcome, cid)
    db.q("UPDATE visits SET status=%s WHERE customer_id=%s",
         "released" if action == "release" else status, cid)
    db.log("decisions", customer_id=cid, action=action, reason=outcome,
           sent_to_human=bool(human), urgent=s.get("urgent", False))
    return {"human": human, "outcome": outcome}

def human_handoff(s: State):
    # Pauses the graph until an operator resumes it. Nothing before this line has side effects.
    note = interrupt({"customer": s["cid"], "reason": s["human"], "urgent": s.get("urgent", False)})
    db.log("decisions", customer_id=s["cid"], operator_note=note, sent_to_human=True)
    return {}

g = StateGraph(State)
for name, fn in [("call", call_agent), ("detail", detail_agent), ("decide", decision_agent), ("human", human_handoff)]:
    g.add_node(name, fn)
g.add_edge(START, "call")
g.add_conditional_edges("call", lambda s: "detail" if s["choice"] in ("confirm", "reschedule") else "decide", ["detail", "decide"])
g.add_edge("detail", "decide")
g.add_conditional_edges("decide", lambda s: "human" if s.get("human") else END, ["human", END])
g.add_edge("human", END)
app = g.compile(checkpointer=MemorySaver())

@traceable(name="fill_waiting_list")
def fill_waiting_list():
    for _, cid, preferred, appliance in db.q("SELECT w.* FROM waiting_list w JOIN customers c ON c.id=w.customer_id "
                                              "WHERE NOT c.do_not_call ORDER BY w.position"):
        for slot in [preferred] + [x for x in SLOTS if x != preferred]:
            reason = f"Waiting list: {'preferred' if slot == preferred else 'alternative'} slot free; call to confirm"
            if db.book(cid, slot, "offered", reason):
                db.log("decisions", customer_id=cid, action="offer", slot=slot, reason=reason, sent_to_human=False)
                break
        else:
            db.log("decisions", customer_id=cid, action="wait", reason="No free slot tomorrow", sent_to_human=False)
