"""대화 세션 저장소 — 멀티턴(1.1.0).

**세션 영속 필드만** 보관한다. 요청 한정 필드(current_posting/level/step/tools_called/trace)는
`run_agent`가 매 요청 초기화하므로 여기 두지 않는다 (설계서 §9-2 State 수명 분류).

보관 주체는 이 모듈(서버 측)이고, 호출자는 `session_id`만 들고 다닌다.
CLI(chat.py)와 향후 HTTP API가 같은 저장소를 쓴다 — API를 붙일 때 run_agent를 건드리지 않기 위함.
프로토타입이라 메모리 dict이며 프로세스 재시작 시 소멸한다 (Redis 등으로 교체 시 이 파일만 바뀜).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Optional

from schemas import Posting, UserProfile


@dataclass
class Session:
    """대화 1건의 영속 상태."""

    session_id: str
    profile: Optional[UserProfile] = None
    messages: list = field(default_factory=list)          # 대본(누적)
    posting_registry: dict[int, Posting] = field(default_factory=dict)  # #번호 → 공고
    next_ref: int = 1                                     # 다음 부여할 번호

    def registry_lines(self, limit: int = 10) -> list[str]:
        """최근 등록된 공고를 '#N 회사 | 제목' 형태로 (디버그·상태조회용)."""
        items = sorted(self.posting_registry.items())[-limit:]
        return [f"#{n} {p.company} | {str(p.title)[:40]}" for n, p in items]


_STORE: dict[str, Session] = {}


def create_session(profile: UserProfile | None = None) -> Session:
    s = Session(session_id=uuid.uuid4().hex[:8], profile=profile)
    _STORE[s.session_id] = s
    return s


def get_session(session_id: str) -> Session | None:
    return _STORE.get(session_id)


def get_or_create(session_id: str | None = None, profile: UserProfile | None = None) -> Session:
    """session_id가 있고 살아있으면 그 세션, 아니면 새로 만든다."""
    if session_id:
        s = _STORE.get(session_id)
        if s is not None:
            return s
    return create_session(profile)


def drop_session(session_id: str) -> bool:
    return _STORE.pop(session_id, None) is not None


def all_sessions() -> list[str]:
    return list(_STORE)
