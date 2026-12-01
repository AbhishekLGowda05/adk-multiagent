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
| `GEMINI_MODEL` | Main model for all agents. Default `gemini-3.5-flash-lite` (see section 9 for why) |
| `GEMINI_FALLBACK_MODEL` | Used automatically when the main model fails after retries (e.g. 503 overloaded). Default `gemini-flash-lite-latest` |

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

## 3. Example prompts

Paste these into `python main.py` or the `adk web` chat box. The "Expected trace" column shows which
specialists the root should call. The model decides at run time, so the order or wording can vary.
Leave about 20–30 seconds between prompts on a free-tier key (see section 9).

### Single specialist

| # | Prompt | Expected trace | What a good answer contains |
|---|---|---|---|
| 1 | `Find PGs for boys under Rs 9,000 near MSRIT with food included.` | `settlein_root -> pg_finder` | Up to 6 listings with name, area, rent and facilities marked **Publicly listed** (or **Not listed**), the source website, and a "Web sources (Google Search)" list. *Needs a key with Google Search grounding quota (section 9).* |
| 2 | `Any girls' PG or hostel in Mathikere or New BEL Road with Wi-Fi and twin sharing?` | `settlein_root -> pg_finder` | Same format. No claim that a bed is available. |
| 3 | `Which hospitals and pharmacies are within 1.5 km of campus?` | `settlein_root -> locality_guide` (which calls `find_nearby_places` twice) | Named places sorted by distance, each with "approximate straight-line distance" and an OSM link, plus a note that OSM may be incomplete. |
| 4 | `Where is the nearest metro station to MSRIT?` | `settlein_root -> locality_guide` | Metro stations within the radius (Yeshwantpur ≈ 1.8 km in testing). |
| 5 | `Find grocery stores within 1 km of Sanjaynagar.` | `settlein_root -> locality_guide` (`find_nearby_places(category="grocery", radius_m=1000, near="Sanjaynagar")`) | Places measured from Sanjaynagar, not from campus. |
| 6 | `How far is Yeshwanthpur metro station from MSRIT?` | `settlein_root -> locality_guide` (`distance_from_college`) | Straight-line km, the resolved address, an OSM link, and a "road distance will be longer" note. |
| 7 | `My rent is 8000, food 3500, transport 1000, other 1500. Is 15000 a month enough?` | `settlein_root -> budget_planner` | Total 14,000, surplus 1,000, affordable, % shares, labelled **Estimated**. |
| 8 | `Can I manage on Rs 10,000 if my PG costs Rs 9,500 with food?` | `settlein_root -> budget_planner` | Food = 0 (meals included), default transport/other **stated as assumptions**, and a deficit shown. |

### Several specialists (the orchestration demo)

| # | Prompt | Expected trace |
|---|---|---|
| 9 | `How far is Sanjaynagar from MSRIT, and is a Rs 8,500 PG there plus Rs 4,000 food and Rs 1,000 transport OK on a Rs 16,000 monthly allowance?` | `locality_guide` + `budget_planner` (ran in parallel in testing) |
| 10 | `Find PGs under Rs 10,000 near MSRIT, tell me how far Mathikere and Malleshwaram are from campus, and plan my budget if rent is 9000 and my allowance is Rs 18,000.` | `pg_finder` + `locality_guide` + `budget_planner` |
| 11 | `Find a boys' PG under 9k near MSRIT, then tell me how far its area is from college and whether it fits Rs 14,000 a month.` | `pg_finder` first, then `locality_guide` and `budget_planner` using the area and rent it returned (chaining) |
| 12 | `I'm shifting next week: which pharmacies and bus stops are near campus, and is Rs 7,000 rent OK on Rs 12,000?` | `locality_guide` + `budget_planner` |

### Follow-ups (same session remembers context)

