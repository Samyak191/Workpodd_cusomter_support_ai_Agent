# AI Refund Agent

A tool-calling AI agent that handles e-commerce refund requests end-to-end — built with **LangGraph**, **Groq (Llama 3.3)**, **FastAPI**, and **React**. The agent looks up orders, checks policy eligibility, and approves, denies, or escalates refund requests, with every reasoning step visible in a live admin dashboard. Includes an optional voice interface (speech-to-text + text-to-speech via Groq Whisper and Orpheus).

## Architecture

This is **not** a RAG system. The refund policy (`data/refund_policy.txt`) is the human-readable specification, but eligibility decisions are enforced by deterministic Python rules in `src/agent/tools.py` — not by the LLM interpreting policy text at runtime. This keeps decisions consistent and auditable: the same order and reason will always produce the same outcome.

The LLM's job is **orchestration**, not policy judgment. It follows a ReAct-style loop (reason → call a tool → observe the result → reason again) implemented as a LangGraph state graph:

```
User message
     │
     ▼
┌─────────────┐      tool calls       ┌──────────────┐
│ Agent node  │ ───────────────────▶  │  Tool node   │
│ (Groq LLM)  │ ◀───────────────────  │ (DB + policy)│
└─────────────┘     tool results      └──────────────┘
     │
     ▼ (no more tool calls)
Final response to user
```

**Tools available to the agent:**
| Tool | Purpose |
|---|---|
| `get_customer_by_order` | Looks up customer + order details from the CRM database |
| `check_existing_refund` | Prevents duplicate refund processing for the same order |
| `check_refund_eligibility` | Deterministic policy engine — returns `approved`, `denied`, `escalate`, or `needs_info` with a reason |
| `process_refund` | Persists the final decision to the database |

**Reasoning logs**: every agent thought, tool call, tool result, and error is captured and streamed to the admin dashboard, so reviewers can see exactly why a decision was made — not just the final answer.

## Features

- **Mock CRM**: 15 customer/order profiles seeded into SQLite (`data/refund_agent.db`), covering standard cases and policy edge cases (expired windows, VIP escalation, sale-item exclusions, in-transit cancellations).
- **Policy engine**: encodes the rules in `data/refund_policy.txt`, including:
  - 30-day general refund window
  - Category-specific rules (electronics, clothing, furniture, books/media, grocery)
  - Delivery damage (refundable within 48 hours) vs. customer-caused damage (not refundable)
  - Sale items with >20% discount (non-refundable)
  - VIP customers with high-value orders (escalated to a human agent)
  - Refund frequency abuse (>3 requests in 6 months → flagged for manual review)
- **Error handling & retries**: database errors are caught and surfaced gracefully instead of crashing; LLM calls retry with backoff on transient failures; duplicate refund submissions are blocked.
- **Customer chat UI**: clean conversational interface, supports both typed and spoken input.
- **Admin dashboard**: live refund request table, customer/order table, and a real-time reasoning trace viewer for testing and demoing the agent's decision process.
- **Voice pipeline (bonus)**: record a spoken refund request, transcribed via Groq Whisper, processed by the same agent, and spoken back via Groq Orpheus TTS.

## Tech Stack

- **Agent orchestration**: LangGraph, LangChain
- **LLM**: Groq (`llama-3.3-70b-versatile`)
- **Voice**: Groq Whisper (speech-to-text), Groq Orpheus (text-to-speech)
- **Backend**: FastAPI, SQLite
- **Frontend**: React + Vite
- **Logging**: Loguru

## Project Structure

```
ai_refund_agent/
├── data/
│   ├── refund_agent.db          # SQLite DB (auto-created on first run)
│   └── refund_policy.txt        # Human-readable policy spec
├── frontend/                    # React + Vite app
│   └── src/
│       ├── components/
│       │   ├── ChatView.jsx     # Customer chat UI (+ voice mic)
│       │   └── AdminView.jsx    # Admin dashboard + live trace
│       └── hooks/
│           └── useVoiceChat.js  # Mic recording + playback
├── src/
│   ├── agent/
│   │   ├── agent.py             # LangGraph state graph, system prompt, retries
│   │   ├── tools.py             # CRM lookups + policy engine
│   │   └── voice.py             # Groq Whisper / Orpheus integration
│   ├── api/
│   │   └── app.py               # FastAPI routes
│   └── database/
│       └── models.py            # Schema + mock data seeding
└── main.py                      # Entry point (uvicorn)
```

## Setup

### Prerequisites
- Python 3.10+
- Node.js 18+
- A free [Groq API key](https://console.groq.com)

### Backend

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Mac/Linux
source venv/bin/activate

pip install fastapi uvicorn langgraph langchain-groq langchain-core python-dotenv loguru groq python-multipart
```

Create a `.env` file in the project root:
```
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=llama-3.3-70b-versatile
```

Run the backend:
```bash
python main.py
```
Backend runs at `http://localhost:8000`. Interactive API docs at `http://localhost:8000/docs`.

### Frontend

```bash
cd frontend
npm install
npm run dev
```
Frontend runs at `http://localhost:5173` and proxies API requests to the backend automatically.

## Usage

1. Open `http://localhost:5173`.
2. **Customer Chat** tab: type a message (e.g. *"I want a refund for ORD002, the shoes don't fit"*) or use the 🎙 mic button to speak instead.
3. **Admin Dashboard** tab: view all refund requests and customer records, or use the **Live Reasoning Trace** panel to send a test message and watch the agent's tool calls and decisions render in real time.

### Sample test cases (using seeded mock data)

| Order | Scenario | Expected outcome |
|---|---|---|
| `ORD002` | Standard refund, within policy | Approved |
| `ORD004` | Electronics, 36 days old | Denied — outside 30-day window |
| `ORD007` | Clothing, 25% discount | Denied — sale item, non-refundable |
| `ORD010` | VIP customer, ₹150,000 order | Escalated to human agent |
| `ORD001` | "Arrived damaged in the box" | Denied if reported >48 hours after delivery; the agent distinguishes delivery damage from customer-caused damage |

## Known Simplifications

- "Unworn with tags intact" (clothing) and "unopened in original packaging" (electronics) are confirmed via conversation rather than a database field, since the mock data doesn't track item condition independently of the order record.
- "Damage reported within 48 hours of delivery" is approximated using days since purchase, since the mock data does not track a separate delivery timestamp.
- Voice responses are synthesized per-session on demand rather than streamed in real time (no WebSocket/Realtime API), which keeps the implementation simple while still satisfying the bonus voice requirement.

## License

Built as a take-home technical assessment.
