# Plan: SettleIn — a multi-agent relocation assistant for new MSRIT students (Google ADK)

## Context
A fourth-year student wants a small, interview-defensible Google ADK project that shows real multi-agent orchestration. It should be useful in practice, not a generic chatbot. Target folder: `/Users/abhisheklgowda/Desktop/genai/multiagent_orchestration/` (exists, contains only an empty README.md). The installed `google-adk` is **0.1.0** (very outdated), so the build uses a fresh venv with the current 1.x release. Python is 3.10.13.

## Idea evaluation (short)
| Idea | Real problem | Real data available | Distinct agents justified | Verdict |
|---|---|---|---|---|
| Relocation assistant (PG + neighbourhood + budget) | Yes. Every outstation fresher has this problem in the first 2 weeks | Partly: OSM for places/distances (free, no key), Google Search grounding for PG listings with real links, arithmetic for budget | Yes: three different data sources and skills | **Chosen** |
| Exam/timetable planner | Yes | Needs private college data | Weak, mostly one agent | Rejected |
| Scholarship/internship finder | Yes | Search only | 1–2 agents at most | Rejected (too thin) |
| Course-notes RAG tutor | Yes | Needs RAG/vector DB | Not multi-agent by nature | Rejected (user wants no RAG) |

Why the relocation idea wins: each specialist uses a **different kind of tool** (web search, map API, deterministic calculator). That gives a clear answer to "why not one agent?" without inventing agents.

---

1. **Project name:** SettleIn (MSRIT Student Relocation Assistant)

2. **Problem statement:** Students joining MSRIT from other cities must find a PG they can afford, near campus, with essentials (hospital, groceries, food, bus/metro) nearby, and must plan a monthly budget. Today they jump between NoBroker/Justdial/Google Maps, WhatsApp groups and guesswork.

3. **Target audience:** Incoming first-years, lateral-entry and PG students, and their parents, at MSRIT (Mathikere / MSR Nagar, Bengaluru). The college coordinates are a single constant, so it works for any campus.

4. **Proposed solution:** A terminal chat app. The student asks in plain English, e.g. "PGs under ₹10k near MSRIT, how far are they, what hospitals are close, and will ₹18k/month be enough?" A root agent calls the right specialists, and they call real tools. The root then merges everything into one answer, with **source links** and every number labelled *Verified (from source) / Estimated / Not available*.

5. **Why Agentic AI / multiple agents:**
   - The three sub-tasks need different tools and different "honesty rules" (search snippets vs map data vs maths). Separate agents keep each prompt short and focused.
   - A Gemini constraint: the built-in `google_search` tool works best alone in its own agent. Mixing it with custom functions in one agent has caused 400 errors on some models. That is a real technical reason for a separate agent.
   - The root must *decide* which specialists a request needs (0, 1, 2 or 3) and in what order, e.g. find PGs first, then measure their distance. This is the agentic part, not a fixed pipeline.

6. **Agent architecture** (all `google.adk.agents.Agent`, all in `agents.py`, one shared `MODEL` constant read from `.env`):
   - **`settlein_root`** (orchestrator). Understands the request, calls the specialists it needs, and combines their answers into one final reply. It never states facts that no specialist returned. Specialists are attached with `tools=[AgentTool(pg_finder), AgentTool(locality_guide), AgentTool(budget_planner)]`.
     - *Why AgentTool and not `sub_agents`:* with `sub_agents`, ADK *transfers* the conversation and the sub-agent answers the user directly, so the root cannot combine results. With `AgentTool`, the specialist's answer comes back to the root as a tool result, so the root can call several and merge them, which the brief asks for. I can explain both mechanisms in an interview. (Fallback if you prefer: use `sub_agents=[...]` for pure transfer-based routing. That is a one-line change.)
   - **`pg_finder`**. Finds real PG/hostel listings near MSRIT and returns name, area, rent (only if shown), facilities, and source URL. Tool: ADK built-in `google_search` (Gemini grounding). Prompt rule: "If rent or facilities are not in the search result, write *Not listed*. Never guess."
   - **`locality_guide`**. Finds essentials near campus or near a given area, and computes distance from MSRIT. Tools: `find_nearby_places`, `distance_from_college`.
   - **`budget_planner`**. Turns rent, food, transport and other numbers into a monthly plan and checks it against the student's allowance. Tool: `estimate_monthly_budget`. The LLM never does the arithmetic itself. If inputs are missing it asks for them or uses clearly labelled defaults.

7. **Tool definitions** (`tools.py`, plain functions with type hints and docstrings. ADK builds the tool schema from the signature and docstring, which is how the model knows when to call them):
   - `find_nearby_places(category: str, radius_m: int = 1500, near_lat: float | None = None, near_lon: float | None = None) -> dict`. Maps friendly categories (hospital, pharmacy, grocery, restaurant, cafe, atm, bus_stop, metro, hostel) to OSM tags and runs one Overpass API query (`requests.post`). Returns up to 10 `{name, distance_km, lat, lon, osm_link}` sorted by distance. Returns `{"status": "no_results"}` or `{"status": "error", "message": ...}` explicitly.
   - `distance_from_college(place: str) -> dict`. Geocodes "place, Bengaluru" with Nominatim (custom User-Agent, 1 req/s policy). Returns straight-line km via haversine and the resolved address. If the place isn't found, it says so.
   - `estimate_monthly_budget(rent: int, food: int, transport: int, other: int, monthly_allowance: int) -> dict`. Pure arithmetic. Returns total, surplus/deficit, % share per category, and an `affordable` flag. Validates non-negative inputs.
   - `_haversine_km(...)`. Small private helper, not exposed as a tool.
   - Built-in: `google_search` from `google.adk.tools`.

