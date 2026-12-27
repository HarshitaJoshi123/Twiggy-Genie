# Twiggy Genie — System Architecture

## Overview

Twiggy Genie consists of three main components:

1. **Commerce backend** — manages restaurants, menus, user profiles, carts, orders and safety checks.
2. **MCP server** — exposes commerce operations as eight authenticated, typed tools through the Model Context Protocol (MCP).
3. **Genie web application** — provides conversational ordering, a live cart, menu browsing and order tracking.

Genie and external MCP clients use the same commerce tools and backend safety checks.

## 1. Component architecture

```mermaid
flowchart TD
    U["User"] --> UI["Genie Web App"]
    E["External MCP Client"] -->|Bearer token| MCP["FastMCP Server /mcp"]

    UI -->|REST and SSE| API["FastAPI Backend"]
    API --> GATE["Intent and Consent Gate"]
    GATE -->|Open-ended request| AGENT["LangGraph Agent"]
    AGENT <-->|Tool selection| LLM["Groq LLM"]
    AGENT -->|Authenticated MCP HTTP client| MCP
    GATE -->|Controlled actions| MCP

    API --> COM["Commerce Service and Guardrails"]
    MCP --> COM
    COM --> DB[("Neon PostgreSQL")]
    COM --> SIM["Order Status Simulator"]
    SIM --> API
```

### Main components

| Component | Role |
|---|---|
| FastAPI + web frontend | Hosts the UI, REST endpoints and SSE streams. |
| Intent and consent gate | Handles confirmations, common edits and controlled actions. |
| LangGraph + Groq | Interprets requests, selects allowed tools and generates replies. |
| FastMCP | Exposes authenticated, typed tools over Streamable HTTP. |
| Commerce service | Validates constraints, calculates ETA and manages carts and orders. |
| Neon PostgreSQL | Persists the catalogue and user state. |

## 2. Data model

Authentication, catalogue and invitations use relational tables. Each user's cart, orders and chat state are stored together in a JSON record.

```mermaid
erDiagram
    USERS ||--o{ TOKENS : owns
    USERS ||--|| USER_STATE : has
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

### User state

Each user has an independent state record containing:

- **Profile:** address, city, dietary preferences, allergens and default budget.
- **Cart:** dish IDs, quantities and a cart revision number.
- **Pending confirmation:** random confirmation ID, expiry, cart revision, total amount and high-value approval stage.
- **Orders:** snapshots of placed orders and their timestamps.
- **Conversation:** chat messages and temporary ordering constraints.

The catalogue is seeded using the supplied dataset of **120 restaurants and 3,000 dishes**. Prices and dish information come from this catalogue, not from the LLM.

### Data consistency

PostgreSQL row locking (`SELECT FOR UPDATE`) serializes concurrent changes to a user's state. Cart changes, confirmation validation and order creation can be performed atomically in a transaction. SQLite development uses a process lock.

## 3. Agent workflow

```mermaid
flowchart TD
    A["User sends a message"] --> B{"Explicit confirmation?"}
    B -->|Yes| C{"Pending preview valid?"}
    C -->|No| D["Ask user to review cart"]
    C -->|Yes| E{"First approval of order above ₹2,000?"}
    E -->|Yes| F["Create approved preview and ask again"]
    E -->|No| G["Place simulated order through MCP"]

    B -->|No| H{"Request too ambiguous?"}
    H -->|Yes| I["Ask one clarifying question"]
    H -->|No| J{"Read-only menu browsing?"}
    J -->|Yes| K["Search and show matching dishes"]
    J -->|No| L{"Controlled action or model unavailable?"}
    L -->|Yes| M["Use deterministic MCP routing"]
    L -->|No| N["LangGraph selects permitted MCP tools"]
    N --> O{"Cart safely updated?"}
    O -->|Yes| P["Generate authoritative cart preview"]
    O -->|Clear request, empty cart, no update| M
    O -->|More information needed| I
    M -->|Ordering request with matching dishes| P
    M -->|Tracking or cancellation| R["Return order status or result"]
    M -->|No safe match| S["Explain or refuse request"]
    P --> Q["Show cart and wait for confirmation"]
```

### Ask versus act

- **Ask:** If essential information is missing, ask a clarifying question.
- **Browse:** For menu requests, show choices using read-only tools.
- **Act:** For clear ordering requests, select compatible dishes and prepare the cart.
- **Confirm:** Show the cart and wait for a separate explicit yes before checkout.

The deterministic gate handles quantity changes, cancellation, tracking and confirmations. If the model gives an unproductive reply and the existing cart is empty, deterministic recovery can act on sufficient parsed criteria using the same MCP tools. It never invents dishes or relaxes hard constraints.

## 4. MCP integration

The remote MCP server uses the **official Python MCP SDK (FastMCP)**. It exposes a Streamable HTTP endpoint and requires a personal bearer token for authenticated tool calls.

- **Hosted endpoint:** `https://twiggy-genie-c86k.onrender.com/mcp`
- **Local endpoint:** `http://localhost:8000/mcp`
- **Test token endpoint:** `POST /api/eval/token`

