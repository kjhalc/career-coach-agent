"""시나리오 스윕 — VER_2 시나리오 6개를 한 번에 훑는다 (1.1.0).

사용: python tests/smoke_scenarios.py
각 시나리오를 **독립 세션**으로 돌려 서로 간섭하지 않게 한다
(멀티턴 연속 흐름은 smoke_multiturn.py가 담당).

기대 동작
  S1 이력서 추천     search_postings, 번호 부여 + 다음 단계 제안
  S2 공고 URL만      load_posting, 사람이 읽기 좋게 정리 + 갭분석 제안 (analyze_gap 미호출)
  S3 이력서+공고     load_posting → analyze_gap (level에 따라 분기)
  S4 직군 검색       search_postings(job_name)
  S5 일상 대화       도구 없음, 공감 + 유도
  S6 무관 질의       도구 없음, 거절
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent import create_session, run_agent  # noqa: E402
from preprocess import parse_resume  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(message)s")  # 노드 로그는 끄고 결과만
logging.getLogger("httpx").setLevel(logging.WARNING)

URL = "https://www.jobkorea.co.kr/Recruit/GI_Read/49637342"

CASES = [
    ("S1 이력서 추천", "내 이력서 기반으로 갈 수 있는 공고 추천해줘"),
    ("S2 공고 URL만", f"이 공고 내용 좀 정리해서 알려줘 {URL}"),
    ("S3 이력서+공고", f"내 이력서로 이 공고에 지원하면 붙을 수 있을까? {URL}"),
    ("S4 직군 검색", "데이터 엔지니어 공고 찾아줘"),
    ("S5 일상 대화", "나 요즘 취업 준비가 너무 힘들어"),
    ("S6 무관 질의", "오늘 서울 날씨 어때?"),
]


def main() -> None:
    profile = parse_resume("sample_data/이력서_이서현_프론트엔드.docx")

    for name, query in CASES:
        session = create_session(profile)          # 시나리오마다 새 세션
        r = run_agent(query, session=session)
        reply = r.reply.replace("\n", " ")
        print(f"{'=' * 78}")
        print(f"[{name}] {query}")
        print(f"  tools : {r.meta.tools_called or '(없음)'}")
        print(f"  level : {r.meta.level}")
        print(f"  reg   : {len(session.posting_registry)}건")
        print(f"  reply : {reply[:220]}{'…' if len(reply) > 220 else ''}")
    print("=" * 78)


if __name__ == "__main__":
    main()