8. **Orchestration flow** (example request: "PGs under 10k near MSRIT, how far are they, and is ₹18k enough?")
   ```
   user ─► main.py (InMemoryRunner) ─► settlein_root (Gemini decides)
            ├─► AgentTool(pg_finder) ─► google_search ─► listings + URLs ─┐
            ├─► AgentTool(locality_guide) ─► distance_from_college(area) ─► Nominatim ─► km ─┤
            ├─► AgentTool(budget_planner) ─► estimate_monthly_budget(...) ─► totals ─┤
            ◄────────────── root merges results, labels Verified/Estimated/N.A. ◄───────┘
   ```
   `main.py` prints each event's `function_call` names live (e.g. `[root → pg_finder]`, `[locality_guide → distance_from_college]`), so the interviewer *sees* the delegation and tool calls happen.

9. **Data sources (checked):**
   - **Google Search grounding** (built-in ADK tool, uses the same Gemini API key). Returns real web results such as NoBroker, Housing.com, Justdial and Google listings, with URLs. *Limitation:* rent and facilities exist only when a listing page shows them, and listings can be outdated.
   - **OpenStreetMap Overpass API** (`overpass-api.de`, free, no key). Rate-limited per IP (HTTP 429), and the wiki suggests about 10k queries/day. Fine for a demo. *Limitation:* OSM coverage around Mathikere is good for hospitals, banks and bus stops, but weaker for small PGs. That is why PG search uses web search.
   - **Nominatim** (free, no key). Policy: at most 1 request/second and a real User-Agent.
   - No source exposes live PG availability or verified prices. The app says so instead of inventing them.
   - MSRIT coordinates will be confirmed with Nominatim at build time and stored as one constant.

10. **Project structure:**
    ```
    multiagent_orchestration/
    ├── agents.py        # 4 agent definitions
    ├── tools.py         # 3 tool functions + haversine helper
    ├── main.py          # terminal chat loop + event trace
    ├── requirements.txt # google-adk, requests, python-dotenv
    ├── .env.example     # GOOGLE_API_KEY, GOOGLE_GENAI_USE_VERTEXAI=FALSE, GEMINI_MODEL
    └── README.md        # setup, architecture, demo, limitations, interview Q&A
    ```

11. **Tech stack:** Python 3.10+, `google-adk` (latest 1.x, pinned after install), Gemini via an AI Studio API key, `requests`, `python-dotenv`. Nothing else.

12. **Complexity:** 6 files, of which 3 are Python. Estimated size: about 70 lines in `tools.py`, 60 in `agents.py` (mostly prompts) and 40 in `main.py`, so **about 170 lines of Python**.

13. **Demo scenarios:**
    1. "I just got into MSRIT. Find PGs for boys under ₹9,000 near the college with food included." → pg_finder only.
    2. "Which hospitals and pharmacies are within 2 km of campus? And the nearest metro?" → locality_guide (Overpass ×2–3 calls).
    3. "How far is Sanjaynagar from MSRIT, and is a ₹8,500 PG there plus ₹4k food and ₹1k transport OK on ₹16k?" → locality_guide + budget_planner, then merged.
    4. Full combo: "Find PGs under 10k, tell me how far each area is, and plan my budget for ₹18k." → all three specialists, chained (PG areas feed into the distance lookups).
    Edge demo: "Find a PG on Mars". The tool returns no_results and the agent says so honestly.

14. **Interview talking points:** agent definition fields (name, model, description, instruction, tools); how ADK turns a Python function's signature and docstring into a function-calling schema; `description` is what the root reads to choose a specialist; AgentTool vs `sub_agents` transfer; Runner/Session/event loop (`InMemoryRunner`, `run_async`, events with `function_call`/`function_response`); how results flow back (a specialist's final text becomes the root's tool result); grounding plus prompt rules plus structured `status` fields to prevent hallucination; why built-in search is isolated in its own agent; external API etiquette (rate limits, User-Agent).

15. **Limitations:** PG prices and availability are only as good as public listings, with no live booking or verification. Distances are straight-line, not road or commute time (the README states this; a routing API could be added later). OSM data can be incomplete. Results depend on Overpass/Nominatim uptime and rate limits. Budget defaults are estimates the user should override. Session memory is in-memory only, so it is lost on exit. Coverage is tuned for MSRIT, but only the college-coordinates constant changes for another campus.

## Implementation steps (after approval)
1. Create a venv in the project folder and `pip install -U google-adk requests python-dotenv`. Pin the exact versions in requirements.txt.
2. Confirm the current Gemini model: list models with the API key and pick the current stable Flash model (2.5-flash is deprecated or shut down per Google's deprecation notices). Set it via `GEMINI_MODEL` in `.env`.
3. Check the current ADK import paths against the installed version: `google.adk.agents.Agent`, `google.adk.tools.google_search`, `google.adk.tools.agent_tool.AgentTool`, `google.adk.runners.InMemoryRunner`.
4. Write tools.py, then agents.py, then main.py, then the README (setup, architecture diagram, demo prompts, limitations, interview Q&A).

## Verification
- Run each tool directly (`python -c "from tools import *; print(find_nearby_places('hospital'))"`) and check the real names against OpenStreetMap.
- Run `python main.py` with all 4 demo scenarios plus the "Mars" edge case. Confirm the printed trace shows the expected agent and tool calls, and that answers contain source links and Verified/Estimated labels.
- Test failure paths: an invalid place name, a negative budget input, and missing API keys (clear error message).
- Report actual outputs only. If something (e.g. a 429 from Overpass) fails during testing, document it.