The eight tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`.

Genie connects to its own MCP endpoint using an authenticated HTTP client. External clients use the same endpoint and validation rules. See [README.md](README.md) for tool explanations, test token generation and client setup.

## 5. Guardrails and order confirmation

### Backend-enforced safety

| Guardrail | Implementation |
|---|---|
| Diet and allergies | Dish restrictions are checked before cart additions and again at checkout. |
| Budget | Search and commerce logic enforce relevant price and total constraints. |
| Restaurant availability | Closed restaurants cannot accept orders. |
| User isolation | Authenticated requests are associated with the token's owner; carts and orders are scoped to that user. |
| Prompt injection | Restaurant descriptions are treated as untrusted catalogue data and excluded from the model context. |
| High-value orders | Orders above ₹2,000 require an additional approval stage. |
| Shared carts | Invitation holders can view and add items to the shared cart, but cannot place an order on the host's behalf. Host and adding guest restrictions are checked. |

The model receives only the profile information needed for ordering, such as city, diet, allergies and budget, rather than the user's name or full address.

### Confirmation flow

```mermaid
sequenceDiagram
    participant U as User
    participant G as Genie
    participant M as MCP Server
    participant C as Commerce Backend

    U->>G: Request food
    G->>M: Search and add matching dishes
    M->>C: Validate restrictions
    G->>M: preview_order
    M->>C: Validate cart and create confirmation
    M-->>G: Confirmation ID and order summary
    G-->>U: Display cart and ask for approval
    U->>G: Yes

    opt Total above ₹2,000
        G->>M: preview_order with high-value approval
        M-->>G: New approved confirmation
        G-->>U: Ask for final confirmation
        U->>G: Yes
    end

    G->>M: place_order with confirmation ID
    M->>C: Validate and consume confirmation
    C-->>M: Simulated order
    M-->>G: Order details
    G-->>U: Order placed
```

A confirmation ID is valid for five minutes, belongs to a specific user and cart revision, and can be used only once. Changing the cart invalidates its previous preview.

The built-in chatbot does not give the LLM direct access to `place_order`. Only the deterministic consent gate can trigger that tool after an explicit user confirmation.

External MCP clients must obtain human consent within their own conversation. The server can enforce the confirmation ID and approval stage, but cannot independently observe a third-party client's conversation.

## 6. Delivery ETA and order simulator

### Estimated delivery time

ETA combines dish preparation time with estimated travel time:

```text
ETA = preparation minutes + ceil(distance in km × 3)
```

Distance is calculated using the Haversine formula. The travel estimate assumes an average speed of 20 km/h. The cart ETA is the maximum ETA among its items. City-centre coordinates are used when actual coordinates are not provided.

This is a simulation; real-time traffic, address geocoding and live restaurant operations are not integrated.

### Order lifecycle

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    DELIVERED --> [*]
    CANCELLED --> [*]
```

Order status advances in 15-second simulated stages, independently of the displayed ETA. Stored timestamps preserve progress across restarts. Cancellation is available before PREPARING.

## 7. Frontend and real-time updates

The frontend is built with HTML, CSS and JavaScript and served by FastAPI. It includes an animated welcome screen, Genie chat, catalogue browser, profile management, live cart and order history.

- **Chat updates:** SSE delivers tool-call events as they happen and progressively displays the final reply after it is generated. This is not raw LLM token streaming.
- **Order tracking:** authenticated SSE sends status changes to the frontend.
- **Voice:** the browser Web Speech API provides speech recognition and synthesis. Responses are converted to clean plain text before speech output.
- **Menu images:** representative AI-generated images are mapped by base dish name; menu variants may share an image. Images do not represent actual restaurant dishes or establish allergen information.

## 8. Deployment

**Live application:** [twiggy-genie-c86k.onrender.com](https://twiggy-genie-c86k.onrender.com)

| Service | Purpose |
|---|---|
| Render | Hosts one FastAPI service for the frontend, REST, MCP and SSE. |
| Neon | Provides persistent PostgreSQL storage. |
| Groq | Provides model inference. |

The internal MCP client connects over HTTP to the port assigned by Render. Database and model credentials are injected through environment variables. Static files are served from the dedicated `frontend/images` directory, not the project root.

On startup, SQLAlchemy initializes a new database and seeds the catalogue when needed. Catalogue data is loaded into an in-memory cache.

The hosted official MCP SDK smoke test passed, checking all eight schemas, authentication, cart operations, confirmation, replay protection, isolation and the Genie-to-MCP round trip.

## 9. Design decisions and trade-offs

| Decision | Reason and trade-off |
|---|---|
| Single FastAPI deployment | Simplifies hosting, same-origin API requests and MCP integration. Independent service scaling is deferred. |
| Relational catalogue with per-user JSON state | Simplifies atomic cart and order updates. Larger-scale analytics and independent order queries would benefit from normalized cart, order and confirmation tables. |
| LLM plus deterministic routing | Supports natural-language flexibility while keeping critical actions predictable. Fallback routing is less flexible than model-driven reasoning. |
| Server-owned confirmation | Prevents invalid, expired or replayed checkout attempts. External MCP clients must still ask the user for actual consent. |
| SSE for live updates | Provides simple one-way server-to-browser updates without managing a WebSocket connection. |
| Simulated ETA and order status | Enables reproducible ordering flows without real delivery infrastructure. Estimates are not actual delivery commitments. |
| In-memory catalogue cache | Reduces database reads during search. Catalogue changes require refreshed cached data. |
| Browser-native voice | Avoids requiring an external speech service. Support depends on browser and microphone permissions. |

## 10. Limitations and future improvements

The current implementation is a simulated commerce platform, not a production delivery service. Future improvements include normalized order storage, schema migrations, rate limiting, email verification, password reset, token management, monitoring and integrations for real restaurant availability, traffic and payments.

Hosting cold starts, model quotas, voice compatibility and weather availability may affect the user experience. The external MCP transport was verified with the official SDK; external client UI and live weather still require separate verification.

Evaluation results, including observed constraint violations and remaining failed intents, are documented in [README.md](README.md) and [evals/results-groq-priced.json](evals/results-groq-priced.json).
