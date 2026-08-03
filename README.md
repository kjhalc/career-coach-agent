# 커리어 코치 AI Agent (Prototype 1.0.0)

이력서와 채용공고를 받아 **지원 가능성(갭)을 분석**하고, 갭이 크면 **대체 직군 공고를 찾아주는** AI Agent.

- **설계서 (현재 = 2.0.0)**: [`design_2.0.0.md`](./design_2.0.0.md) ← 멀티턴·API·툴 4개 반영. **설계 단일 출처**
- 이전 설계서: [`design_1.0.0.md`](./design_1.0.0.md) (1.0.0 시점 판단 기록, 보존용)
- 상세 설계 정본(1.0.0): [`agent 설계 명세서/agent_prototype_1.0.0.md`](./agent%20설계%20명세서/agent_prototype_1.0.0.md)
- 개발 진행 기록: [`prototype_1.0.0/`](./prototype_1.0.0/) — 결정 로그·태스크 계약·테스트 로그

## 왜 Workflow가 아니라 Agent인가

**① 요청에 따라 툴 조합이 달라진다.** 어떤 툴을 쓸지, 몇 개를 쓸지, 어떤 순서로 쓸지를 코드가 정해두지 않고 LLM이 대화 맥락을 보고 판단한다.

| 요청 | 실제 호출된 툴 |
|---|---|
| "이 공고 붙을까? + URL" | `load_posting` → `analyze_gap` |
| "내 이력서로 공고 추천해줘" | `search_postings` (이력서 기반) |
| "안녕" / 취업과 무관한 질의 | 없음 (툴 없이 응답 또는 거절) |

**② 관찰(observation)이 다음 행동을 결정한다.** `analyze_gap`의 결과(`level` = 상/중/하)를 보고 경로가 갈린다.

- `level='상'` → 근거만 제시하고 종료
- `level='중'/'하'` → 대체 직군을 생성해 추가 검색

두 조건 모두 실행 시점에야 결정되므로, 고정된 순서를 코드에 박아두는 workflow로는 표현되지 않는다.

## 아키텍처

LangGraph `StateGraph` 기반. 노드 3개 + 조건엣지 2개.

```
        ┌─────────────────────────────────────────┐
        ↓                                         │
[agent] ──(tool_calls 있음)──> [tools] ──(level 중/하)──> [auto_search]
   │                              │
   │                              └──(그 외)──> [agent]
   └──(tool_calls 없음 / max_steps)──> END
```

- **agent**: LLM 호출(`bind_tools`). 툴 사용 여부와 순서를 판단 — **동적 라우팅**
- **tools**: 주문된 툴을 순서대로 실행하고 State 갱신. 스키마(LLM용)와 실행(노드)이 분리돼 있어 `profile`·공고는 LLM 인자가 아니라 **State 주입**
- **auto_search**: 대체 직군명을 LLM으로 생성 → 공고 검색. 진입 여부는 모델이 아니라 **코드가 `level` 값으로 결정** — **결정적 분기** (반드시 일어나야 하는 정책이므로 비결정성을 지불하지 않음)
- 종료: `max_steps=10` + `recursion_limit=40`

## Tool 목록

| Tool | 실제/Mock | 역할 | 실패 시 |
|---|---|---|---|
| `load_posting(url)` | **실제** (샘플 JSON DB) | 공고 URL로 공고 1건 조회 → 현재 공고로 지정 | `ToolError(error="NOT_FOUND", detail=...)` |
| `select_posting(ref)` | 실제 | **목록의 #번호로 공고 선택** → 현재 공고로 지정 (멀티턴) | 번호 없음 → 선택 가능한 번호 안내 |
| `search_postings(job_name)` | **Mock** (naive 키워드 매칭) | 유사 공고 검색. 실제 RAG는 다음 목표 — 입출력 계약 고정, 함수 몸통만 교체 | 0건 → 빈 배열 / 오류 → `SEARCH_FAILED` |
| `analyze_gap()` | 실제 (LLM 판정) | 이력서 × 현재 공고의 지원 가능성을 상/중/하로 분석 | `ToolError(error="INSUFFICIENT_INPUT", ...)` |

