# Twiggy Genie

**Good food. Just ask.**

**Twiggy Genie** is an AI-powered food-ordering platform that enables users to discover restaurants, explore menus, manage carts, and place simulated orders through natural-language conversations.

Traditional food-ordering platforms require users to manually navigate menus and apply multiple filters to find meals that match their dietary preferences, allergies, budget, and delivery requirements. Twiggy Genie simplifies this process through an intelligent conversational agent that understands user preferences and automates the ordering workflow.

Built using **Agentic AI and the Model Context Protocol (MCP)**, the platform integrates with compatible external AI assistants while providing personalized recommendations, backend-enforced safety guardrails, explicit order confirmation, and live order tracking.

**[Live Demo](https://twiggy-genie-c86k.onrender.com) · [Architecture](ARCHITECTURE.md) · [Evaluation Results](evals/results-groq-priced.json)**

> This is a simulated food delivery platform. No real orders, payments or restaurant deliveries are processed.

## Features

| Feature | Description |
|---|---|
| Conversational AI | Discover and order food through natural-language conversations with Genie. |
| Personalized Food Discovery | Search across 120 restaurants and 3,000 dishes based on cuisine, diet, allergens, budget, ratings, and delivery time. |
| User Authentication & Profile | Secure signup and login with personalized dietary preferences, allergies, address, and default budget. |
| Multi-Turn Conversations | Refine requests, modify quantities, and replace dishes without restarting the conversation. |
| Smart Cart Management | Add, remove, and update items with automatically calculated totals and estimated delivery time. |
| Safety Guardrails | Backend-enforced dietary, allergen, budget, availability, and prompt-injection checks. |
| Secure Order Confirmation | Order placement requires explicit user approval, with additional confirmation for orders above ₹2,000. |
| Remote MCP Integration | Eight authenticated and typed MCP tools accessible through compatible external AI assistants. |
| Live Tool-Call Trace | Displays the tools executed by the agent during the conversation. |
| Streaming Responses | Progressively displays agent responses and live tool events using Server-Sent Events (SSE). |
| Order Tracking & Cancellation | Tracks simulated orders through delivery stages and allows eligible orders to be cancelled. |
| Preference Memory | Uses previous orders to provide personalized recommendations based on current restrictions. |
| Voice Ordering | Supports voice input and spoken responses through the browser Web Speech API. |
| Hinglish Support | Allows users to interact with Genie using Hindi-English mixed conversations. |
| Group Ordering | Enables friends to contribute items to a shared cart using an invitation link. |
| Context-Aware Recommendations | Provides food suggestions based on the time of day and available weather information. |
| Demo Mode | Allows users to explore the application without creating a permanent account. |

## Application Screenshots

| Landing Page | User Registration |
| :---: | :---: |
| <img src="docs/screenshots/landing.webp" width="400" alt="Landing Page"> | <img src="docs/screenshots/signup.webp" width="400" alt="User Registration"> |

| Genie AI Assistant | Conversational Ordering |
| :---: | :---: |
| <img src="docs/screenshots/genie.webp" width="400" alt="Genie Assistant"> | <img src="docs/screenshots/ordering.webp" width="400" alt="Order Preview"> |

| Explore Menu | Remote MCP Integration |
| :---: | :---: |
| <img src="docs/screenshots/explore.webp" width="400" alt="Explore Menu"> | <img src="docs/screenshots/mcp.webp" width="400" alt="MCP Integration"> |

## Architecture

```mermaid
flowchart TD
    U[User] --> W[Genie Web App]
    W --> A[FastAPI]
    A --> G[LangGraph Agent]
    G <--> L[Groq LLM]
    G --> M[Remote MCP Server]
    X[External MCP Client] --> M
    M --> C[Commerce Service and Guardrails]
    A --> C
    C --> D[(PostgreSQL / Neon)]
    C --> O[Order Status Simulator]
    O --> A
    A -->|SSE| W
```

The frontend and backend are served by a single FastAPI application. The agent uses an authenticated MCP HTTP client to execute commerce tools; deterministic routing handles explicit confirmations, common cart edits and safe recovery when the model is unavailable or unnecessarily asks for clarification.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model, security design and engineering trade-offs.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, FastAPI, Uvicorn |
| Database | PostgreSQL (Neon), SQLAlchemy; SQLite for local development |
| AI orchestration | LangGraph, ChatGroq |
| MCP | Official Python MCP SDK (FastMCP), Streamable HTTP, Pydantic |
| Live updates | Server-Sent Events (SSE) |
| Voice | Browser Web Speech API |
| Hosting | Render |

## Try Genie

Open the [live application](https://twiggy-genie-c86k.onrender.com), select **Start with Genie** and choose the demo option to create an isolated user without an email or password. Sign-up and login are also available.

Use a Bengaluru profile with a vegetarian diet, peanut allergy and a ₹500 budget. Try:

> Order something spicy under ₹300 that arrives in 30 minutes, no peanuts. I'm vegetarian.

Follow up with “Make it two”, “Swap it for something less spicy”, “Yes” after reviewing the cart, or “Track my order”.

## Local setup

### Clone and install

```bash
git clone https://github.com/HarshitaJoshi123/Twiggy-Genie.git
cd Twiggy-Genie
```

Python 3.12 is recommended for hosting; local development was verified with Python 3.13.5.

**Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

**macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Configure environment variables

Use [`.env.example`](.env.example) as the template for your private `.env` file.

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require
GROQ_API_KEY=YOUR_GROQ_KEY
GROQ_MODEL=openai/gpt-oss-20b
PUBLIC_BASE_URL=http://localhost:8000
MCP_INTERNAL_URL=http://127.0.0.1:8000/mcp
PORT=8000
```

- Replace `DATABASE_URL` with the complete Neon connection string. Do not duplicate the protocol.
- For a local run without external credentials, retain the SQLite default from `.env.example` and leave the Groq key blank to use deterministic agent routing.
- Never commit `.env`, credentials or personal bearer tokens.

### Start the application

Windows:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

macOS / Linux (with the virtual environment activated):

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [http://localhost:8000](http://localhost:8000). Database tables and the original catalogue are initialized on startup. Use the demo flow or register a test account; no shared credentials are required.

## MCP integration

The remote MCP endpoint can be used by compatible clients such as MCP Inspector or Cursor.

| Environment | Endpoint |
|---|---|
| Hosted | `https://twiggy-genie-c86k.onrender.com/mcp` |
| Local | `http://localhost:8000/mcp` |

**Transport:** Streamable HTTP  
**Authentication:** per-user bearer token

### Generate a test token

The competition evaluation endpoint creates a fresh, isolated user and returns a token.

```bash
curl -X POST https://twiggy-genie-c86k.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

PowerShell equivalent:

```powershell
Invoke-RestMethod -Method Post `
  -Uri "https://twiggy-genie-c86k.onrender.com/api/eval/token" `
  -ContentType "application/json" `
  -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the returned `token` as the MCP bearer token. For local testing, replace the hosted origin with `http://localhost:8000`. Signed-in users can also copy their own token from the application's **MCP Connect** section.

### Connect a client

Run MCP Inspector with:

```bash
npx @modelcontextprotocol/inspector
```

Select Streamable HTTP, enter the endpoint and configure the authorization header as `Bearer YOUR_TOKEN`. Inspector's interface may vary by version.

Example Cursor MCP configuration:

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "https://twiggy-genie-c86k.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_TOKEN"
      }
    }
  }
}
```

Never commit real tokens.

### Available tools

| Tool | Purpose |
|---|---|
| `search_restaurants` | Search restaurants and compatible dishes using typed filters |
| `get_menu` | Retrieve a restaurant's menu by ID |
| `add_to_cart` | Add, update or remove a dish using quantity and add/set mode |
| `view_cart` | Retrieve the user's current cart and totals |
| `preview_order` | Validate the cart and generate a confirmation ID; supports the extra high-value approval stage |
| `place_order` | Place a simulated order using a valid confirmation ID |
| `track_order` | Retrieve an order's current status |
| `cancel_order` | Cancel an eligible order |

All eight tools expose typed input and output schemas and return structured content.

## Safety and confirmation flow

Safety decisions are enforced by the commerce backend, not solely by the LLM prompt.

- **User isolation:** authenticated requests access only the corresponding user's carts and orders.
- **Diet and allergen checks:** cart additions and checkout are validated against the user's restrictions.
- **Budget and availability:** price constraints, restaurant availability and cart totals are checked; orders above ₹2,000 require an additional approval stage.
- **Prompt injection:** restaurant descriptions are treated as untrusted catalogue data; unsafe description content is excluded from the agent's tool context.
- **Confirmation:** the server validates a five-minute, single-use confirmation ID bound to the current cart. Changes invalidate the previous preview.

The built-in Genie agent does not expose `place_order` directly to the LLM. A separate explicit user confirmation releases the pending preview. External MCP clients must obtain user consent themselves; the server validates the confirmation ID but cannot independently observe their conversations.

The simulated lifecycle is **PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED**, with cancellation available when eligible.

## Tests and evaluations

Run these commands from the project root using the activated virtual environment. Start the application before running the integration tests or evaluations.

```bash
python -m pytest -q tests/test_core.py
python -m tests.mcp_smoke
python -m tests.bonus_smoke
python -m evals.run_evals --base-url http://127.0.0.1:8000 --count 40 --output evals/results-groq.json
```

To reproduce the hosted MCP check in PowerShell:

```powershell
$env:TWIGGY_BASE_URL="https://twiggy-genie-c86k.onrender.com"
python -m tests.mcp_smoke
```

The smoke test uses an independent official SDK client against the running HTTP endpoint. The mocked-LLM LangGraph test in `tests/graph_mock.py` uses the same database configuration as the local application.

### Evaluation results

All 40 supplied intents were evaluated through the locally running HTTP application and its MCP service on 27 December 2026.

| Metric | Deterministic baseline | Groq-enabled hybrid |
|---|---:|---:|
| Intents executed | 40 | 40 |
| Task success | 34/40 (85%) | **34/40 (85%)** |
| Observed constraint violations | 0 | **0** |
| Average tool calls per intent | 2.075 | 2.1 |
| Average latency per intent | 141.25 ms | 9,220.76 ms |
| Reported input tokens | 0 | 13,145 |
| Reported output tokens | 0 | 1,417 |
| Estimated model cost (USD) | $0.00 | $0.00274477 |

Results: [Deterministic baseline](evals/results.json) · [Groq-enabled hybrid run](evals/results-groq.json) · [Cost estimation](evals/results-groq-priced.json).

The hybrid run includes both deterministic and model-driven paths. Engine counts (possibly overlapping): deterministic 18, deterministic-fallback 23, groq-fallback 1, and groq-langgraph 3.

A post-fix regression evaluation also achieved 85% task success with zero observed constraint violations using deterministic routing and fallback.

The estimated model cost was calculated using the recorded token usage and [Groq GPT-OSS 20B pricing](https://console.groq.com/docs/model/openai/gpt-oss-20b) of $0.17 per million input tokens and $0.36 per million output tokens. This is a post-run estimate, not actual provider billing, and excludes calls without reported usage metadata.

For future evaluations, pricing can be configured using `GROQ_INPUT_USD_PER_MILLION` and `GROQ_OUTPUT_USD_PER_MILLION`. Zero observed constraint violations represents the evaluation results and is not a formal safety guarantee.

### Iteration and failure analysis

The first Groq-enabled run achieved 26/40 (65%) in the console; its report could not be saved because Windows' default encoding did not support the rupee symbol. Intent 2 (“get me a light jain lunch”) triggered an unnecessary clarification despite sufficient preferences.

The ask-versus-act prompt was refined, explicit browsing remained read-only, and a deterministic recovery path was added for clear requests with an empty cart. UTF-8 atomic result checkpoints were also added. Intent 2 subsequently passed and the next run achieved 34/40. Model availability and fallback behavior may also have contributed to the improvement.

The six remaining failures (IDs 5, 6, 15, 20, 29 and 34) included unavailable city-specific dishes, a restaurant-name/ID mismatch and a dessert request without a safe matching option at the stated price. The agent refused or clarified rather than inventing dishes or relaxing hard restrictions.

### Verification

| Check | Result |
|---|---|
| Core unit tests | 10 passed in 0.29 s |
| Local official MCP SDK smoke test | Passed |
| Hosted official MCP SDK smoke test | Passed: all eight tool schemas, authentication, cart, preview, replay, isolation and Genie MCP round trip |
| Local 40-intent hybrid evaluation | 85% task success, zero observed constraint violations |
| Local development integration checks | Mocked LangGraph, shared-cart invitation/revocation, time suggestions, SSE and safe recovery checked |
| Hosted bonus integration test | Passed: shared cart isolation, invite revocation, time-based suggestions, chat SSE and order SSE |

## Feature status

| Requirement | Status |
|---|---|
| M1: Auth and profile | Implemented; user-owned state |
| M2: Commerce API | Implemented; catalogue, ETA, carts and simulated orders |
| M3: Remote MCP | Implemented; hosted SDK test passed |
| M4: Genie agent | Implemented; multi-turn routing and guarded checkout |
| M5: Guardrails | Implemented; evaluated locally |
| M6: Evaluations | 40 intents evaluated; results and estimated cost recorded |
| G1: Streaming and tool traces | Live SSE tool events; final text chunked after computation, not raw LLM token streaming |
| G2: Preference memory | Previous-order recall, revalidated |
| G3: Live order tracking | Authenticated SSE |
| Bonus | Voice, Hinglish, shared carts, time/weather suggestions |

Voice support depends on the browser. External Inspector/Cursor UI and live weather have not been independently verified; the hosted MCP transport was tested using the official SDK.

## Deployment

The application is hosted as a single Render web service with Neon PostgreSQL. Frontend assets are served by FastAPI, so a separate frontend deployment is not needed.

- **Build:** `pip install -r requirements.txt`
- **Start:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
- **Health check:** [`/api/health`](https://twiggy-genie-c86k.onrender.com/api/health)
- **Configuration:** `DATABASE_URL`, `GROQ_API_KEY` and `GROQ_MODEL` are configured in the hosting environment.

Use [`render.yaml`](render.yaml) for deployment configuration. Render supplies `PORT`; the internal MCP client defaults to loopback on that port. For other hosts, set `PUBLIC_BASE_URL` to the public HTTPS origin.

## Project structure

```text
Twiggy-Genie/
├── backend/          # API, database, commerce, agent and MCP server
├── data/             # Original restaurants, dishes and sample intents
├── frontend/         # Web interface and illustrative images
├── evals/            # Evaluation runner and recorded results
├── tests/            # Core and integration tests
├── .env.example
├── ARCHITECTURE.md
├── README.md
├── requirements.txt
└── render.yaml
```

## Limitations and future work

- Restaurant availability, delivery and order stages are simulated rather than integrated with real services. ETA uses distance and preparation time, with city-centre fallback if coordinates are not supplied.
- Carts currently support one restaurant; shared carts validate the host and adding guest but do not track each guest's individual consumption.
- The catalogue's declared allergen data is the source of validation. Representative menu imagery does not establish ingredients or actual food safety.
- Weather availability, speech compatibility, model quotas and hosting cold starts may affect the experience.
- Production-ready email verification, password reset, rate limiting, token-revocation UI, migrations, monitoring and real payments are outside the current scope.

## AI usage and contribution

ChatGPT assisted with planning, dataset inspection, implementation, refactoring, tests, debugging, UI and documentation. OpenAI image generation produced illustrative menu and landing-page imagery, not photographs of the simulated restaurants.

I configured the development environment and credentials, ran the application and test/evaluation scripts on Windows, exercised the frontend, incorporated changes, pushed the repository and deployed the service. The official MCP smoke test was also run against the hosted application. AI-assisted code and documentation require my own review and understanding for the walkthrough.
