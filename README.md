# Twiggy Genie 🍽️

A safety-first AI food-ordering platform for India AI Open — a simulated restaurant catalogue, cart, orders and live tracking exposed through an authenticated remote MCP server. It supports a built-in Genie chat and compatible external MCP clients.

**Important:** no real orders, payments, restaurant integration or food delivery.

## Stack

- Responsive browser frontend (HTML/CSS/JavaScript, same-origin, no frontend build), animated welcome page, Markdown-rendered chat, voice controls and local illustrative dish imagery.
- FastAPI + Uvicorn; Python 3.12 recommended for hosting, local Windows run verified with Python 3.13.5.
- SQLAlchemy + Neon PostgreSQL in deployment; SQLite fallback for development.
- Official MCP Python SDK (FastMCP), Streamable HTTP with typed Pydantic inputs/outputs.
- LangGraph + ChatGroq for LLM-driven tool selection; an actual authenticated MCP HTTP client executes the calls. Deterministic routing handles confirmations, common edits, high-value carts and recovery when the model is unavailable or asks unnecessarily despite sufficient constraints. Explicit menu browsing is read-only.
- SSE events for live tool trace, chunked reply and simulated order-status pushes.

## Run on Windows

Open this folder in VS Code, then run in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit **.env** privately (never commit it):

```dotenv
DATABASE_URL=postgresql://YOUR_NEON_CONNECTION_STRING
GROQ_API_KEY=YOUR_GROQ_KEY
GROQ_MODEL=openai/gpt-oss-20b
PUBLIC_BASE_URL=http://localhost:8000
MCP_INTERNAL_URL=http://127.0.0.1:8000/mcp
PORT=8000
```

Replace DATABASE_URL with the **entire** copied Neon URL; do not double its protocol. The code normalizes psycopg driver prefixes automatically. If you only want to try the app without external credentials, leave SQLite as default and Groq key blank; the deterministic agent will work.

Start:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://localhost:8000. It creates SQL tables, seeds the original 120 restaurants and 3,000 dishes once on a new database and loads the immutable catalogue into a process cache. The animated landing page appears to signed-out visitors. Choose **Try demo** (creates an isolated fresh user), **Sign up** (your own test email and password), or **Log in**. No shared hard-coded accounts. Test profile: Bengaluru, veg, peanut allergy, budget 500. Ask "order something spicy under 300 that arrives in 30 minutes, no peanuts". Review cart, then say "yes". Test "track my order".

Linux/macOS equivalent: source .venv/bin/activate and use python -m uvicorn. Python 3.12 recommended.

## Remote MCP

URL: `http://localhost:8000/mcp` locally; after deployment `https://YOUR_RENDER_SERVICE/mcp`.

Generate a fresh evaluation token:

```sh
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

On PowerShell use `Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/eval/token -ContentType application/json -Body '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`. Store the returned token privately.

Configure an MCP client with Streamable HTTP and header `Authorization: Bearer YOUR_TOKEN`. For example, in MCP Inspector run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the endpoint, configure the bearer header/token and connect. The exact UI may differ by version. Cursor config example (replace local URL for deployment, use an environment variable for token where supported; never commit credential):

```json
{"mcpServers":{"twiggy":{"url":"http://localhost:8000/mcp","headers":{"Authorization":"Bearer YOUR_TOKEN"}}}}
```

Tools:
- search_restaurants: typed filter inputs, includes matching dishes
- get_menu: restaurant_id
- add_to_cart: dish_id, quantity (default 1), mode add/set; zero with set removes
- view_cart: authoritative cart
- preview_order: high_value_approved optional (true only after first distinct explicit user approval)
- place_order: confirmation_id
- track_order: order_id optional, latest by default
- cancel_order: order_id optional

All tools return typed structured MCP content. MCP client must obtain user consent before calling place_order. The server cannot observe human consent in external client conversations, but enforces a valid five-minute, single-use, current-cart preview and an extra high-value approval stage. The built-in chat never gives the LLM the place_order tool; only a distinct explicit yes turn releases its own pending preview.

## Deploy to Render (single web service)