| # | Prompt (after #9) | Expected behaviour |
|---|---|---|
| 13 | `What if my allowance is only 13,000?` | Root reuses the earlier numbers and calls `budget_planner` again. The new result shows a deficit. |
| 14 | `And what hospitals are close to Sanjaynagar?` | `locality_guide` with `near="Sanjaynagar"`. |

### Edge and failure cases

| # | Prompt | Expected behaviour |
|---|---|---|
| 15 | `hi` | Root answers itself and calls **no** specialist. |
| 16 | `My PG rent is -5000 and my allowance is 15000. Is that ok?` | The tool rejects the negative value, and the user is asked for a corrected rent. |
| 17 | `Is Rs 9000 rent affordable?` | No allowance was given, so budget_planner asks for it instead of guessing. |
| 18 | `How far is Xyzzyqwe Nagar from MSRIT?` | "not found in Bengaluru on OpenStreetMap". Nothing is invented. |
| 19 | `Find a PG on Mars near MSRIT.` | No fabricated listing. Note that Nominatim really does have a "Mars Mount" in Bengaluru, so a *distance* question about "Mars" may match it, and the resolved address shows this. |
| 20 | `List space ports within 2 km of campus.` | Unsupported category, and the reply lists the supported ones. |
| 21 | `Find hostels within 100 m of campus.` | `no_results`, reported honestly. |
| 22 | `What's the capital of France?` | Polite redirect to what SettleIn can help with. |

---

## 4. File-by-file walkthrough

### `tools.py`: the real work (no AI in this file)

Plain Python functions. The agents call them, but they know nothing about agents and can be tested on
their own.

**Constants (top of file)**
- `COLLEGE_LAT, COLLEGE_LON`: MSRIT's coordinates, taken from Nominatim (OSM way 166365464). Every
  distance is measured from here. Change these two numbers to support another campus.
- `USER_AGENT`: a descriptive name sent with every request. Nominatim's usage policy requires one, and
  Overpass rejects some requests that don't have one (an HTTP 406 was seen during testing).
- `OVERPASS_URLS`: the main Overpass server and one mirror. Public servers are often overloaded.
- `NOMINATIM_URL`, `BENGALURU_VIEWBOX`: the geocoder, and a box around Bengaluru so "Sanjaynagar" can't
  match a Sanjaynagar in another city.
- `CATEGORY_TAGS`: maps friendly words the model can use ("grocery") to OpenStreetMap tags
  (`shop=supermarket`, `shop=convenience`, `shop=greengrocer`). Only these keys are accepted.
- `_nominatim_lock`, `_overpass_lock`, `_last_nominatim_call`, `_overpass_down_until`: shared state for
  being polite to free services (explained below).

**`_haversine_km(lat1, lon1, lat2, lon2)`** (private helper)
The haversine formula: the great-circle ("as the crow flies") distance between two points on a sphere
of radius 6371 km. It is why every distance is called *straight-line*. The leading underscore means it
is not given to any agent.

**`_geocode(place)`** (private helper)
Turns a place name into coordinates using Nominatim.
1. Takes `_nominatim_lock`. ADK can run several tool calls at once in a thread pool, and the lock
   makes them queue.
