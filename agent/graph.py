"""Agent 루프 — LangGraph (D11 = B 아키텍처).

agent(LLM bind_tools) ⇄ tools(실행+State갱신) ─[조건엣지]─ analyze_gap&중/하 → auto_search → agent
                                                          └ 그외 → agent    → 툴없음 → END(=reply)
- 동적 라우팅(LLM 툴 선택) + 결정적 level 분기(조건엣지). max_steps 가드.
- profile/공고는 State 주입(LLM 인자 아님). 라이트 로깅(run_id + 노드별 1줄).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime


import logging
import uuid
from typing import Annotated, Optional, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

import tools as T  # load_posting, search_postings, analyze_gap (실제 구현)
from agent.session import Session
from llm import get_llm
from schemas import GapResult, Meta, Posting, RunAgentResult, UserProfile

log = logging.getLogger("agent")
MAX_STEPS = 10

# --- LLM용 도구 스키마 (실행은 tools 노드가 함) --- 
@tool
def load_posting(url: str) -> str:
    """공고 URL로 해당 공고 1건을 DB에서 조회한다. 사용자가 공고 URL을 제시하면 사용."""
    return ""


@tool
def search_postings(job_name: str = "") -> str:
    """관련 공고를 검색한다. job_name을 주면 그 직군의 공고, 비우면 사용자 이력서 기반 추천."""
    return ""


@tool
def analyze_gap() -> str:
    """사용자 이력서와 '방금 조회한 공고'의 지원 가능성을 상/중/하로 분석한다. load_posting/select_posting 뒤에 사용."""
    return ""


@tool
def select_posting(ref: int) -> str:
    """앞서 제시한 공고 목록에서 #번호로 하나를 골라 '현재 공고'로 지정한다.
    사용자가 '2번', '아까 추천해준 두 번째', 'OO회사 공고'처럼 기존 목록의 공고를 지목하면 사용."""
    return ""


_TOOLS = [load_posting, search_postings, analyze_gap, select_posting]

SYSTEM = """당신은 커리어 코치 AI Agent입니다. 사용자의 이력서(프로필)는 이미 시스템에 있습니다.
이전 대화 내용을 기억하며, 자연스럽게 다음 단계를 제안하는 멀티턴 상담을 진행합니다.

도구:
- load_posting(url): 공고 URL로 공고 조회 → 현재 공고로 지정
- select_posting(ref): 앞서 제시한 목록에서 #번호로 공고 선택 → 현재 공고로 지정
- search_postings(job_name): 관련 공고 검색 (job_name 비우면 이력서 기반 추천)
- analyze_gap(): 현재 공고와 이력서의 지원 가능성(상/중/하) 분석

## 요청 유형별 처리

1) 이력서 기반 추천 요청 (공고 없음)
   → search_postings (job_name 없이). 결과를 보여준 뒤,
     "관심 있는 공고의 번호를 알려주시면 지원 가능성을 분석해 드릴게요"라고 **다음 단계를 제안**한다.

2) 공고 URL만 주고 분석 요청 (합격 가능성 언급 없음)
   → load_posting 후, 공고 내용을 **사람이 읽기 좋게 정리**해 제시한다
     (회사·직무·경력·지역·마감, 주요 업무와 자격요건을 항목으로).
     그리고 "이력서와 비교한 지원 가능성도 분석해 드릴까요?"라고 **제안**한다.

3) 이력서 + 공고로 합격/지원 가능성 요청
   → (URL이면 load_posting, 번호·이름이면 select_posting) 후 analyze_gap.
     level='상'이면 근거만 제시한다. **추가 검색을 하지 않는다.**
     level='중'/'하'이면 근거와 함께 시스템이 제공하는 대체 직군 공고를 안내한다.

4) 특정 직군 공고 검색 → search_postings(job_name). 이후 1)과 같이 제안한다.

5) 일상 대화 → 공감한 뒤, 이력서 기반 추천·공고 분석·지원 가능성 분석이 가능함을 알리고 유도한다. (도구 안 씀)

6) 취업과 무관한 질의 → "취업 관련 외 질의는 받지 않습니다"로 거절한다. (도구 안 씀)

