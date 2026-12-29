# Flow and integration design

## Agent flow
```mermaid
flowchart LR
  S([Start]) --> C[Calling agent]
  C -->|1 or 3| D[Detail agent]
  C -->|2, no answer, wrong key| X[Decision agent]
  D <--> R[(FAQ RAG)]
  D --> X
  X -->|urgent or unclear| H[Human handoff]
  X -->|clear| E([End])
  H --> E
  E -.after all calls.-> W[Fill waiting list]
```

## Integration with a booking platform (design only)
```mermaid
flowchart LR
  B[Booking platform] -->|webhook: booking.created / changed| API[Agent API]
  API --> Q[Job queue] --> G[LangGraph worker]
  G <--> T[Telephony: Twilio / Exotel]
  T -->|webhook: call status, keypress, recording| API
  G --> PG[(PostgreSQL)]
  G --> M[(MongoDB)]
  G -->|PATCH visit| B
  G --> Ops[Operator queue]
```

**APIs (ours):** `POST /webhooks/booking`, `POST /webhooks/telephony`, `GET /schedule?date=`, `GET /handoffs`, `POST /handoffs/{id}/resolve`.
**APIs (platform):** `GET /visits?date=`, `PATCH /visits/{id}`, `GET /waiting-list`.
**Tables:** customers, visits, technicians, waiting_list, call_responses, schedule (see `schema.sql`). Production adds `outbox` and `webhook_events`.

| Failure | Handling |
|---|---|
| Duplicate webhook | Unique event ID in `webhook_events`; repeats ignored |
| Telephony down or call drops | Retry with backoff, then operator queue |
| LLM timeout or bad output | 2 retries, then handoff; slot stays held. Safety and opt-out keywords still apply |
| Two workers book one slot | Unique constraint; loser tries the next technician |
| Platform API down | Write to `outbox`, retry until acknowledged |
| MongoDB down | Booking still commits; buffer logs and replay |
| Opted-out customer | `do_not_call` checked before every dial |
