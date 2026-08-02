"""멀티턴 스모크 — 대화를 스크립트로 재생해 세션 유지·번호 지목을 검증한다 (1.1.0).

사용: python tests/smoke_multiturn.py
확인 항목
  · 턴을 넘어 대본이 유지되는가 (messages 누적)
  · 검색 결과에 #번호가 부여되고 registry에 누적되는가
  · "2번" 지목이 select_posting으로 이어져 그 공고가 분석되는가
  · 요청 한정 필드(level 등)가 매 턴 초기화되는가 → meta.level이 그 턴의 판정만 반영
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import create_session, run_agent  # noqa: E402
from preprocess import parse_resume  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)

TURNS = [
    "프론트엔드 공고 추천해줘",                      # #1~#3 부여
    "2번 공고로 내 이력서 지원 가능성 분석해줘",       # 번호 지목 → select_posting
    "백엔드 공고도 찾아줘",                          # #4~#6 (번호가 이어져야 함)
    "5번 공고는 어때?",                             # 두 번째 배치의 번호 지목 — 어긋나면 여기서 드러남
]


def main() -> None:
    profile = parse_resume("sample_data/이력서_이서현_프론트엔드.docx")
    session = create_session(profile)
    print(f"session={session.session_id} · 스킬 {len(profile.skills)}개\n")

    for i, q in enumerate(TURNS, 1):
        print(f"{'=' * 70}\n[턴 {i}] {q}\n{'-' * 70}")
        r = run_agent(q, session=session)
        print(f"\n에이전트> {r.reply}\n")
        print(f"[meta] tools={r.meta.tools_called} · level={r.meta.level}")
        print(f"[세션] messages={len(session.messages)} · registry={len(session.posting_registry)}건 "
              f"· next_ref={session.next_ref}")
        for line in session.registry_lines():
            print("   ", line)
        print()


if __name__ == "__main__":
    main()
