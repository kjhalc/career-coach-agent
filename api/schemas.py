"""HTTP 요청·응답 스키마 — 웹과의 계약(1.1.0).

core(`run_agent`)의 반환(`RunAgentResult`)을 그대로 노출하지 않고 API 전용 모델로 감싼다.
core 내부 구조가 바뀌어도 웹 계약이 따라 흔들리지 않게 하기 위함.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class CreateSessionRequest(BaseModel):
    """이력서 입력은 세 방식 중 하나. 둘 다 주면 `resume_text`가 우선한다.

    · `resume_text` — 사용자가 붙여넣은 이력서 텍스트 (웹 연동 시 권장)
    · `resume`      — 서버에 있는 샘플 파일명 (개발·데모용)
    · 둘 다 생략    — 기본 샘플 이력서
    """

    resume_text: Optional[str] = Field(
        default=None,
        description="이력서 전문 텍스트(붙여넣기). docx에서 복사한 내용을 그대로 넣어도 된다.",
        examples=["이서현\n프론트엔드 개발자\n\n[기술]\nReact, TypeScript, ..."],
    )
    resume: Optional[str] = Field(
        default=None,
        description="서버의 sample_data/ 또는 sample_data/합성이력서/ 에 있는 이력서 파일명. "
                    "개발·데모용. 비우면 기본 이력서를 사용한다.",
        examples=["이력서_정민준_백엔드.docx"],
    )


class CreateSessionResponse(BaseModel):
    session_id: str
    resume: str = Field(description="사용한 이력서 출처 (파일명 또는 '(text)')")
    skills_count: int


class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1)


class ChatMeta(BaseModel):
    run_id: str
    tools_called: list[str] = Field(default_factory=list)
    level: Optional[str] = None


class PostingRef(BaseModel):
    """대화에서 #번호로 지목 가능한 공고."""

    ref: int
    company: Optional[str] = None
    title: Optional[str] = None
    url: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    meta: ChatMeta
    postings: list[PostingRef] = Field(
        default_factory=list,
        description="현재 세션에 등록된 공고 목록(#번호 포함). 사용자가 번호로 지목할 수 있다.",
    )


class SessionStateResponse(BaseModel):
    session_id: str
    resume_loaded: bool
    skills_count: int
    turns: int
    postings: list[PostingRef] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[str] = None
