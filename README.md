# SettleIn: MSRIT Student Relocation Assistant

A small, terminal-based **multi-agent** assistant built with **Google ADK** for students moving to
M S Ramaiah Institute of Technology (MSRIT), Mathikere, Bengaluru.

Ask in plain English about:
- **PG/hostel listings** near MSRIT and their publicly listed rent and facilities (Google Search grounding)
- **Nearby essentials** such as hospitals, pharmacies, groceries, restaurants, cafes, ATMs, bus stops, metro and hostels (OpenStreetMap)
- **A monthly budget**, and whether it fits your allowance (deterministic Python calculator)

```
You: How far is Sanjaynagar from MSRIT, and is a Rs 8,500 PG there plus Rs 4,000 food
     and Rs 1,000 transport OK on Rs 16,000?
  [settlein_root -> locality_guide]
  [settlein_root -> budget_planner]
  [locality_guide -> settlein_root] done
  [budget_planner -> settlein_root] done
SettleIn: ...one combined answer...
```

---

## 1. Setup

Requires Python 3.10+.

```bash
cd multiagent_orchestration
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then put your key in .env
```

Two ways to run it:

```bash
python main.py              # terminal chat with a live agent/tool trace
adk web .                   # ADK Dev UI at http://127.0.0.1:8000, select "settlein"
```

`adk web` expects an `<app>/agent.py` that exposes `root_agent`. `settlein/agent.py` is a one-line
shim that re-exports `root_agent` from `agents.py`, so both entry points run exactly the same agents.
The Dev UI shows every event, function call and function response graphically, which is useful for a demo.
Run `adk web .` from the project folder (it loads `.env` from there).

`.env` settings:

| Variable | Meaning |
|---|---|
| `GEMINI_API_KEY` | Gemini API key from https://aistudio.google.com/apikey (`GOOGLE_API_KEY` also works) |
| `GOOGLE_GENAI_USE_VERTEXAI` | `FALSE` to use AI Studio rather than Vertex AI |
| `GEMINI_MODEL` | Model for all agents. Default `gemini-3.1-flash-lite` (see section 7 for why) |

`.env` is in `.gitignore`. Never commit a real key.

Type `exit` (or press Ctrl+D) to quit.

## 2. Project structure

```
multiagent_orchestration/
├── agents.py        # root agent + 3 specialist agents
├── tools.py         # 3 plain Python tool functions + haversine and geocode helpers
├── main.py          # terminal chat loop, ADK runner, live event trace
├── settlein/agent.py  # 1-line shim so `adk web .` can find root_agent
├── requirements.txt # pinned: google-adk, requests, python-dotenv
├── .env.example     # configuration template (no secrets)
└── README.md
```

Pinned versions (tested): `google-adk==2.11.0` (which pulls in `google-genai==2.33.0`),
`requests==2.34.2`, `python-dotenv==1.2.4`.

## 3. Architecture

```
user ─► main.py (InMemoryRunner, chat loop)
          │
          ▼
     settlein_root  (LlmAgent, decides which specialists to call)
      ├── AgentTool(pg_finder)       ─► google_search (built-in Gemini grounding)
      ├── AgentTool(locality_guide)  ─► find_nearby_places ─► OSM Overpass API
      │                              └► distance_from_college ─► Nominatim + haversine
      └── AgentTool(budget_planner)  ─► estimate_monthly_budget (pure Python arithmetic)
          ▲
          └── each specialist's final answer returns to the root as a tool result,
              and the root merges them into one reply
```

### Agents (all defined in `agents.py`)

