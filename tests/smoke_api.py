"""HTTP API 스모크 — 멀티턴이 API를 통해서도 되는지 검증한다 (1.1.0).

사전: 다른 터미널에서 서버 기동
    uvicorn api.main:app --port 8000
사용: python tests/smoke_api.py

확인 항목
  · POST /session 으로 세션 생성 (이력서 지정)
  · POST /chat 을 두 번 호출해 **대화가 이어지는가** (번호 지목이 통하는가)
  · 응답의 postings에 #번호가 실려 오는가 (웹이 목록을 그릴 수 있게)
  · GET /session/{id} 로 상태 조회
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

BASE = "http://localhost:8000"


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"_error": e.code, "_body": e.read().decode("utf-8", "replace")}


def show_postings(items: list[dict]) -> None:
    for p in items:
        print(f"    #{p['ref']} {p['company']} | {(p['title'] or '')[:40]}")


def main() -> None:
    print("=== GET /health ===")
    print(call("GET", "/health"), "\n")

    print("=== POST /session ===")
    s = call("POST", "/session", {})
    print(s, "\n")
    sid = s["session_id"]

    for i, msg in enumerate(["프론트엔드 공고 추천해줘", "2번 공고로 지원 가능성 분석해줘"], 1):
        print(f"=== POST /chat (턴 {i}) — {msg} ===")
        r = call("POST", "/chat", {"session_id": sid, "message": msg})
        if "_error" in r:
            print(r)
            return
        print("  tools   :", r["meta"]["tools_called"])
        print("  level   :", r["meta"]["level"])
        print("  reply   :", r["reply"][:180].replace("\n", " "))
        print("  postings:")
        show_postings(r["postings"])
        print()

    print(f"=== GET /session/{sid} ===")
    st = call("GET", f"/session/{sid}")
    print(f"  turns={st['turns']} · skills={st['skills_count']} · postings={len(st['postings'])}건")
    show_postings(st["postings"])


if __name__ == "__main__":
    main()
