"""HTTP API — 커리어 코치 Agent (1.1.0).

실행: uvicorn api.main:app --reload --port 8000   (Agent_Test 폴더에서)
문서: http://localhost:8000/docs

역할 경계
  · API 계층은 **세션을 찾아 넘기고 결과를 감싸는 일만** 한다.
  · Agent 실행(`run_agent`)과 세션 보관(`agent.session`)은 core 소유 — CLI(chat.py)와 동일한 것을 쓴다.
    그래서 웹을 붙여도 core는 바뀌지 않는다.
"""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException

from agent import create_session, get_session, run_agent
from api.schemas import (
    ChatMeta,
    ChatRequest,
    ChatResponse,
    CreateSessionRequest,
    CreateSessionResponse,
    PostingRef,
    SessionStateResponse,
)
from preprocess import parse_resume, parse_resume_text

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("api")

DEFAULT_RESUME = "sample_data/이력서_이서현_프론트엔드.docx"
RESUME_DIRS = ("sample_data", "sample_data/합성이력서")

app = FastAPI(
    title="커리어 코치 Agent API",
    version="1.1.0",
    description="이력서와 채용공고를 대조해 지원 가능성을 분석하는 멀티턴 Agent.",
)


def _resolve_resume(name: str | None) -> str:
    """이력서 파일명을 서버의 허용된 폴더 안에서만 찾는다.

    경로를 통째로 받지 않는 이유: `../../etc/passwd` 같은 경로 조작을 막기 위해
    **파일명만** 받고 서버가 폴더를 정한다.
    """
    if not name:
        return DEFAULT_RESUME
    safe = os.path.basename(name)          # 디렉터리 성분 제거
    for base in RESUME_DIRS:
        path = os.path.join(base, safe)
        if os.path.exists(path):
            return path
    raise HTTPException(status_code=404, detail=f"이력서를 찾을 수 없습니다: {safe}")


def _postings_of(session) -> list[PostingRef]:
    return [
        PostingRef(ref=n, company=p.company, title=p.title, url=p.url)
        for n, p in sorted(session.posting_registry.items())
    ]


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": "1.1.0"}


@app.post("/session", response_model=CreateSessionResponse)
def create(req: CreateSessionRequest) -> CreateSessionResponse:
    """대화 세션을 만든다.

    이력서는 `resume_text`(붙여넣기, 웹 연동 시 권장) 또는 `resume`(서버 샘플 파일명, 개발용).
    둘 다 없으면 기본 샘플을 쓴다. 파싱은 두 경로 모두 `parse_resume_text`로 수렴한다.
    """
    if req.resume_text:
        try:
            profile = parse_resume_text(req.resume_text)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
        source = "(text)"
    else:
        path = _resolve_resume(req.resume)
        profile = parse_resume(path)
        source = os.path.basename(path)

    session = create_session(profile)
    log.info("[api] session created %s (%s, skills=%d)",
             session.session_id, source, len(profile.skills))
    return CreateSessionResponse(
        session_id=session.session_id,
        resume=source,
        skills_count=len(profile.skills),
    )


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    """세션에 이어서 한 턴을 진행한다."""
    session = get_session(req.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="세션이 없습니다. POST /session으로 먼저 만드세요.")

    result = run_agent(req.message, session=session)   # ← core는 CLI와 동일한 경로
    return ChatResponse(
        session_id=session.session_id,
        reply=result.reply,
        meta=ChatMeta(
            run_id=result.meta.run_id,
            tools_called=result.meta.tools_called,
            level=result.meta.level,
        ),
        postings=_postings_of(session),
    )


@app.get("/session/{session_id}", response_model=SessionStateResponse)
def state(session_id: str) -> SessionStateResponse:
    """세션 상태 조회 — 등록된 공고 목록(#번호)과 대화 진행 정도."""
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="세션이 없습니다.")
    return SessionStateResponse(
        session_id=session.session_id,
        resume_loaded=session.profile is not None,
        skills_count=len(session.profile.skills) if session.profile else 0,
        turns=len(session.messages),
        postings=_postings_of(session),
    )
