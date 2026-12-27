# Twiggy Genie — architecture

## Component diagram

```mermaid
flowchart TD
    UI[Browser: landing / Genie / live cart / menu / group invite]
    EXT[External MCP client]
    API[FastAPI REST API]
    GRAPH[LangGraph: model / tool loop]
    GATE[Deterministic consent & intent gate]
    MCP[Official FastMCP /mcp, Streamable HTTP]
    COM[Commerce services + guardrails]
    DB[(Neon PostgreSQL via SQLAlchemy)]
    GROQ[Groq LLM]
    UI -->|same-origin HTML and public images| API
    UI -->|chat SSE + REST| API
    UI -->|order SSE| API
    API --> GATE
    GATE -->|normal food request| GRAPH
    GRAPH <-->|tool selection| GROQ
    GRAPH -->|authenticated MCP ClientSession| MCP
    GATE -->|explicit approval / edit| MCP
    EXT -->|Bearer token| MCP
    API --> COM
    MCP --> COM
    COM --> DB
```

## Data model and atomic order state

```mermaid
erDiagram
 USERS ||--o{ TOKENS : authenticates
 USERS ||--|| USER_STATE : owns
 USERS ||--o{ GROUP_INVITES : creates
 RESTAURANTS ||--o{ DISHES : offers
 USERS {
  String id PK
  String email UK
  String password_hash
  String salt
  JSON profile
  Integer version
 }
 TOKENS {
  String digest PK
  String user_id FK
  Float expires
 }
 USER_STATE {
  String user_id PK
  JSON data
 }
 RESTAURANTS {
  String id PK
  String city
  String cuisine
  Boolean is_open
  JSON data
 }
 DISHES {
  String id PK
  String restaurant_id FK
  Integer price
  String veg_type
  JSON data
 }
 GROUP_INVITES {
  String digest PK
  String owner_id FK
  Float expires
 }
```

State aggregate holds cart lines (exact dish ID, quantity), cartVersion, a single pending confirmation (random ID, revision, expiry, high-value stage, total), order snapshots, messages and temporary chat constraints. All price and catalogue fields come from the original seeded catalogue. PostgreSQL SELECT FOR UPDATE locks the user row; state and profile are replaced in one transaction. Local SQLite uses a process lock. This intentionally favors atomic correctness over independently normalized cart/order tables. Future scale: normalize order lines, confirmations, cart rows and conversation storage.

## Agent flow

```mermaid
flowchart TD
 A[New user message] --> B{Explicit confirmation?}
 B -->|yes| C{Valid pending preview?}
 C -->|no| D[Ask for review]
 C -->|yes| E{First high-value approval?}
 E -->|yes| F[New approved preview: ask again]
 E -->|no| G[Call place_order over MCP]
 B -->|no| H{Vague request?}
 H -->|yes| I[Ask one clarifying question]
 H -->|no| J[Parse server-owned hard constraints]
 J --> K{Catalogue browsing?}
 K -->|yes| R[Read-only MCP search and menu tools]
 R --> S[Show choices without adding items]
 K -->|no| L{Deterministic edit or model unavailable?}
 L -->|yes| T[Controlled MCP tool calls]
 L -->|no| M[LangGraph model selects allowed tools]
 M --> N[Execute tools via authenticated MCP]
 N --> Q{Safe cart mutation or actionable request?}
 Q -->|cart updated| O[Backend-owned cart preview]
 Q -->|clear request, no mutation, empty cart| T
 Q -->|not enough information| I
 T --> V{Matching safe items for request?}
 V -->|yes| O
 V -->|no| W[Refuse or explain alternatives]
 O --> P[Show preview and wait for distinct confirmation]
```

The deterministic recovery path runs only when the model returns an unproductive reply, no item was added, the existing cart is empty, and parsed criteria are sufficient to make a reasonable selection. It uses the same MCP search/add/preview calls, preserves trace and observed model usage, and refuses unavailable matches. Explicit catalogue browsing does not bind the add_to_cart tool. The deterministic gate handles quantity changes, cancellation, tracking, and yes/no confirmations separately from free-form ordering.

The LLM sees only necessary city, diet, allergy and budget data, not the address or user's name. Restaurant descriptions are discarded before model context. No place_order tool is bound to the model. Typed outputs aid machine-readable reasoning; shared server checks cannot be bypassed by model text. The external client is responsible for actual consent in its own UI. Replaying a preview, using another user's ID, modifying a cart, expiry or missing high-value stage fails.

## Order lifecycle

PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED, with 15-second simulator stages. CANCELLED can occur before PREPARING. Lifecycle uses timestamps so restarts preserve status. ETA = prep minutes + ceil(Haversine distance km × 3), assuming 20 km/h. Cart ETA is max item ETA. Default city centre is a documented fallback, not a claimed geocoded location.

## Deployment

The same FastAPI process serves HTML, public image assets from frontend/images, REST, MCP and SSE. Static images are mounted at /images before the final root MCP mount; the static mount cannot expose the project root or environment files. The animated welcome screen is frontend-only; existing sessions bypass it. Menu pictures are two 5×5 AI-generated image atlases, mapped by normalized base dish name so menu variants share an illustrative tile. Chat blocks use a safe DOM-based Markdown renderer, and Web Speech output consumes cleaned plain speech text rather than markup. Render service environment injects secrets at runtime and dynamic PORT; the Genie agent opens an internal HTTP connection to its own MCP endpoint. SQLAlchemy connects to Neon via the secret DATABASE_URL, auto-creates schema for a new DB and seeds both relational tables. The original catalogue is cached after seeding and read from database on startup. No client bundle contains secret keys. Provider free-tier cold-start and availability should be verified by the owner.