2. Sleeps if the previous Nominatim call was less than 1 second ago (Nominatim's limit is 1 request/second).
3. Searches with `limit=1`, `countrycodes=in` and `bounded=1` inside the Bengaluru viewbox.
4. Returns one of: `{"status": "ok", lat, lon, address, osm_link}`, `{"status": "not_found", ...}` or
   `{"status": "error", message}` (network failure, HTTP 429, or another HTTP error).

**`find_nearby_places(category, radius_m=1500, near="")`** (tool given to `locality_guide`)
1. **Validates input:** it normalises the category (`"Bus Stop"` → `bus_stop`), rejects unknown
   categories (listing the valid ones), and rejects a radius outside 100–5000 m.
2. **Chooses the centre:** MSRIT by default. If `near` is given, it geocodes that place first and
   passes on any `not_found`/`error` unchanged.
3. **Builds an Overpass QL query.** For each tag, it adds `nwr[tag](around:radius,lat,lon);`
   (`nwr` = nodes, ways and relations, because a hospital may be mapped as a point or as a building
   outline). `out center` gives one coordinate even for buildings.
4. **Calls Overpass politely and robustly:** it holds `_overpass_lock` so only one query runs at a
   time. If the last outage was less than 60 s ago, it returns an error immediately instead of making
   the user wait again. Otherwise it tries the main server, then the mirror, on timeout or 5xx errors.
   HTTP 429 and other codes get their own clear messages.
5. **Shapes the result:** it skips unnamed places, computes haversine distance from the centre,
   sorts by distance, and returns the 10 nearest with `name`, `distance_km`, `lat`, `lon` and
   `osm_link`, plus `total_found` and a note that distances are straight-line and OSM may be
   incomplete. If nothing is named, it returns `status: "no_results"`.

**`distance_from_college(place)`** (tool given to `locality_guide`)
It rejects empty input, geocodes the place, then returns `distance_km` from MSRIT, the
`resolved_address` (so the user can see *which* place was matched) and the real `osm_link`. The link
is returned by the tool so the model never has to invent one. That fix came from a test where the
model made up a link.

**`estimate_monthly_budget(rent, food, transport, other, monthly_allowance)`** (tool given to `budget_planner`)
1. Rejects any `None` or negative value, naming the field.
2. `total = rent + food + transport + other`, and `surplus = allowance − total` (negative means a deficit).
3. Works out each category's share of the total as a percentage. If the total is 0, the shares are 0, so it never divides by zero.
4. Returns `total_expenses`, `surplus`, `affordable` (surplus ≥ 0) and `share_percent`.

**Why the docstrings look the way they do:** ADK turns each function into a tool schema. The name
becomes the tool name, the type hints become parameter types, defaults make parameters optional, and
the docstring becomes the description the model reads. Listing the valid categories and the radius
range in the docstring is what lets the model call the tool correctly.

**Every tool returns a `status` field.** This lets the agent tell "the service failed" (`error`)
apart from "it worked but found nothing" (`no_results`/`not_found`), and report each one honestly
instead of guessing.

---

### `agents.py`: who decides what

**Imports**
- `Agent` (an alias of `LlmAgent` in ADK 2.x): an agent that is driven by an LLM.
- `Gemini`, `LlmResponse`: the model wrapper (so retry settings can be attached) and the response type
  used by the error callback.
- `google_search`: Gemini's built-in Google Search grounding tool.
- `AgentTool`: wraps an agent so another agent can call it like a function.
- The three functions from `tools.py`.

**`MODEL`, `FALLBACK_MODEL`, `RETRY`, `LLM`, `FALLBACK_LLM`**
`MODEL` comes from `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), and `FALLBACK_MODEL` from
`GEMINI_FALLBACK_MODEL` (default `gemini-flash-lite-latest`). `RETRY = HttpRetryOptions(attempts=4,
initial_delay=2, http_status_codes=[429, 503])` retries rate-limit (429) and overload (503) responses
with exponential backoff. `LLM` (the main model) is shared by all four agents. `FALLBACK_LLM` is only
used by the error handler.

**`handle_model_error(callback_context, llm_request, error)`**
Attached to **all four agents** as `on_model_error_callback`. ADK calls it when an agent's Gemini call
still fails after the retries, instead of raising the error.
1. It sends the same request once more to `FALLBACK_MODEL`, by setting `llm_request.model` and calling
   `FALLBACK_LLM.generate_content_async`. If that works, its response is used as if nothing had happened.
2. If the fallback fails too, it returns a normal model response: "<agent> is unavailable right now
   (…). Please try again in a minute."

Why it matters: during testing, Gemini models often returned **503 "high demand"** for minutes at a
time. Without the callback on the root, `adk web` showed **no reply at all**: the error only went to
the server log. Now the user always gets an answer. For a specialist, the "unavailable" text becomes
its tool result, so the root still uses the other specialists' results (e.g. PG search fails because
of grounding quota, but distance and budget still answer).

**`pg_finder`**
- `tools=[google_search]`: only the built-in search tool. Built-in Gemini tools such as search
  grounding run on Google's side, and mixing them with custom Python function tools in one agent is
  not supported on some model/SDK combinations. That is a concrete reason for this agent to exist.
- Its `instruction` sets the honesty rules: report rent and facilities only if a result shows them,
  otherwise write "Not listed"; label them "Publicly listed"; never claim availability; never invent
  names, prices or URLs; return at most 6 listings.

**`locality_guide`**
- `tools=[find_nearby_places, distance_from_college]`: plain functions. ADK wraps them as `FunctionTool`s automatically.
- Its instruction says to call `find_nearby_places` once per category, use only tool-returned
  places, distances and links, call distances "approximate straight-line", show the resolved address,
  pass on `no_results`/`not_found`/`error`, and mention that OSM may be incomplete.

**`budget_planner`**
- `tools=[estimate_monthly_budget]`.
- Its instruction says to never do arithmetic itself. Rent and allowance are required (it asks if they
  are missing). Defaults for food (4000, or 0 if meals are included), transport (1000) and other (1500)
  must be stated as assumptions. It explains tool errors such as negative values, and labels the result "Estimated".

**`root_agent` (`settlein_root`)**
- `tools=[AgentTool(pg_finder, propagate_grounding_metadata=True), AgentTool(locality_guide), AgentTool(budget_planner)]`.
  Each specialist appears to the root as a function whose name is the agent's `name` and whose
  description is the agent's `description`. That description is what the root reads to pick a specialist.
- `propagate_grounding_metadata=True` copies pg_finder's Google Search sources onto the root's
  response event, so `main.py` can print the real source links.
- Its instruction is a short procedure: decide which specialists are needed (possibly none); call each
  with a self-contained request that copies the user's numbers **exactly** (this was added after a test
  where the root silently turned "-5000" into "5000"); chain specialists when one's output is
  another's input; then merge everything into one reply. Rules: never add facts no specialist returned,
  keep the Publicly listed / Estimated / Not listed labels, keep OSM links unchanged, never claim
  vacancy, report errors honestly, and redirect off-topic questions.
- The variable must be named `root_agent`, because that is the name `adk web` looks for.

---

### `main.py`: the terminal app

**Startup (top of file)**
1. `load_dotenv()` reads `.env` **before** `agents.py` is imported, because `agents.py` reads
   `GEMINI_MODEL` at import time. That is why the later imports carry `# noqa: E402`.
2. `warnings.filterwarnings(...)` hides an ADK-internal "[EXPERIMENTAL] JSON_SCHEMA_FOR_FUNC_DECL"
   notice that says nothing about the app.
3. `logging.getLogger("google_adk").setLevel(logging.CRITICAL)` stops ADK printing long tracebacks.
   Errors are still caught and shown to the user as one readable line (below).

**`ask(runner, session_id, text)`**: one user turn.
- Wraps the text in `types.Content(role="user", parts=[Part(text=...)])`, the message format Gemini uses.
- Loops over `runner.run_async(...)`, which **yields events** as the agents work:
  - `event.get_function_calls()`: someone asked for a tool or specialist, printed as `[settlein_root -> locality_guide]`.
  - `event.get_function_responses()`: a result came back, printed as `[locality_guide -> settlein_root] done`.
  - `event.is_final_response()` and `event.author == "settlein_root"`: the merged answer. Thought
    parts are skipped.
  - `event.grounding_metadata.grounding_chunks`: Google Search sources (title + URL), collected and
    printed under "Web sources (Google Search)".
- Returns the answer, or a "please rephrase" message if none was produced.

**`main()`**
1. Exits with a clear message if neither `GOOGLE_API_KEY` nor `GEMINI_API_KEY` is set.
2. Creates an `InMemoryRunner(agent=root_agent, app_name="settlein")`, the ADK object that executes
   agents, plus one in-memory **session**. The session holds the conversation history, which is why
   follow-up questions work and why everything is forgotten on exit.
3. The chat loop reads input, stops on `exit`/`quit`/Ctrl+D/Ctrl+C, and skips empty lines.
4. Error handling per message: a `google.genai.errors.APIError` (bad key, 429, 503) prints the code
   and message (with a hint for 429). Any other exception prints one line. In both cases the loop
   continues, so one failure doesn't end the session.

---

### `settlein/agent.py`: the `adk web` entry point

One import: `from agents import root_agent`. ADK's Dev UI (`adk web <folder>`) lists every sub-folder
that contains an `agent.py` exposing `root_agent`, and uses the folder name (`settlein`) as the app
name. Running `adk web .` from the project folder puts the project folder on `sys.path`, so this import
finds the same `agents.py` that `main.py` uses. Both entry points run identical agents. ADK also loads
`.env` by walking up from `settlein/` to the project folder.

`adk web` stores its own chat sessions in `settlein/.adk/`, which is git-ignored.

---

### `requirements.txt`
Three direct dependencies, pinned to the versions that were installed and tested:
`google-adk==2.11.0` (agents, runner, Dev UI; it brings `google-genai` for the Gemini API),
`requests==2.34.2` (HTTP calls to Overpass/Nominatim), and `python-dotenv==1.2.4` (reads `.env`).

### `.env.example`
A template to copy to `.env`: `GEMINI_API_KEY`, `GOOGLE_GENAI_USE_VERTEXAI=FALSE` (use AI Studio, not
Vertex AI) and `GEMINI_MODEL`. The real `.env` is never committed.

### `.gitignore`
Excludes `.env` (secrets), `.venv/`, `__pycache__/`, `.adk/` (Dev UI session database), `.claude/`
(local editor settings) and `.DS_Store`.

### `CLAUDE.md` and `plan.md`
The project brief and the approved design plan that this implementation follows. The plan said
"Verified" for listings; the brief's stricter "Publicly listed" wording was used instead.

---

### How one request flows through the files

Prompt: *"How far is Sanjaynagar, and is Rs 8,500 rent + 4,000 food + 1,000 transport OK on 16,000?"*

1. `main.py` (or `adk web`) sends the message to `root_agent` through the runner.
2. `settlein_root`'s Gemini call returns **two function calls**: `locality_guide(request=...)` and
   `budget_planner(request=...)`.
3. ADK runs each specialist (`AgentTool`):
   - `locality_guide`'s Gemini call returns `distance_from_college(place="Sanjaynagar")`. ADK runs the
     Python function in `tools.py` → Nominatim → haversine → `{distance_km: 1.27, osm_link: ...}`. The
     specialist's model turns that into a sentence.
   - `budget_planner` calls `estimate_monthly_budget(8500, 4000, 1000, 1500, 16000)` (1500 is the stated
     default) → `{total_expenses: 15000, surplus: 1000, affordable: true, ...}`.
4. Each specialist's final text goes back to the root as a **function response**.
5. The root's second Gemini call merges both into one answer with "Estimated" labels.
6. `main.py` prints the trace lines from steps 2 and 4, then the final answer.


## 5. Architecture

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

## 6. Tools (`tools.py`)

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

## 7. Events: how tool calls show up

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

## 8. Accuracy rules (enforced by the agents' instructions)

- **Publicly listed:** shown in a web source, not independently confirmed. No PG price or vacancy is
  ever described as verified or currently available.
- **Estimated:** budget calculations, straight-line distances, assumed default values.
- **Not listed / unavailable:** the information could not be found.
- Rent and facilities are reported only when a search result states them. Otherwise the answer says "Not listed".
- Distances are **straight-line**, not road distance or travel time.
- OpenStreetMap coverage may be incomplete.
- Specialists and the root are told never to add facts that no tool returned.

## 9. Limitations, rate limits and failure handling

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
| Any agent's model call fails after retries (quota, overload, 404) | `handle_model_error` retries once on `GEMINI_FALLBACK_MODEL`. If that also fails, it returns an "X is unavailable, try again in a minute" reply, so `adk web` never shows a silent, empty turn |
| Any other unexpected error | Caught per message. The chat loop stays alive. |

**Gemini model choice (tested 1 Dec 2026 on free-tier AI Studio keys)**
- `gemini-2.5-flash` now returns `404 ... no longer available` for new keys, so it is not used.
- In a 3-request probe at about 21:10 IST: `gemini-3.5-flash-lite` 3/3 ok, `gemini-flash-lite-latest` 3/3 ok,
  `gemini-3.1-flash-lite` 2/3 (one 503), and `gemini-3.5-flash`, `gemini-flash-latest`, `gemini-3.8-flash`
  0/3 (all 503). Hence the defaults are main = `gemini-3.5-flash-lite` and fallback = `gemini-flash-lite-latest`.
  Availability changes over time, so re-check before a demo.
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

## 10. Testing

### How to test

Tools alone (no LLM needed):
```bash
python -c "from tools import *; print(find_nearby_places('hospital', 2000))"
python -c "from tools import *; print(distance_from_college('Sanjaynagar'))"
python -c "from tools import *; print(estimate_monthly_budget(8500, 4000, 1000, 1500, 16000))"
python -c "from tools import *; print(estimate_monthly_budget(-1, 4000, 1000, 1500, 16000))"
python -c "from tools import *; print(distance_from_college('Xyzzyqwe Nagar'))"
```

Full app: `python main.py` or `adk web .`, then use the prompts in **section 3**.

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
- **`adk web` showed no reply to any prompt** (reported by the user, ~21:09): the server log showed
  `503 UNAVAILABLE ... high demand` for `gemini-3.1-flash-lite` on the root's call, and ADK only logs root
  errors. Fixed with the fallback model and an error callback on the root. Verified by forcing failures:
  main model `gemini-2.5-flash` (404) → the fallback answered normally. Main and fallback both invalid →
  the user saw "settlein_root is unavailable right now (…)". Re-tested in `adk web`: "what can you do for
  me" got a full answer, and "find me the best pg for msrit" got "PG search tool is currently unavailable" (grounding quota). ✅
- Terminal runner regression (`rent 7000, food 3000, transport 800, other 1200 on 12000`) → total 12,000, surplus 0, affordable. ✅
- Missing API key → `Missing API key. Copy .env.example to .env and set GEMINI_API_KEY.` (exit 1) ✅
- Invalid API key → `Gemini API error 400: API key not valid.` and the chat continued ✅
- Gemini 503/429 → retried, then a friendly message and the chat continued ✅

**Outages seen during testing:** public Overpass servers (`overpass-api.de` and mirrors) returned
502/504 or timed out for long periods, and Gemini models returned 503 "high demand" for several minutes at a time.
These are external, and the app handled them without crashing.

## 11. Interview cheat-sheet

- **Why multi-agent?** Three different data sources with different trust levels (web search, map data,
  arithmetic), plus a model-side constraint on the built-in search tool. Each specialist has a short,
  focused prompt. The root does the reasoning about *which* specialists to use and *how* to combine them.
- **Agent fields:** `name`, `model`, `description` (used for routing), `instruction` (system prompt), `tools`.
- **Tool schema:** built automatically from the Python signature and docstring.
- **Delegation:** `AgentTool` = call and return (aggregation), `sub_agents` = hand-over (routing).
- **Events:** `function_call` → `function_response` → final response. The trace printed by `main.py` shows this.
- **Hallucination controls:** grounding, plus tools that return `status` fields, plus prompt rules
  ("Not listed", labels, no invented facts), plus deterministic arithmetic.