**실패는 예외(raise)로 던지지 않고 `ToolError` 객체로 반환**한다. 호출한 쪽(`tools` 노드)이 타입으로 갈라(`isinstance`) 실패 사유를 `ToolMessage`로 대본에 넣으므로, LLM이 그것을 읽고 폴백을 선택할 수 있다. `run_agent`는 raise하지 않는다.

## 실행 방법

```bash
# 1. 의존성 (Python 3.11)
pip install -r requirements.txt

# 2. 환경 변수
cp .env.example .env   # GMS_KEY 채우기

# 3-a. CLI
python run.py                                  # 스모크 — 갭분석 1회 자동 실행
python chat.py                                 # 대화형(멀티턴). :new 세션초기화 · :state 상태
python chat.py 이력서_정민준_백엔드.docx          # 다른 이력서로 시작

# 3-b. HTTP API
uvicorn api.main:app --reload --port 8000      # http://localhost:8000/docs

# 검증
python tests/smoke_multiturn.py    # 4턴 대화 — 번호 지목
python tests/smoke_scenarios.py    # 시나리오 6개 스윕
python tests/smoke_api.py          # API 멀티턴 (서버 기동 후)
```

### HTTP API (1.1.0)

| 엔드포인트 | 역할 |
|---|---|
| `POST /session` | 세션 생성. **`{"resume_text": "이력서 전문..."}`** (붙여넣기, 웹 연동 시 권장) 또는 `{"resume": "이력서_정민준_백엔드.docx"}` (서버 샘플, 개발용). 생략 시 기본 이력서 → `{session_id, resume, skills_count}` |
| `POST /chat` | 한 턴 진행. `{session_id, message}` → `{reply, meta, postings}` |
| `GET /session/{id}` | 세션 상태 — 등록된 공고 목록(#번호), 턴 수 |
| `GET /health` | 상태 확인 |

응답의 `postings`에 **`#번호`가 포함**되므로 웹은 그 목록을 그대로 그리면 되고, 사용자가 "2번"이라고 하면 서버가 정확한 공고를 인출한다.

**계층 경계**: API는 세션을 찾아 넘기고 결과를 감싸는 일만 한다. Agent 실행(`run_agent`)과 세션 보관(`agent.session`)은 core 소유이며 **CLI와 동일한 것을 쓴다** — 웹을 붙여도 core가 바뀌지 않는다. 이력서는 파일명만 받고 서버가 폴더를 정한다(경로 조작 차단).

### 환경 변수

| 변수 | 설명 |
|---|---|
| `GMS_KEY` | SSAFY GMS API 키 (Bearer 토큰) |
| `OPENAI_API_BASE` | GMS OpenAI 호환 엔드포인트 (기본값 사용 권장) |

모델 티어는 `llm/config.py`에서 관리하며, 모든 LLM 호출은 `llm/gateway.py`의 `get_llm()` 단일 창구를 통한다.

## 예시 실행

### 예시 1 — 정상: 갭분석 → 대체 직군 추천 (level='중')

입력 (`python run.py`, 프론트엔드 이력서 × 백엔드 공고)
```
내 이력서로 이 공고에 지원하면 붙을 수 있을까? https://www.jobkorea.co.kr/Recruit/GI_Read/49637342
```

로그
```
[2e1d6674][step 1] node=agent tool_calls=['load_posting', 'analyze_gap']
[2e1d6674] node=tools tool=load_posting → 공고 조회 OK — ㈜코콤 | 스마트홈 서버 백엔드 설계 및 개발자 채용 건
[2e1d6674] node=tools tool=analyze_gap → 갭분석 결과 level=중 | 충족 ['HTTP (RESTful) API 설계 및 개발 능력'] | 부족 ['Java & Spring Framework ...']
[2e1d6674] route_after_tools: level=중 → auto_search
[2e1d6674] node=auto_search 대체직군='프론트엔드 엔지니어' → 3건
[2e1d6674][step 2] node=agent tool_calls=[]
```

출력 (요약)
```
갭 분석 결과는 중간 수준입니다. 충족: HTTP(RESTful) API 설계 및 개발 능력.
부족: Java & Spring Framework 웹 서비스 개발, C/C++ 및 TCP Socket 기반 서버/클라이언트 개발 경험.

아래는 대체직군인 프론트엔드 엔지니어 관련 공고 3건입니다:
1. 로민 | 프론트엔드 엔지니어 채용 | https://...
2. ㈜넥슨 | [AI본부] 웹 프론트엔드 엔지니어 (인턴) | https://...
3. 솔트웨어㈜ | [경력] AI/LLM 엔지니어 채용 | https://...
```

`meta`: `tools_called=['load_posting','analyze_gap','search_postings']`, `level='중'`

### 예시 2 — Tool 실패: 존재하지 않는 공고 URL

입력 (`python chat.py`)
```
내 이력서로 이 공고 붙을 수 있을까? https://www.jobkorea.co.kr/Recruit/GI_Read/99999999
```

로그
```
[5fc26a11][step 1] node=agent tool_calls=['load_posting', 'analyze_gap']
[5fc26a11] node=tools tool=load_posting → 공고 조회 실패: NOT_FOUND — 해당 URL 공고가 DB에 없음: https://...99999999
[5fc26a11] node=tools tool=analyze_gap → 갭분석 불가: 조회된 공고가 없습니다 — 먼저 공고 URL을 알려주세요.
[5fc26a11][step 2] node=agent tool_calls=[]
```

출력
```
해당 공고의 URL이 잘못된 것 같습니다. 공고를 다시 확인해주시거나 올바른 URL을 제공해주시면 다시 분석해드리겠습니다.
```

**동작 근거**: `load_posting`이 `ToolError`를 반환 → `isinstance(res, Posting)`이 False라 실패 분기 → `current_posting`은 성공 분기에서만 할당되므로 `None` 유지 → 같은 주문서의 `analyze_gap`이 `current_posting is None` 가드에 걸림 → 두 실패 사유가 각각 `ToolMessage`로 대본에 들어가고, 다음 agent 노드가 이를 읽어 사용자에게 전달. **크래시 없음, 환각 없음.**

## 성공 판정 기준 확인 (설계서 §8)

**5개 전부 통과.** 근거는 실행 trace 파일(`traces/samples/`)로 남아 있다.

> 기준 2와 3은 **쌍**이다. 하나만으로는 "관찰이 분기를 결정한다"가 증명되지 않는다 — 항상 검색하는 코드여도 기준 2는 통과하기 때문. **양방향(중/하 → 검색함, 상 → 검색 안 함)이 다 확인돼야** §1·§4의 Agent 정당화가 성립한다.

| # | 기준 | 결과 | 근거 |
|---|---|---|---|
| 1 | 이력서+공고 요청에서 `analyze_gap`이 호출된다 | **통과** | 예시 1 로그: `tool_calls=['load_posting','analyze_gap']` |
| 2 | `level`이 중/하면 이어서 `search_postings`(대체직군)가 호출된다 ★핵심 | **통과** | 예시 1 로그: `route_after_tools: level=중 → auto_search` → `node=auto_search ... → 3건`. 단, 구현상 모델의 tool call이 아니라 `auto_search` 노드가 직접 호출 (설계 변경 항목 참조) |
| 3 | `level`이 상이면 추가 검색 없이 근거만 출력한다 | **통과** | 백엔드 이력서(`합성이력서/이력서_정민준_백엔드.docx`) × 백엔드 공고 → `level='상'`. trace의 `tools_called`가 `['load_posting','analyze_gap']` 2개로 **`search_postings` 미호출**, `auto_search` 노드 항목 없음 (`traces/samples/04`) |
| 4 | 없는 URL이면 `NOT_FOUND`를 반환하고 죽지 않고 안내한다 | **통과** | 예시 2 (위 동작 근거) |
| 5 | 모든 요청이 `max_steps`(10) 이내 종료한다 | **통과 (단 결함 있음)** | 관측된 모든 실행이 step ≤ 2. `MAX_STEPS=1`로 낮춰 강제 발동시킨 결과 정상 차단됨 — 아래 참조 |

### 기준 5 검증에서 발견한 결함 2개 — 둘 다 수정 완료

`MAX_STEPS`를 1로 임시 축소해 종료 조건을 강제 발동시킨 결과 드러난 문제들. **평상시(10)에는 보이지 않으며, 안전장치를 강제로 발동시켜야 나타난다.**

1. **툴 대기 중 종료되면 사용자에게 빈 답변이 갔다.** `reply = final["messages"][-1].content`가 마지막 메시지 내용을 그대로 반환하는데, 툴 주문서(AIMessage with tool_calls)의 `content`는 빈 문자열이기 때문.
   → **수정**: `stop_reason == "max_steps"`이면 중단 안내 문구로 대체. 증상(reply가 빔)이 아니라 원인(stop_reason)을 보고 판단한다.
2. **종료 이유가 잘못 기록될 수 있었다.** `_route_after_agent`가 `max_steps` 검사를 먼저 하므로, 툴이 필요 없어 자연 종료될 요청도 한도에 걸리면 "한도 초과"로 로그된다.
   → **수정**: trace의 `stop_reason`을 **원인(step 카운터)이 아니라 결과(최종 대화의 마지막 메시지)**로 판정. 마지막이 툴 주문서면 `max_steps`, 최종 답변이면 `no_tool_calls`. 검사 순서와 무관해지므로 구조적으로 해결된다.
   → 라우터의 로그 문구 자체는 유지한다. 두 기록은 층이 다르다 — **라우터 로그 = 어느 분기에서 종료됐나(코드 흐름) / `stop_reason` = 왜 끝났나(결과 판정)**.

## 관측(trace)

요청 1건 = trace 파일 1개. `traces/{YYYYMMDD-HHMMSS}-{run_id}.json`에 2층 구조로 저장한다.

- **summary**: `query` · `reply` · `stop_reason` · `total_duration_ms` · `tools_called`
- **steps**: 노드/툴 단위 항목. 공통(`step`, `node`, `started_at`, `duration_ms`) + `detail`(노드별). tools는 **툴마다 항목 1개** — `args`, `ok`, `result`(200자 + `result_len` + `truncated`)

이 구조로 다음에 답할 수 있다: 요청 내용 / 툴 호출 순서 / 각 툴의 인자 / 결과와 에러 / 최종 답변 / 종료 사유 / 전체·단계별 소요 시간.

**기록 원칙 (민감정보 처리)**: **State를 통째로 덤프하지 않고 기록할 필드를 명시적으로 나열한다.** 따라서 `profile`(이력서)은 trace에 기록되지 않는다. 이유는 셋 — ①profile이 매 단계 반복되면 trace를 읽을 수 없게 되고 ②"무엇을 관측할 것인가"를 정하는 설계가 생략되며 ③State 구조가 바뀔 때 trace 포맷이 조용히 따라 바뀐다. 개인정보 보호는 이 원칙의 부수 효과다. 실제 사용자 이력서를 다루게 되면 이 원칙이 그대로 방어선이 된다.

측정 예시(정상 케이스): 전체 10.8초 중 **LLM 호출 4회가 92%**. `analyze_gap`(3,511ms)이 `load_posting`(85ms)의 41배. `search_postings`는 Mock이라 8ms — 실제 RAG 교체 시 비교 기준선.

둘 다 `MAX_STEPS=10`인 평상시에는 드러나지 않으며, 안전장치를 강제 발동시켜야 보인다. 1.0.1 백로그에 등록.

## 설계서와 달라진 점

| 설계서 (§5 '하' 경로) | 실제 구현 | 이유 |
|---|---|---|
| 모델이 Thought로 "갭이 크니 대체 직군을 찾자"고 판단 | **코드가** `level` 값을 보고 `auto_search`로 강제 라우팅 (`_route_after_tools`) | 이 정책은 항상 일어나야 하므로 LLM의 비결정성을 지불하지 않음. 또한 성공 기준 2를 예/아니오로 판정 가능하게 하려면 결정적이어야 함 |
| Thought로 대체 직군명 생성 | `auto_search` 노드 내부의 **별도 LLM 호출** (대본 밖, 스킬 목록만 넣는 일회성 질의) | 대화 대본을 오염시키지 않고 직군명 하나만 얻기 위함 |
| Action으로 `search_postings` 호출 | `auto_search` 노드가 툴 함수를 **직접** 호출 (모델 주문서를 거치지 않음) | 위와 동일. 부작용으로 `meta.tools_called`에는 기록되지만 `node=tools` 로그에는 남지 않음 |

그 외 문제 정의·시나리오·Tool 명세·종료 조건은 설계서를 그대로 유지했다.

## 제품 목표와 로드맵

**1차 목표 — 1.2.0**: VER_2 시나리오 6개가 **멀티턴으로 동작** + **RAG 실물** + **trace로 검증 가능**한 상태.

```
1.0.0  ✅ 단발 요청 처리, 갭분석 + 대체직군 분기, trace 관측 인프라
1.1.0  ✅ 멀티턴 — 대화 맥락 유지, 시나리오 간 유도, posting_registry, HTTP API
1.2.0     RAG 실물 — search_postings Mock 교체 (계약 불변, 몸통만)
────────── 1.2.0 도달 ──────────
이후       비용 최적화 / 가드레일 — 기능이 확정된 뒤에 (trace를 입력으로 사용)
```

### 1.1.0에서 더해진 것

- **멀티턴**: 세션이 대화 맥락을 유지한다. State는 **수명별로 분리** — 세션 영속(`messages`·`profile`·`posting_registry`)과 요청 한정(`current_posting`·`level`·`step`·`tools_called`)을 나누고, 후자는 매 요청 초기화한다. 묵은 `level`이 남으면 대체직군 검색이 엉뚱하게 발동하기 때문.
- **`posting_registry` + `select_posting(ref)`**: 제시한 공고에 세션 전역 `#번호`를 부여해 누적한다. 사용자가 "2번"·"아까 그 공고"라고 하면 **어느 것인지 해석은 모델이, 정확한 공고 인출은 코드가** 한다. 모델이 URL을 텍스트로 베끼다 틀리는 경로를 없앤 것. 같은 공고(URL)는 기존 번호를 재사용한다.
- **HTTP API**: 세션 저장을 서버가 맡고 클라이언트는 `session_id`만 들고 다닌다.

비용·보안을 뒤로 둔 이유: 멀티턴·RAG가 들어가면 토큰 사용 패턴과 공격 표면이 달라지므로, 기능 확정 전 최적화는 두 번 일하게 된다.

## 범위 밖 (1.0.0 기준)과 향후 계획

| 항목 | 1.0.0 현재 | 계획 |
|---|---|---|
| ~~멀티턴 대화~~ | **1.1.0에서 구현 완료** — 세션 기반 맥락 유지, 시나리오 간 유도, #번호 지목 | 세션 저장이 메모리라 서버 재시작 시 소멸(프로토타입). 영속화는 이후 |
| **실제 RAG 검색** | `search_postings`는 naive 키워드 매칭 Mock. 입출력 계약은 고정 | 1.1.0 이후 **직접 구현 예정** (함수 몸통만 교체) |
| **갭분석 품질** | 설계서 §8 보수적 판정 원칙 — **구조적 동작만** 판정. 판정 정확도는 보장하지 않음 | 전체 기능이 안정화된 뒤 점진 개선 (LLM-as-judge 전환 검토 = D16) |
| **HTTP API·UI** | 순수 파이썬 core만 (`run.py` / `chat.py`) | 전체 기능 안정화 시 FastAPI 추가 |
| **이미지 공고 처리** | `need_ocr='Y'` 공고는 검색 후보에서 제외 | 1.1.0 이후 직접 추가 |

## 프로젝트 구조

```
agent/graph.py        LangGraph 본체 (노드·라우터·엣지)
tools/                load_posting · search_postings(Mock) · analyze_gap
schemas/              Pydantic 계약 (profile · posting · tool_io · agent_io)
llm/                  모델 티어 단일 창구 (gateway · config)
preprocess/           이력서 docx → profile 파싱
tests/                checks(계약 검사) · eval(성공 기준) · observe_gap_baseline
run.py / chat.py      스모크 / 대화형 엔트리포인트
sample_data/          공고 JSON DB · 합성 이력서
```

## 스택

Python 3.11 · LangGraph 1.2.9 · LangChain 1.3.14 · Pydantic 2.13 · python-docx
LLM: GMS(OpenAI 호환 엔드포인트)
