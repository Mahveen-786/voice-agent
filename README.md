# Voice AI agent for repair-visit confirmation (text simulation)

# Voice AI agent for repair-visit confirmation (text simulation)

Calls customers to confirm tomorrow's repair visits, collects details in Hindi or English,
builds the technician schedule and passes unclear or urgent cases to a human.
Built with LangGraph, LangChain, Gemini, RAG, PostgreSQL, MongoDB and LangSmith.

## Links
- LangSmith successful trace: https://aws.smith.langchain.com/public/2dccce1e-70c9-4f8d-8e4e-82658c453828/t
- LangSmith failed trace: https://aws.smith.langchain.com/public/152f78c6-c002-4ecd-81e8-ab424b309a63/t
- [Test case results](RESULTS.md)
- [Flow diagram and integration design](DESIGN.md)
- [JSONL training samples](data/finetune.jsonl)

## Setup
Needs Python 3.10+ and Docker Desktop. Commands are for Windows.

1. `python -m venv .venv`
2. `.venv\Scripts\activate`
3. `pip install -r requirements.txt`
4. `copy .env.example .env`, then add your Gemini and LangSmith keys
5. `docker compose up -d`

For a LangSmith account outside the default region, also set `LANGSMITH_ENDPOINT` in `.env`.

## Run
- `python main.py` : all 10 calls, waiting list, schedule, writes `RESULTS.md`
- `python main.py --live C01` : type the keypress and replies yourself (an audio file path also works as a reply)
- `python main.py --fail` : deliberate model error, for the failed trace

Each run resets the mock data.

## Files
- `graph.py` : agents and routing
- `llm.py` : Gemini prompts, structured output and RAG
- `db.py`, `schema.sql` : storage and booking
- `data/` : mock data, FAQ and JSONL samples

## Why two databases
- **PostgreSQL:** customers, visits, technicians, waiting list, call responses and schedule are related records that need transactions and constraints. `UNIQUE (visit_date, slot, technician_id)` prevents double booking.
- **MongoDB:** transcripts, extracted JSON and decision logs vary in shape, are append-only and are read as whole documents.

## Queries
The schedule-by-technician SQL is `SQL` in `main.py`. Cases sent to a human:
`db.decisions.find({sent_to_human: true})`

## Rules and assumptions
- 3 technicians with four two-hour slots each. Reschedule means another slot tomorrow.
- Keypresses and booking are rules. Safety and opt-out use both the model and keyword checks.
- No answer: 2 attempts, slot held. Wrong key: 3 attempts.
- A failed model call goes to a human and the slot is held.
- Waiting-list bookings are `offered` until someone calls the customer.

## Limitations
- Calls are simulated.
- A pending human handoff is kept in memory and does not survive a restart.
- A customer cannot choose another slot during the call if theirs is full.