SettleIn — MSRIT Student Relocation Assistant
Project goal
Build a small, practical, terminal-based multi-agent application for students relocating to MS Ramaiah Institute of Technology (MSRIT), Bengaluru.

A student should be able to ask natural-language questions about:
- PG/hostel listings and publicly listed rents near MSRIT
- Nearby essentials such as hospitals, pharmacies, grocery stores, restaurants, bus stops and metro stations
- A simple monthly student budget and whether it fits an allowance
The application must use real Google ADK multi-agent orchestration, not a hand-written imitation of agents.
Non-negotiable design priorities
1. Keep the implementation extremely small, readable and easy for a fourth-year engineering student to explain line by line.
2. Prefer approximately three Python files: agents.py, tools.py, and main.py.
3. Define the root agent and specialist agents together in agents.py.
4. Put plain Python tool functions together in tools.py.
5. Put the terminal chat loop and ADK runner in main.py.
6. Avoid unnecessary frameworks, abstractions, classes, databases, frontend code, Docker, RAG, vector stores, authentication and deployment infrastructure.
7. Do not add an agent unless it has a distinct responsibility and a real reason to exist.
8. Use current, compatible Google ADK APIs. Verify imports and signatures against the installed SDK rather than relying on outdated examples.
9. Keep dependencies minimal and pin tested versions in requirements.txt.
10. Keep secrets out of source control. Read API keys and model configuration from environment variables; provide .env.example, never a real .env containing credentials.
Agent architecture
Use one root/orchestrator agent and three specialists:
- settlein_root: understands the request, chooses which specialists are needed, invokes them, and combines their findings into one response.
- pg_finder: searches for publicly available PG/hostel listings and returns names, areas, rent only when stated by a source, facilities only when stated, and source URLs.
- locality_guide: finds nearby essential places using OpenStreetMap data and reports approximate straight-line distances.
- budget_planner: calculates monthly expenses using a deterministic Python function rather than asking the language model to do arithmetic.
Use Google ADK's Agent/`LlmAgent` and AgentTool APIs where appropriate. The root should receive specialist results so it can combine them. Explain in the README why AgentTool is used instead of transfer-style sub_agents for this design. Do not claim that one approach is universally better.
Tools and data sources
Keep tool functions straightforward, typed, documented and small.

Expected tools:
- find_nearby_places(...): query the OpenStreetMap Overpass API for a supported category and radius; return a small list of names, coordinates, approximate distances and OSM links.
- distance_from_college(...): geocode a place with Nominatim and calculate straight-line distance using a small Haversine helper.
- estimate_monthly_budget(...): validate non-negative inputs and calculate total expenses, surplus/deficit, category shares and affordability.
Use ADK's built-in Google Search grounding for PG discovery if supported by the chosen Gemini model and SDK version. Keep Google Search in its own specialist agent if required by SDK/model tool compatibility.

Respect external service policies:
- Use a meaningful User-Agent for Nominatim and no more than one request per second.
- Handle HTTP errors, timeouts, rate limits and empty results explicitly.
- Do not scrape sites in ways that violate their terms or access controls.
- Do not fabricate listings, rents, facilities, addresses, distances or availability.
Accuracy and response rules
Clearly distinguish:
- Publicly listed: information shown in a source, not independently confirmed.
- Estimated: calculations, approximate distances or assumptions.
- Not listed / unavailable: information that could not be found.
Never describe a PG price or vacancy as verified/live unless the source actually verifies it. Do not imply that an online listing is still available. State that OpenStreetMap coverage may be incomplete and that the initial distance calculation is straight-line, not road distance or travel time.

For budget calculations, use the Python tool for arithmetic. If required values are missing, ask the user for them or state any defaults clearly.
Implementation workflow
1. Inspect the existing project directory before changing files. Preserve useful existing work.
2. Create/use a project virtual environment.
3. Install a current compatible Google ADK release, requests, and python-dotenv only if needed.
4. Verify the configured Gemini model is currently available; do not hardcode a deprecated model name.
5. Implement and test tools.py independently.
6. Implement the agents in agents.py.
7. Implement the terminal runner in main.py.
8. Add requirements.txt, .env.example, and a useful README.md.
9. Run the application and test the demo scenarios and failure cases.
10. Report exactly what was tested and what failed. Never claim a test passed unless it was actually run successfully.
Required demo scenarios
- Find boys' PG listings under a stated budget near MSRIT.
- Find hospitals, pharmacies and grocery stores within a radius of campus.
- Estimate whether a stated rent, food and transport budget fits a monthly allowance.
- Handle a combined request that requires more than one specialist.
- Handle no-results, invalid place names, negative budget values, missing API keys, network failures and rate limits gracefully.
Interview-readiness
The README must explain in plain language:
- What each agent does and why it exists
- Each agent's model, instruction, tools and delegation relationship
- How the root chooses and invokes specialists
- How ADK exposes Python function signatures/docstrings as tool schemas
- How tool calls and responses appear in ADK events
- Why deterministic arithmetic is implemented as a Python tool
- The difference between AgentTool invocation and transfer-style sub_agents
- Data-source limitations, rate limits and failure handling
Keep comments useful and sparse. Prefer simple code over clever code. Do not add features merely to make the project look more advanced.
Working style
Before implementation, briefly inspect the repository and state the planned files. Then implement the approved SettleIn plan without expanding scope. If a technical issue forces a design change, explain the reason and choose the simplest working alternative. Do not silently add architecture or dependencies.