| Agent | Responsibility | Tools | Why it exists as a separate agent |
|---|---|---|---|
| `settlein_root` | Understands the request, chooses specialists, chains them, merges results | `AgentTool(pg_finder)`, `AgentTool(locality_guide)`, `AgentTool(budget_planner)` | The orchestrator. Its job is decision-making and synthesis, not data lookup. |
| `pg_finder` | Publicly listed PGs/hostels with rent and facilities **only when a source states them** | `google_search` (built-in) | Gemini's built-in Google Search tool is a model-side grounding tool. Keeping it alone in its own agent avoids mixing it with custom function tools, which some model and SDK combinations reject. It also has its own honesty rules for web data. |
| `locality_guide` | Nearby essentials and straight-line distance from MSRIT | `find_nearby_places`, `distance_from_college` | A different data source (OpenStreetMap) and different caveats (incomplete coverage, straight-line distance). |
| `budget_planner` | Monthly totals, surplus/deficit, category shares, affordability | `estimate_monthly_budget` | Arithmetic must be deterministic, so the LLM only collects inputs and explains the result. It also handles missing values (it asks, or states defaults). |

Every agent uses the same model object, `LLM` (configured by `GEMINI_MODEL`, with automatic retries on
HTTP 429/503). Each one has a `name`, a `description` (what the root reads when deciding whom to call),
an `instruction` (its system prompt and rules) and `tools`.

### How the root chooses and invokes specialists
1. ADK wraps each specialist in `AgentTool`. The tool's **name** is the agent's name, and its
   **description** is the agent's `description`. The root model sees three callable tools.
2. Gemini reads the user message plus these descriptions and emits a **function call**, for example
   `locality_guide(request="How far is Sanjaynagar from MSRIT?")`. It may emit several calls in one turn
   (as in the trace above, where both ran in parallel), or call one, read the result, and then call
   another (chaining, e.g. PG areas → distances).
3. ADK runs the specialist as a nested agent with its own model call and tools. The specialist's
   **final text** comes back to the root as the **function response**.
4. The root model receives all the responses and writes one merged answer.

For a greeting such as "hi", the root calls **no** specialist. This was observed in testing.

### AgentTool vs transfer-style `sub_agents`
- **`sub_agents=[...]` (transfer):** the root can *hand over* the conversation with
  `transfer_to_agent`. The sub-agent then talks to the user directly, and control does not come back
  to the root within that turn. This suits routing ("send billing questions to the billing agent").
- **`AgentTool(agent)` (invocation):** the specialist runs like a function call, and its answer is
  **returned to the root**. The root can call several specialists, feed one's output into another and
  combine the results.

SettleIn uses `AgentTool` because a combined question ("PGs + distances + budget") needs the root to
collect results from more than one specialist and merge them into one reply. Neither approach is
universally better. Transfer is simpler and cheaper for pure routing, while AgentTool suits
orchestration that needs aggregation. The trade-off is that AgentTool makes more model calls per
turn, because the root makes a final call to merge the results.

## 4. Tools (`tools.py`)

| Function | What it does | Data source |
|---|---|---|
| `find_nearby_places(category, radius_m=1500, near="")` | Places of a supported category within a radius (100–5000 m) of MSRIT, or of an area given in `near`. Returns up to 10 named places sorted by distance, each with `distance_km`, coordinates and an `osm_link`. | OpenStreetMap Overpass API |
| `distance_from_college(place)` | Geocodes a place inside Bengaluru and returns the straight-line distance from MSRIT plus the resolved address. | Nominatim + haversine |
| `estimate_monthly_budget(rent, food, transport, other, monthly_allowance)` | Validates non-negative inputs. Returns total, surplus (negative = deficit), % share per category and an `affordable` flag. | Pure Python |

Supported categories: `hospital` (includes clinics), `pharmacy`, `grocery` (supermarket, convenience,
greengrocer), `restaurant` (includes fast food), `cafe`, `atm` (includes banks), `bus_stop`, `metro`, `hostel`.

Every tool returns a dict with a **`status`** field (`ok`, `no_results`, `not_found` or `error`) plus a
human-readable `message`, so the agent can tell "nothing found" apart from "the service failed" and
report each one honestly.

MSRIT's coordinates (13.0309207, 77.5647436) were taken from Nominatim (OSM way 166365464). Changing
`COLLEGE_LAT/COLLEGE_LON` in `tools.py` adapts the app to another campus.

