"""SettleIn terminal chat: runs the root agent with ADK's InMemoryRunner."""

import asyncio
import logging
import os
import sys
import warnings

from dotenv import load_dotenv

load_dotenv()  # must run before agents.py reads GEMINI_MODEL
warnings.filterwarnings("ignore", message=r"\[EXPERIMENTAL\]")  # ADK-internal notice
logging.getLogger("google_adk").setLevel(logging.CRITICAL)  # errors are reported by our own handler

from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import errors, types  # noqa: E402

from agents import MODEL, root_agent  # noqa: E402

APP_NAME, USER_ID = "settlein", "student"


async def ask(runner: InMemoryRunner, session_id: str, text: str) -> str:
    """Send one user message and print the agent/tool trace as events arrive."""
    message = types.Content(role="user", parts=[types.Part(text=text)])
    answer, sources = "", {}
    async for event in runner.run_async(user_id=USER_ID, session_id=session_id, new_message=message):
        for call in event.get_function_calls():
            print(f"  [{event.author} -> {call.name}]")
        for resp in event.get_function_responses():
            print(f"  [{resp.name} -> {event.author}] done")
        if event.is_final_response() and event.author == root_agent.name and event.content:
            answer = "".join(p.text or "" for p in event.content.parts if not p.thought)
        # Google Search grounding sources (only present when pg_finder searched the web).
        if event.grounding_metadata and event.grounding_metadata.grounding_chunks:
            for chunk in event.grounding_metadata.grounding_chunks:
                if chunk.web and chunk.web.uri:
                    sources[chunk.web.uri] = chunk.web.title or "source"
    answer = answer or "(No answer was produced. Please try rephrasing.)"
    if sources:
        answer += "\n\nWeb sources (Google Search):\n" + "\n".join(f"- {t}: {u}" for u, t in sources.items())
    return answer


async def main() -> None:
    if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
        sys.exit("Missing API key. Copy .env.example to .env and set GEMINI_API_KEY.")

    runner = InMemoryRunner(agent=root_agent, app_name=APP_NAME)
    session = await runner.session_service.create_session(app_name=APP_NAME, user_id=USER_ID)
    print(f"SettleIn - MSRIT relocation assistant (model: {MODEL}). Type 'exit' to quit.\n")

    while True:
        try:
            text = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"exit", "quit"}:
            break
        if not text:
            continue
        try:
            print(f"\nSettleIn: {await ask(runner, session.id, text)}\n")
        except errors.APIError as e:
            hint = " (rate limit or quota reached; wait a minute and retry)" if e.code == 429 else ""
            print(f"\nSettleIn: Gemini API error {e.code}{hint}: {e.message}\n")
        except Exception as e:  # keep the chat alive on network or unexpected errors
            print(f"\nSettleIn: Something went wrong ({e.__class__.__name__}: {e}). Please try again.\n")
    print("Bye! All the best at MSRIT.")


if __name__ == "__main__":
    asyncio.run(main())