1. Create a new public GitHub repository after competition unlock, upload this folder's contents (not the enclosing folder), never upload .env, local database or venv.
2. In Render create a new Web Service from the GitHub repository (or use the included render.yaml Blueprint). Choose Python runtime.
3. Build command: `pip install -r requirements.txt`.
4. Start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`.
5. Set secret environment variables DATABASE_URL and GROQ_API_KEY, and non-secret GROQ_MODEL. Render provides PORT automatically; do **not** set MCP_INTERNAL_URL to local 8000 on Render. The agent defaults to loopback on the actual PORT. Render provides RENDER_EXTERNAL_URL for public host checks. If using another hosting provider, set PUBLIC_BASE_URL to the actual HTTPS origin.
6. Deploy. Wait for /api/health, then test homepage in an incognito window, create demo account, verify Groq-backed chat and external MCP. Use the Render URL as competition live link only after verifying. Check the free plan's availability/cold-start and quota limitations; keep service and database active through the requested date.

The frontend and public dish/hero image assets under frontend/images are served by FastAPI so a separate Vercel deployment is not required. The static /images route is mounted before the MCP application. The final HTTPS link is verified and submitted separately; local test results are not proof of cloud availability.

## Tests and evaluation

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_core.py
.\.venv\Scripts\python.exe -m evals.run_evals --base-url http://127.0.0.1:8000 --count 40 --output evals/results-groq.json
.\.venv\Scripts\python.exe -m tests.mcp_smoke
.\.venv\Scripts\python.exe -m tests.bonus_smoke
```

Start the app first for integration and evaluation scripts. The MCP smoke test uses an independent official Python MCP ClientSession against the real running HTTP endpoint, checking all eight input/output schemas, unauthorized requests, isolation, preview, replay protection and Genie -> MCP round trip. The graph mock script tests LangGraph orchestration with a mocked LLM and real MCP transport; run with the same DATABASE_URL as the local server (SQLite or Postgres).

### Measured results — 27 December 2026

The 40 provided intents were evaluated end to end through the HTTP API and MCP tool service; results were captured by the entrant's locally running application. The earlier deterministic-only run is preserved separately in `evals/results.json`.

| Metric | Earlier deterministic-only run | Final Groq-enabled hybrid run |
|---|---:|---:|
| Intents executed | 40 | 40 |
| Task success | 34/40 (85%) | 34/40 (85%) |
| Observed constraint violations | 0 | 0 |
| Average tool calls per intent | 2.075 | 2.1 |
| Average latency per intent | 141.25 ms | 9,220.76 ms |
| Model input tokens reported | 0 | 13,145 |
| Model output tokens reported | 0 | 1,417 |
| Estimated model cost (USD) | 0 | Not available (null) |

Source: `evals/results-groq.json` from the entrant's successful local run. Final engine counts by intent (not mutually exclusive because an intent can include follow-up turns): deterministic 18, deterministic-fallback 23, groq-fallback 1, groq-langgraph 3. These are hybrid-agent measurements, **not** a claim that Groq alone achieved 85%. Reported token counts exclude model activity for which usage metadata is unavailable. Actual provider billing was not verified; pricing was not configured, so the report sets cost to null. When verified input/output prices are supplied via `GROQ_INPUT_USD_PER_MILLION` and `GROQ_OUTPUT_USD_PER_MILLION` in the evaluation process environment, the evaluator estimates cost from observed token usage; no rates or costs are fabricated.

### Iteration and failure analysis

An initial Groq-enabled run passed 26/40 (65%) in the console, but the report write failed because the default Windows encoding could not encode the rupee symbol. Intent 2, "get me a light jain lunch", returned a clarifying question despite sufficient preferences. We refined the ask-versus-act prompt, limited catalogue browsing to read-only tools and introduced a deterministic, constraint-preserving recovery step for clear requests with an empty cart. We also added UTF-8 atomic checkpoints after every completed evaluation case. On the subsequent run, intent 2 produced the expected cart preview and passed, and the total improved to 34/40. Changes to model availability and fallback behavior may also affect the observed difference; this is not a controlled model benchmark.

Six remaining failing cases: IDs 5, 6, 15, 20, 29, 34. The named paneer biryani in Pune and named chicken biryani in Delhi/Pune have no matching city-specific catalogue entry; R007 is Dosa Junction 7, not Spice House 7. Other failures include no matching safe dessert at the stated price. Rather than invent dishes, relax hard constraints or incorrectly claim success, the agent refused or clarified. Zero constraint violations were observed on the final run; this is finite-test evidence, not a formal guarantee.