### How ADK turns Python functions into tools
When a plain function is placed in `tools=[...]`, ADK wraps it as a `FunctionTool`. It reads:
- the **function name** → the tool name the model calls,
- the **type hints** (`str`, `int`, `float`, defaults) → the JSON schema for the parameters,
- the **docstring** → the tool description and parameter explanations the model sees.

That is why the docstrings in `tools.py` are written for the model: they list the valid categories,
ranges and meanings. When Gemini decides to call a tool, ADK runs the real Python function with the
model's arguments and sends the returned dict back to the model.

### Why the arithmetic is a Python tool
LLMs can make arithmetic mistakes, especially with percentages and several numbers at once.
`estimate_monthly_budget` always gives the same, correct answer for the same input, it can be
unit-tested, and it validates inputs (negative values are rejected). The model is only asked to
collect inputs, state any assumed defaults, and explain the numbers the tool returned.

## 5. Events: how tool calls show up

`main.py` uses `InMemoryRunner.run_async(...)`, which yields a stream of `Event` objects:
- `event.get_function_calls()`: the model (`event.author`) asked to call a tool or specialist.
  Printed as `[settlein_root -> locality_guide]`.
- `event.get_function_responses()`: a tool or specialist result being returned. Printed as
  `[locality_guide -> settlein_root] done`.
- `event.is_final_response()` from `settlein_root`: the final merged answer.
- `event.grounding_metadata`: Google Search sources. Because `pg_finder` is wrapped with
  `AgentTool(pg_finder, propagate_grounding_metadata=True)`, ADK copies its search sources onto the
  root's response, and `main.py` prints them under **"Web sources (Google Search)"**. These links are
  Google's grounding redirect URLs, which open the real listing pages (MagicBricks, NoBroker, Justdial, …).

The session is in memory (`InMemoryRunner`), so follow-up questions in the same run keep their
context, and everything is forgotten when the app exits.

## 6. Accuracy rules (enforced by the agents' instructions)

- **Publicly listed:** shown in a web source, not independently confirmed. No PG price or vacancy is
  ever described as verified or currently available.
- **Estimated:** budget calculations, straight-line distances, assumed default values.
- **Not listed / unavailable:** the information could not be found.
- Rent and facilities are reported only when a search result states them. Otherwise the answer says "Not listed".
- Distances are **straight-line**, not road distance or travel time.
- OpenStreetMap coverage may be incomplete.
- Specialists and the root are told never to add facts that no tool returned.

## 7. Limitations, rate limits and failure handling

**Data limitations**
- PG data comes from whatever public pages Google Search returns. Listings can be old, rents can change,
  and nothing confirms availability. Always call or visit before paying.
- OSM is community-mapped. Coverage around Mathikere is good for hospitals, pharmacies and bus stops,
  but small shops and PGs may be missing. Nominatim may also match a different place with a similar
  name (e.g. "Mars" matches "Mars Mount" in Bengaluru), so the resolved address is always shown for
  the user to check.
- Distances are straight-line, so real road distance and travel time will be longer.

**External service etiquette**
- Nominatim: a descriptive `User-Agent`, and at most 1 request/second, enforced with a lock and a timestamp.
- Overpass: a `User-Agent`, and one request at a time (ADK runs parallel tool calls in a thread pool, so
  a lock serialises them). On a 5xx error or timeout it tries one mirror. After a full outage, it fails
  fast for 60 s instead of making the user wait again.
- No scraping: PG data comes only through Gemini's Google Search grounding.

**Failure handling**