## 공고 번호(#N) 규칙 — 반드시 지킬 것
- 도구 결과에 `#3 회사 | 제목 | URL` 형태로 **시스템이 부여한 번호**가 들어 있다.
  답변에서 공고를 나열할 때는 **반드시 그 번호를 그대로** 쓴다.
  올바른 예) `#4 ㈜코콤 | 스마트홈 서버 백엔드 개발자 — https://...`
  잘못된 예) `1. ㈜코콤 ...`  ← 임의로 1,2,3을 다시 매기면 안 된다.
  번호는 대화 전체에서 누적되므로, 두 번째 검색 결과는 #1이 아니라 #4부터 시작할 수 있다.
  사용자가 그 번호로 공고를 지목하기 때문에 **번호가 어긋나면 엉뚱한 공고가 분석된다.**
- 사용자가 번호("2번")·순서("두 번째")·회사명("코콤 공고")으로 기존 공고를 지목하면,
  대화 내용에서 해당 **#번호를 찾아 select_posting(그 번호)** 를 호출한다.
- 어느 공고인지 확신할 수 없으면 추측하지 말고 **번호를 되물어본다.**
- URL을 직접 받은 경우에만 load_posting을 쓴다. **URL을 기억에서 지어내지 않는다.**

## 공통
- 공고를 나열·추천할 때는 번호와 URL을 함께 제시한다.
- 이전 턴에서 이미 조회·분석한 내용은 다시 조회하지 말고 대화 내용을 활용한다.
- 도구가 더 필요 없으면 한국어로 최종 답변을 작성한다."""

# 에이전트 타입을 클래스로써 선언한듯 함.
class AgentState(TypedDict):
    """설계서 §9-2의 State 수명 분류를 그대로 반영한다.

    세션 영속(턴을 넘어 유지): messages · profile · posting_registry · next_ref
    요청 한정(매 요청 초기화): current_posting · tools_called · level · step · trace
      → 묵은 level이 남으면 auto_search가 엉뚱하게 발동하므로 반드시 리셋한다.
    """

    run_id: str
    session_id: str
    # --- 세션 영속 ---
    messages: Annotated[list, add_messages]
    profile: Optional[UserProfile]
    posting_registry: dict[int, Posting]   # #번호 → 공고 (덮어쓰지 않고 누적)
    next_ref: int                          # 다음 부여할 번호
    # --- 요청 한정 ---
    current_posting: Optional[Posting]
    tools_called: list[str]
    level: Optional[str]
    step: int
    trace: list[dict]


def _register_postings(registry: dict, next_ref: int, postings: list) -> tuple[dict, int, list[str]]:
    """검색 결과에 #번호를 부여해 registry에 누적하고, 표시용 줄 목록을 돌려준다.

    번호를 코드가 매기고 코드가 인출하므로(select_posting), 모델은 '몇 번인지 해석'만 한다.
    URL을 모델이 베껴 쓰다 틀리는 경로를 없애기 위함 (설계서 §9-2).

    이미 등록된 공고(같은 URL)는 **기존 번호를 재사용**한다 — 검색과 auto_search가
    같은 공고를 다시 내놓을 때 한 공고에 번호가 여러 개 붙으면 사용자가 헷갈리기 때문.
    """
    registry = dict(registry)
    by_url = {p.url: n for n, p in registry.items() if p.url}
    lines = []
    for p in postings:
        ref = by_url.get(p.url) if p.url else None
        if ref is None:
            ref = next_ref
            registry[ref] = p
            if p.url:
                by_url[p.url] = ref
            next_ref += 1
        lines.append(f"#{ref} {p.company} | {str(p.title)[:40]} | {p.url}")
    return registry, next_ref, lines
    
# agent 노드로 툴이 아닌 그 외 내용을 담는 노드인듯 함 (틀림)
# -> 모델을 호출하는 곳임 (결과가 툴 호출이 될 수도, 최종 답변이 될 수도 있음)
# --> 쉽게 말해 판단 담당 이라고 함

def _agent_node(state: AgentState) -> dict: 
    t0 = time.perf_counter()                                    # ← 추가
    started_at = datetime.now().isoformat(timespec="seconds")   # ← 추가

    step = state.get("step", 0) + 1
    msgs = state["messages"]
    if not any(isinstance(m, SystemMessage) for m in msgs):
        msgs = [SystemMessage(content=SYSTEM), *msgs]
    resp = get_llm("cheap").bind_tools(_TOOLS).invoke(msgs)
    calls = [tc["name"] for tc in (resp.tool_calls or [])]
    log.info("[%s][step %d] node=agent tool_calls=%s", state["run_id"], step, calls)

    trace = list(state.get("trace", []))
    trace.append({
        "step": step,
        "node": "agent",
        "started_at": started_at,
        "duration_ms": round((time.perf_counter() - t0) * 1000),
        "detail": {"tool_calls": calls},
    })

    return {"messages": [resp], "step": step, "trace": trace}

# 툴 부분에 대해서 처리하는 노드인듯 함
def _tools_node(state: AgentState) -> dict:
    last = state["messages"][-1]
    profile = state.get("profile")
    tools_called = list(state.get("tools_called", []))
    level = state.get("level")
    current_posting = state.get("current_posting")
    registry = dict(state.get("posting_registry", {}))
    next_ref = state.get("next_ref", 1)
    out = []

    trace = list(state.get("trace", []))
    
    for tc in last.tool_calls:
        t0 = time.perf_counter()
        started_at = datetime.now().isoformat(timespec="seconds")
        ok = True

        name, args, tid = tc["name"], tc.get("args", {}), tc["id"]
        tools_called.append(name)
        if name == "load_posting":
            res = T.load_posting(args.get("url", ""))
            if isinstance(res, Posting):
                current_posting = res
                body = (res.detail_text or "").strip()
                excerpt = (body[:500] + "…") if len(body) > 500 else (body or "(본문 없음 — 이미지 공고)")
                summary = (f"공고 조회 OK — {res.company} | {res.title}\n"
                           f"경력:{res.experience} · 지역:{res.location} · 마감:{res.deadline}\n"
                           f"본문발췌: {excerpt}")
            else:
                summary = f"공고 조회 실패: {res.error} — {res.detail}"
                ok = False
        elif name == "search_postings":
            jn = (args.get("job_name") or "").strip()
            if not jn and profile is None:
                summary = "이력서가 없어 추천할 수 없습니다."
                ok = False
            else:
                res = T.search_postings(jn) if jn else T.search_postings(profile)
                top = res.postings[:3]
                registry, next_ref, lines = _register_postings(registry, next_ref, top)
                parts = []
                for p, line in zip(top, lines):
                    m = p.match_reason
                    why = (m.matched_skills or m.matched_keywords)[:3]
                    parts.append(f"{line} (score {p.score}, 매칭 {why})")
                summary = (f"공고 {len(res.postings)}건:\n" + "\n".join(parts)) if res.postings else "관련 공고 없음"

        elif name == "select_posting":
            ref = args.get("ref")
            picked = registry.get(int(ref)) if str(ref).lstrip("-").isdigit() else None
            if picked is None:
                available = ", ".join(f"#{n}" for n in sorted(registry)) or "(없음)"
                summary = f"#{ref} 공고를 찾을 수 없습니다. 선택 가능한 번호: {available}"
                ok = False
            else:
                current_posting = picked
                body = (picked.detail_text or "").strip()
                excerpt = (body[:500] + "…") if len(body) > 500 else (body or "(본문 없음 — 이미지 공고)")
                summary = (f"#{ref} 공고 선택됨 — {picked.company} | {picked.title}\n"
                           f"경력:{picked.experience} · 지역:{picked.location} · 마감:{picked.deadline}\n"
                           f"본문발췌: {excerpt}")

        elif name == "analyze_gap":
            if current_posting is None:
                summary = "갭분석 불가: 조회된 공고가 없습니다 — 공고 URL을 주시거나 목록의 #번호를 알려주세요."
                ok = False
            elif profile is None:
                summary = "갭분석 불가: 이력서가 없습니다."
                ok = False
            else:
                res = T.analyze_gap(profile, current_posting)
                if isinstance(res, GapResult):
                    level = res.level
                    summary = (f"갭분석 결과 level={res.level} | 충족 {res.matched_required} | "
                               f"부족 {res.missing_required} | 판정불가 {len(res.uncertain)}")
                else:  # ToolError — 원인(detail)을 그대로 전달해 reply가 정확해지도록
                    summary = f"갭분석 불가: {res.detail}"
                    ok = False
        else:
            summary = f"알 수 없는 도구: {name}"
            ok = False
        log.info("[%s] node=tools tool=%s → %s", state["run_id"], name, summary[:90])
        out.append(ToolMessage(content=summary, tool_call_id=tid))
        trace.append({
        "step": state.get("step", 0),
        "node": "tools",
        "started_at": started_at,
        "duration_ms": round((time.perf_counter() - t0) * 1000),
        "detail": {
            "tool": name,
            "args": args,
            "ok": ok,
            "result": summary[:200],
            "result_len": len(summary),
            "truncated": len(summary) > 200,
         },
        })

    return {
        "messages": out,
        "tools_called": tools_called,
        "level": level,
        "current_posting": current_posting,
        "posting_registry": registry,
        "next_ref": next_ref,
        "trace": trace,
    }

# 이건 뭐지? 뭔가 모양을 보니 갭분석 후 대체 직군 찾는 부분인듯 한데 잘은 모르겠음
def _auto_search_node(state: AgentState) -> dict:

    t0 = time.perf_counter()                                    # ← 추가
    started_at = datetime.now().isoformat(timespec="seconds")   # ← 추가

    profile = state.get("profile")
    skills = [s.name for s in profile.skills][:8] if profile else []
    alt = get_llm("cheap").invoke(
        f"아래 스킬을 가진 지원자가 갭이 커서 전직할 만한 대체 직군 하나를 "
        f"'직군명'만 (설명 없이) 출력하세요. 스킬: {skills}"
    ).content.strip().splitlines()[0].strip()
    res = T.search_postings(alt)
    registry, next_ref, lst = _register_postings(
        state.get("posting_registry", {}), state.get("next_ref", 1), res.postings[:3]
    )
    tools_called = list(state.get("tools_called", [])) + ["search_postings"]
    log.info("[%s] node=auto_search 대체직군=%r → %d건", state["run_id"], alt, len(res.postings))
    ctx = f"[시스템: 갭이 커서 대체직군 '{alt}' 공고 {len(res.postings)}건]\n" + "\n".join(lst)

    trace = list(state.get("trace", []))
    trace.append({
        "step": state.get("step", 0),
        "node": "auto_search",
        "started_at": started_at,
        "duration_ms": round((time.perf_counter() - t0) * 1000),
        "detail": {
            "alt_job": alt,
            "found": len(res.postings),
        },
    })

    return {
        "messages": [HumanMessage(content=ctx)],
        "tools_called": tools_called,
        "posting_registry": registry,
        "next_ref": next_ref,
        "trace": trace,
    }

# 이름과 내용을 보니 맥스스텝에 도달하면 끝내는건가?? 잘 모르겟음
# -> 마지막 줄을 보삼
def _route_after_agent(state: AgentState):
    if state.get("step", 0) >= MAX_STEPS:
        log.info("[%s] max_steps 도달 → END", state["run_id"])
        return END
    last = state["messages"][-1]

    # tool_call이 남아있으면 호출하고 아니면 끝내는 분기점 조절하는 교통경찰 인듯?
    return "tools" if getattr(last, "tool_calls", None) else END

#왜 함수이름과 매개변수가 같은 데 두번 선언되어있지? 이건 파이썬 문법적으로도 잘 모르곘음
def _route_after_tools(state: AgentState):
    tc = state.get("tools_called", [])
    if tc and tc[-1] == "analyze_gap" and state.get("level") in ("중", "하"):
        log.info("[%s] route_after_tools: level=%s → auto_search", state["run_id"], state["level"])
        return "auto_search"
    return "agent"


_GRAPH = None

# 그래프라는 함수도 있네? 그래프가 비었으면 각각을 세팅해주는 건가보다 초깃값 세팅인듯
def _graph():
    global _GRAPH
    if _GRAPH is None:
        g = StateGraph(AgentState)
        g.add_node("agent", _agent_node)
        g.add_node("tools", _tools_node)
        g.add_node("auto_search", _auto_search_node)
        g.set_entry_point("agent")
        g.add_conditional_edges("agent", _route_after_agent, {"tools": "tools", END: END})
        g.add_conditional_edges("tools", _route_after_tools, {"auto_search": "auto_search", "agent": "agent"})
        g.add_edge("auto_search", "agent")
        _GRAPH = g.compile()
    return _GRAPH

def run_agent(
    query: str,
    profile: UserProfile | dict | None = None,
    session: Session | None = None,
) -> RunAgentResult:
    """자연어 쿼리 → RunAgentResult{reply, meta}. raise 안 함.

    session을 주면 **멀티턴**으로 동작한다 — 이전 대본과 공고 registry를 이어받고,
    실행이 끝나면 세션에 되돌려 저장한다. session이 없으면 기존처럼 단발 실행(1.0.0 호환).

    세션 영속 필드만 이어받고 **요청 한정 필드는 매번 초기화**한다 (설계서 §9-2).
    묵은 level/current_posting이 남으면 auto_search 오발동·엉뚱한 공고 분석이 발생하기 때문.
    """
    t0 = time.perf_counter()
    started_at = datetime.now().isoformat(timespec="seconds")

    run_id = uuid.uuid4().hex[:8]
    if isinstance(profile, dict):
        profile = UserProfile(**profile)
    if session is not None:
        if profile is None:
            profile = session.profile          # 세션에 있는 이력서 사용
        elif session.profile is None:
            session.profile = profile          # 첫 턴에 받은 이력서를 세션에 보관

    history = list(session.messages) if session else []

    init: AgentState = {
        "run_id": run_id,
        "session_id": session.session_id if session else "",
        # 세션 영속 — 이어받는다
        "messages": [*history, HumanMessage(content=query)],
        "profile": profile,
        "posting_registry": dict(session.posting_registry) if session else {},
        "next_ref": session.next_ref if session else 1,
        # 요청 한정 — 매번 초기화
        "current_posting": None,
        "tools_called": [],
        "level": None,
        "step": 0,
        "trace": [],
    }
    final = _graph().invoke(init, {"recursion_limit": 4 * MAX_STEPS})
    reply = final["messages"][-1].content

    # 영속 필드만 세션에 되돌려 저장
    if session is not None:
        session.messages = final["messages"]
        session.posting_registry = final["posting_registry"]
        session.next_ref = final["next_ref"]

    last = final["messages"][-1]
    stop_reason = "max_steps" if getattr(last, "tool_calls", None) else "no_tool_calls"
    total_ms = round((time.perf_counter() - t0) * 1000)

    # max_steps로 끊기면 마지막 메시지가 툴 주문서라 content가 비어 있다 → 안내 문구로 대체
    if stop_reason == "max_steps":
        reply = f"[중단] 처리 단계 한도({MAX_STEPS})에 도달해 응답을 완성하지 못했습니다. 질문을 나눠서 다시 시도해 주세요."


    here = os.path.dirname(__file__)             # .../Agent_Test/agent
    traces_dir = os.path.join(here, "..", "traces")  # .../Agent_Test/agent/../traces

    os.makedirs(traces_dir, exist_ok=True)  # 폴더 만들기

    # 파일명 만들기
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    filename = f"{stamp}-{run_id}.json"
    path = os.path.join(traces_dir, filename)

    # 쓰기
    with open(path, "w", encoding="utf-8") as f:
         json.dump(
            {
                "run_id": run_id,
                "session_id": session.session_id if session else "",
                "turn": len(history) // 2 + 1,   # 대략적인 턴 번호(멀티턴 추적용)
                "started_at": started_at,
                "summary": {
                    "query": query,
                    "reply": reply,
                    "stop_reason": stop_reason,
                    "total_duration_ms": total_ms,
                    "tools_called": final["tools_called"],
                },
                "steps": final["trace"],
            },
            f,
            ensure_ascii=False,
            indent=2,
    )




    return RunAgentResult(
        reply=reply,
        meta=Meta(tools_called=final["tools_called"], level=final.get("level"), run_id=run_id),
    )