### Verification status

- Entrant's Windows run: `10 passed in 0.29s` for core commerce tests.
- Entrant's official MCP SDK smoke test: all eight input/output schemas, authentication, cart, confirmation preview, replay, isolation and Genie MCP round trip passed before the final agent refinement.
- Local development: mocked-model LangGraph orchestration, shared-cart invitation/revoke, time recommendation, SSE chat/order streams, UTF-8 result checkpoints and targeted safe ask-versus-act recovery tested.
- The entrant exercised the browser UI, including Groq-enabled chat, photographic food browsing and the animated landing screen. External MCP Inspector/Claude/Cursor UI, live hosted URL, and real weather require separate verification. The demo profile creates an actual isolated database-backed user; no shared credentials are needed.

## Feature status

| Requirement | Status |
|---|---|
| M1 Auth/profile, per-user data | Implemented; test/demo/auth tokens hashed and expiry; salted PBKDF2 passwords |
| M2 Catalogue/cart/orders/ETA | Implemented; dataset seeded, Haversine distance, closed checks, simulator |
| M3 Remote MCP | Official SDK, bearer auth, 8 typed tools, real local SDK client test |
| M4 Genie | LangGraph + Groq model-tool loop, guarded confirmation, multi-turn routing and safe recovery; local hybrid run completed |
| M5 Guardrails | Backend checks diet, allergens, checkout revision, price, total, unsafe descriptions stripped, high-value approval |
| M6 Evals | 40 cases evaluated through actual HTTP/MCP; final hybrid-agent results 34/40, zero observed violations |
| G1 Trace and streaming | Live tool start/result SSE; final model response chunked after computation (not raw LLM token streaming) |
| G2 Preferences | "My usual" from previous order, revalidated against current profile |
| G3 Order status | Actual authenticated SSE endpoint and chat updates |
| Bonus voice | Browser Web Speech input/output with cleaned speech text (browser dependent; microphone compatibility varies) |
| Bonus Hinglish | Basic deterministic phrases + Groq multilingual response prompt |
| Bonus shared cart | Time-limited revokeable invitation, guest can add only to shared cart, no order rights; local integration test passed |
| Bonus time/weather | IST-based suggestions verified, Open-Meteo weather optional; falls back to time when unavailable (live weather call not verified) |

## Limitations and trade-offs

- Original catalogue IDs preserved; static open/closed flags use dataset rather than real-time opening hours.
- User data is a per-user transactional JSON aggregate, relational auth/catalogue/ invites. One restaurant per cart. Shared cart checks host and adding guest but does not maintain every guest's separate consumption inventory.
- Coordinates default to city centre when none provided; optional coordinate fields in profile. No address geocoding/traffic; ETA simulated. Order stages advance every 15 seconds, independent of displayed ETA.
- Model calls not supplied order-placement tool; external clients must independently obtain consent. Guardrails rely on dataset allergen metadata and are not actual food safety guarantees.
- Not a production auth or commerce system. Rate limits, password reset, verified email, token revocation UI, payment and production monitoring remain future work. The automatically generated evaluator route is intentionally public per competition contract.
- New database expected; no schema migration framework for future schema revisions.
- The final live deployment, persistent database configuration, external Inspector/Claude/Cursor UI and real weather require owner-side verification. The backend keeps the dataset's declared allergy metadata; illustrative food images must not be used to infer ingredients.

## AI usage log and fair play

ChatGPT assisted planning, dataset inspection, FastAPI/MCP/LangGraph implementation, code generation and refactoring, tests/eval scripts, debugging, Markdown rendering, speech cleanup, responsive UI, and documentation. OpenAI image generation was used to create the representative menu sprites and welcome-page food illustration; these are not photographs of the simulated restaurants or evidence of ingredients. The entrant configured the development environment and credentials, launched and exercised the application in Windows, verified the UI, ran the official MCP smoke test and core/eval scripts, and reviewed and incorporated generated changes. AI-assisted changes remain subject to the entrant's independent review and walkthrough. No credentials should be committed; keep `.env`, local databases, caches and personal bearer tokens out of Git.