| Failure | Behaviour |
|---|---|
| Missing API key | `main.py` exits with a clear message before starting |
| Invalid API key | `Gemini API error 400: API key not valid...`, and the chat continues |
| Gemini 429 (rate limit/quota) or 503 (overloaded) | Retried automatically up to 4 attempts with backoff. Then a friendly message, and the chat continues. |
| Overpass/Nominatim timeout, 5xx, network down | Tool returns `status: error` with the reason. The agent tells the user and still reports results from the tools that did work. |
| Overpass/Nominatim 429 | `status: error` "rate limit hit, try again in a minute" |
| Unknown place name | `status: not_found` |
| Nothing found in radius | `status: no_results` |
| Unsupported category / radius out of range | `status: error` with valid options |
| Negative budget value | `status: error`. The budget planner asks for a corrected value. |
| A specialist's own model call fails (quota, overload) | `on_model_error_callback` turns it into an "X is unavailable" tool result, so the root still answers using the other specialists |
| Any other unexpected error | Caught per message. The chat loop stays alive. |

**Gemini model choice (tested 1 Dec 2026 on free-tier AI Studio keys)**
- `gemini-2.5-flash` now returns `404 ... no longer available` for new keys, so it is not used.
- `gemini-3.1-flash-lite` and `gemini-3.5-flash-lite` answered plain requests. The larger Flash
  models (`gemini-3.5`–`3.8-flash`) were returning `503 high demand` during testing. The default is
  `gemini-3.1-flash-lite`. Change `GEMINI_MODEL` to use another model.
- **Google Search grounding (needed by `pg_finder`) returned `429 RESOURCE_EXHAUSTED` on every current
  model with the free-tier key, while plain calls worked.** The free tier appears to have no grounding
  quota. To demo PG search, use a key whose project has billing enabled. Without it, `pg_finder`
  reports "unavailable" (via `on_model_error_callback`) and the other specialists keep working.
- Free-tier request limits are low (e.g. 5 requests/minute was observed for one model). One
  multi-agent turn makes about 4–8 model calls (root plan → specialist(s) → tool → specialist answer →
  root merge), so asking several questions quickly can hit the limit. The app retries with backoff and
  then reports the problem clearly.

**Other**
- Session memory is lost when the app exits.
- The app is designed for MSRIT. Only the coordinate constant ties it to this campus.

## 8. Testing

### How to test

Tools alone (no LLM needed):
```bash
python -c "from tools import *; print(find_nearby_places('hospital', 2000))"
python -c "from tools import *; print(distance_from_college('Sanjaynagar'))"
python -c "from tools import *; print(estimate_monthly_budget(8500, 4000, 1000, 1500, 16000))"
python -c "from tools import *; print(estimate_monthly_budget(-1, 4000, 1000, 1500, 16000))"
python -c "from tools import *; print(distance_from_college('Xyzzyqwe Nagar'))"
```

Full app: `python main.py` or `adk web .`, then try the demo prompts:
1. `Find PGs for boys under Rs 9,000 near MSRIT with food included.` → pg_finder
2. `Which hospitals, pharmacies and grocery stores are within 1.5 km of campus? And the nearest metro?` → locality_guide
3. `How far is Sanjaynagar from MSRIT, and is a Rs 8,500 PG there plus Rs 4,000 food and Rs 1,000 transport OK on Rs 16,000?` → locality_guide + budget_planner
4. `Find PGs under 10k, tell me how far each area is, and plan my budget for Rs 18,000.` → all three
5. Edge cases: `My rent is -5000 and allowance 15000, is that ok?`, `How far is Xyzzyqwe Nagar?`, `hi`

### Results actually observed (1 Dec 2026)

**Tools, called directly: all passed**
- `find_nearby_places('hospital', 2000)` → 32 places, nearest: Subbaiah Hospital 0.44 km, M S Ramaiah Hospital 0.44 km.
- `find_nearby_places('metro', 3000)` → Yeshwantpur 1.82 km, Sandal Soap Factory 2.15 km, Goraguntepalya 2.6 km.
- `find_nearby_places('pharmacy', 1000, near='Sanjaynagar')` → ok, 2 results.
- `find_nearby_places('hostel', 100)` → `no_results`. `'spaceport'` → unsupported category error. `radius_m=99999` → range error.
- `distance_from_college('Sanjaynagar')` → 1.27–1.5 km. Nominatim's best match varied between runs, which is why the resolved address is shown.
- `distance_from_college('Xyzzyqwe Nagar')` → `not_found`. `''` → error.
- `estimate_monthly_budget(8500, 4000, 1000, 1500, 16000)` → total 15000, surplus 1000, affordable, rent 56.7%.
- Negative rent → `rent must be a non-negative number.` All zeros → no division-by-zero.
- Network failure (simulated with a dead proxy) → `Could not reach Nominatim: ProxyError` / Overpass unavailable, then fail-fast on the next call.

