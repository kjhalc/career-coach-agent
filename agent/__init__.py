"""agent 패키지 — LangGraph Agent 루프 (D11 = B). 진입점 run_agent.

멀티턴(1.1.0): 세션 영속 상태는 `agent.session`이 보관하고,
`run_agent(query, session=...)`으로 이전 대본·공고 registry를 이어붙인다.
"""
from agent.graph import run_agent
from agent.session import (
    Session,
    all_sessions,
    create_session,
    drop_session,
    get_or_create,
    get_session,
)

__all__ = [
    "run_agent",
    "Session",
    "create_session",
    "get_session",
    "get_or_create",
    "drop_session",
    "all_sessions",
]
