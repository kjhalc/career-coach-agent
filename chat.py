"""대화형 스모크 — 멀티턴으로 Agent 흐름을 눈으로 본다 (1.1.0).

사용: python chat.py [이력서파일명]
  기본 이력서: sample_data/이력서_이서현_프론트엔드.docx
  다른 이력서: python chat.py 이력서_정민준_백엔드.docx   (sample_data/합성이력서/ 에서 찾음)

예)
  프론트엔드 공고 추천해줘          → 목록에 #번호가 붙는다
  2번으로 갭분석해줘                 → 번호로 공고를 지목 (멀티턴)
  내 이력서로 이 공고 붙을까? https://www.jobkorea.co.kr/Recruit/GI_Read/49637342
  나 요즘 너무 힘들어
  오늘 서울 날씨 어때?

명령: :new(세션 초기화) · :state(세션 상태) · exit/빈 줄(종료)
"""
import logging
import os
import sys

from agent import create_session, run_agent
from preprocess import parse_resume

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

DEFAULT_RESUME = "sample_data/이력서_이서현_프론트엔드.docx"


def _resolve_resume(arg: str | None) -> str:
    """인자로 받은 파일명을 sample_data/ 또는 sample_data/합성이력서/ 에서 찾는다."""
    if not arg:
        return DEFAULT_RESUME
    for base in ("sample_data", "sample_data/합성이력서"):
        path = os.path.join(base, arg)
        if os.path.exists(path):
            return path
    return arg  # 경로를 통째로 준 경우


def main() -> None:
    resume = _resolve_resume(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"이력서 파싱 중... ({resume})")
    profile = parse_resume(resume)

    session = create_session(profile)
    print(f"완료 — 스킬 {len(profile.skills)}개.  session={session.session_id}")
    print("질의를 입력하세요. (:new 세션초기화 · :state 상태 · exit 종료)\n")

    while True:
        try:
            q = input("나> ").strip()
        except EOFError:
            break
        if not q or q.lower() in ("exit", "quit", "종료"):
            break

        if q == ":new":
            session = create_session(profile)
            print(f"[새 세션] {session.session_id}\n")
            continue
        if q == ":state":
            print(f"[세션 {session.session_id}] 메시지 {len(session.messages)}개 · "
                  f"공고 registry {len(session.posting_registry)}건")
            for line in session.registry_lines():
                print("   ", line)
            print()
            continue

        print("─── Agent 흐름 ───")
        r = run_agent(q, session=session)          # ← 세션을 넘겨 멀티턴
        print(f"\n에이전트> {r.reply}")
        print(f"[meta] tools={r.meta.tools_called} · level={r.meta.level} · run_id={r.meta.run_id}\n")


if __name__ == "__main__":
    main()
