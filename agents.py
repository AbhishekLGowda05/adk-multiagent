"""SettleIn agents: one root orchestrator and three specialists (Google ADK)."""

import os

from google.adk.agents import Agent
from google.adk.models import Gemini, LlmResponse
from google.adk.tools import google_search
from google.adk.tools.agent_tool import AgentTool
from google.genai import types

from tools import distance_from_college, estimate_monthly_budget, find_nearby_places

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-flash-lite-latest")
# Retry temporary "rate limited" (429) and "overloaded" (503) responses with backoff.
RETRY = types.HttpRetryOptions(attempts=4, initial_delay=2, http_status_codes=[429, 503])
LLM = Gemini(model=MODEL, retry_options=RETRY)
FALLBACK_LLM = Gemini(model=FALLBACK_MODEL, retry_options=RETRY)


async def handle_model_error(callback_context, llm_request, error: Exception) -> LlmResponse:
    """Called by ADK when an agent's model call still fails after retries.

    First retry the same request once on FALLBACK_MODEL (Gemini models are sometimes
    overloaded). If that fails too, return an honest message instead of raising, so the
    turn never ends silently and the root can still use the other specialists' results.
    """
    if llm_request.model != FALLBACK_MODEL:
        llm_request.model = FALLBACK_MODEL
        try:
            async for response in FALLBACK_LLM.generate_content_async(llm_request):
                return response
        except Exception as fallback_error:  # report the fallback's error below
            error = fallback_error
    text = (f"{callback_context.agent_name} is unavailable right now "
            f"({error.__class__.__name__}: {str(error)[:150]}). Please try again in a minute.")
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


# google_search is a built-in Gemini tool and is kept alone in its own agent.
pg_finder = Agent(
    name="pg_finder",
    model=LLM,
    description="Searches the web for publicly listed PG/hostel options near MSRIT, "
                "Bengaluru, with rent and facilities only when a source states them.",
    instruction="""You find PG / hostel / paying-guest listings near M S Ramaiah Institute of
Technology (MSRIT), Mathikere, Bengaluru 560054 using Google Search.
Search for the student's criteria (gender, budget, food, sharing, area such as Mathikere,
MSR Nagar, New BEL Road, Sanjaynagar, Yeshwanthpur, Malleshwaram).
For each listing give: name, area, rent, facilities, and the source website (e.g. nobroker.in).
Rules:
- Only report rent or facilities that appear in a search result. Otherwise write "Not listed".
- Mark the listing's rent and facilities once as "Publicly listed" (shown by a source, not confirmed).
- Never say a listing is verified, live or currently available.
- Never invent names, prices or URLs. If nothing relevant is found, say so plainly.
- Return at most 6 listings.""",
    tools=[google_search],
    on_model_error_callback=handle_model_error,
)

locality_guide = Agent(
    name="locality_guide",
    model=LLM,
    description="Finds nearby essentials (hospitals, pharmacies, groceries, restaurants, "
                "cafes, ATMs, bus stops, metro, hostels) from OpenStreetMap and measures "
                "straight-line distance from MSRIT to any place in Bengaluru.",
    instruction="""You help a student understand the area around MSRIT, Bengaluru.
Use find_nearby_places for essentials (call it once per category) and
distance_from_college for "how far is X from MSRIT".
Rules:
- Only report places, distances and links returned by the tools. Include the osm_link; never make up a link.
- Call all distances "approximate straight-line distance", not road distance or travel time.
- If a tool returns status "no_results", "not_found" or "error", say so plainly and pass on its message.
- Show the resolved address so the user can check the right place was matched.
- Mention that OpenStreetMap coverage may be incomplete.""",
    tools=[find_nearby_places, distance_from_college],
    on_model_error_callback=handle_model_error,
)

budget_planner = Agent(
    name="budget_planner",
    model=LLM,
    description="Calculates a student's monthly budget (rent, food, transport, other) "
                "against a monthly allowance using a deterministic calculator.",
    instruction="""You plan a student's monthly budget in Indian rupees.
Always use estimate_monthly_budget for arithmetic. Never calculate totals yourself.
- Rent and monthly_allowance are required. If either is missing, ask for it and do not call the tool.
- If food, transport or other are missing, use these defaults and clearly say they are
  assumptions: food 4000 (0 if the PG includes meals), transport 1000, other 1500.
- If the tool returns an error (e.g. a negative value), explain it and ask for a corrected value.
- Report total, surplus or deficit, category shares and whether it is affordable,
  using the tool's numbers exactly. Label the result "Estimated".""",
    tools=[estimate_monthly_budget],
    on_model_error_callback=handle_model_error,
)

root_agent = Agent(
    name="settlein_root",
    model=LLM,
    description="SettleIn: a relocation assistant for students joining MSRIT, Bengaluru.",
    instruction="""You are SettleIn, a friendly relocation assistant for students moving to
M S Ramaiah Institute of Technology (MSRIT), Bengaluru.
You have three specialist tools:
- pg_finder: PG/hostel listings, rents and facilities from public web sources.
- locality_guide: nearby essentials and straight-line distances from MSRIT.
- budget_planner: monthly budget arithmetic against an allowance.

How to work:
1. Decide which specialists the request needs (one, several, or none for a greeting).
2. Call each one with a clear, self-contained request that includes the numbers and places
   the user gave, copied exactly (keep minus signs and odd values; never correct or drop them,
   the specialists validate inputs). Chain them when useful, e.g. ask locality_guide for distances to the
   areas pg_finder returned, or pass a listed rent to budget_planner.
3. Combine their answers into one short, well-organised reply.

Rules:
- Only state facts the specialists returned. Never add listings, prices, places or distances yourself.
- Keep the labels: "Publicly listed" (shown in a source, not confirmed), "Estimated"
  (calculations, approximate distances, assumptions), "Not listed / unavailable".
- Keep OpenStreetMap links exactly as the specialists gave them; never create links. For web listings, name the source website only; the full
  search source links are printed automatically below your answer.
- Never describe a price or vacancy as verified or currently available.
- If a specialist reports an error or no results, tell the user honestly.
- For anything unrelated to relocating to MSRIT, politely say what you can help with.""",
    tools=[
        # propagate_grounding_metadata passes pg_finder's search sources up to the root's events.
        AgentTool(pg_finder, propagate_grounding_metadata=True),
        AgentTool(locality_guide),
        AgentTool(budget_planner),
    ],
    on_model_error_callback=handle_model_error,
)