**Full agent runs**
- Greeting `hi` → root answered directly and called **no** specialist. ✅
- Scenario 1 (PG search) with the first key on `gemini-2.5-flash` → `settlein_root -> pg_finder`, 6 listings with
  "Publicly listed" labels and Google Search source links. ✅ With the second key, grounding
  returned 429 on every model, so pg_finder reported "unavailable" and the root said so honestly (no fabricated listings). ⚠️
- Scenario 2 (locality) → root called `locality_guide`. In one run Overpass returned pharmacies (10 with OSM links)
  and failed for the other categories, and the answer reported both honestly. In another run, Gemini returned 503
  and the root said the service was unavailable. ⚠️ (Overpass and Gemini were both degraded during testing.)
- Scenario 3 (distance + budget) via `adk web` → root called **locality_guide and budget_planner in parallel**.
  Answer: ~1.5 km straight-line, total Rs 15,000 (stating the assumed Rs 1,500 "other"), surplus Rs 1,000, affordable. ✅
  That run also showed the model inventing an OSM link. Fixed by returning the real `osm_link` from
  `distance_from_college` and forbidding invented links in the instructions.
- Scenario 4 (combined) via `adk web` → root called **pg_finder, locality_guide and budget_planner in parallel**
  and merged them: Mathikere 0.76 km, Malleshwaram 3.19 km (OSM links identical to direct tool output),
  budget total Rs 15,500 / surplus Rs 2,500 with defaults stated, and PG search reported as unavailable (grounding quota). ✅/⚠️
- Invalid place (`Xyzzyqwe Nagar`) via `adk web` → "couldn't find ... in Bengaluru". ✅
- Negative rent (`-5000`) via `adk web` → **first run failed**: the root dropped the minus sign when delegating, and
  the user got a normal budget. Fixed by instructing the root to copy numbers exactly. Re-run: the
  request reached budget_planner unchanged, and the user was asked for a corrected positive rent. ✅
- Terminal runner regression (`rent 7000, food 3000, transport 800, other 1200 on 12000`) → total 12,000, surplus 0, affordable. ✅
- Missing API key → `Missing API key. Copy .env.example to .env and set GEMINI_API_KEY.` (exit 1) ✅
- Invalid API key → `Gemini API error 400: API key not valid.` and the chat continued ✅
- Gemini 503/429 → retried, then a friendly message and the chat continued ✅

**Outages seen during testing:** public Overpass servers (`overpass-api.de` and mirrors) returned
502/504 or timed out for long periods, and Gemini models returned 503 "high demand" for several minutes at a time.
These are external, and the app handled them without crashing.

## 9. Interview cheat-sheet

- **Why multi-agent?** Three different data sources with different trust levels (web search, map data,
  arithmetic), plus a model-side constraint on the built-in search tool. Each specialist has a short,
  focused prompt. The root does the reasoning about *which* specialists to use and *how* to combine them.
- **Agent fields:** `name`, `model`, `description` (used for routing), `instruction` (system prompt), `tools`.
- **Tool schema:** built automatically from the Python signature and docstring.
- **Delegation:** `AgentTool` = call and return (aggregation), `sub_agents` = hand-over (routing).
- **Events:** `function_call` → `function_response` → final response. The trace printed by `main.py` shows this.
- **Hallucination controls:** grounding, plus tools that return `status` fields, plus prompt rules
  ("Not listed", labels, no invented facts), plus deterministic arithmetic.
