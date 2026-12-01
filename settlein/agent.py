"""Entry point for `adk web` / `adk run`, which expect <app>/agent.py with root_agent.

The agents themselves live in ../agents.py; run `adk web .` from the project folder.
"""

from agents import root_agent  # noqa: F401
