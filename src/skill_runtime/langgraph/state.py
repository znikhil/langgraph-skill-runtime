from __future__ import annotations

from langgraph.graph import MessagesState


class SkillAgentState(MessagesState, total=False):
    """Conversation state. ``active_skills`` is checkpointed per thread, oldest first."""

    active_skills: list[str]
