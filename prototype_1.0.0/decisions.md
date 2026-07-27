# 결정 로그 — Prototype 1.0.0

> "무엇을 **왜** 정했나"를 날짜순으로 남긴다. 나중 세션/다음 사람이 되돌리지 않게 하는 컨텍스트.
> 새 결정은 맨 위에 추가한다. 뒤집힌 결정은 지우지 말고 "→ 이후 변경" 줄로 잇는다.

---

## 2026-07-26 — 개발 방법론·아키텍처 결정

### D1. 바이브코딩 플레이북을 우리 프로젝트용으로 재단
- **결정:** 개발자 참고용 `VIBE-CODING-PLAYBOOK.md`(웹/Spring·Vue 브라운필드 전제)를 그린필드 Python+LLM Agent용으로 취사선택 → `agent_ver_VIBE-CODING-PLAYBOOK.md` 작성.
- **왜:** 원본의 ERD·HTTP 규격·빌드(Gradle/npm)는 우리와 안 맞음. AGENTS.md+tasks 규약·기각 취소선·검증 체크리스트는 유용.

### D2. 실행 형태 = 서버 없는 파이썬 core (FastAPI 후순위)
- **결정:** 프로토타입은 `python run.py`로 도는 순수 파이썬 core. **FastAPI는 마지막 태스크**로 미룸.
- **왜:** Agent 로직 돌리는 데 서버 불필요 — LLM은 우리가 **클라이언트로 외부 호출**. 서버는 Java 백엔드(타 부서)가 우리를 부를 때만 필요. core를 먼저 완성하면 서버·HTTP 변수가 안 껴서 버그 출처가 깨끗함.
- **연결고리:** `run_agent()`가 처음부터 `{reply, meta:{scenario, tools_called[], level}}`를 반환 → 나중 FastAPI는 이걸 봉투에 감싸기만 하면 됨(공짜) + 성공판정도 이 meta로 검증.

### D3. 기능 모듈화 = 장애 격리선
- **결정:** `agent/ · tools/(파일1개=툴1개) · preprocess/ · llm/ · schemas/ · api/(후순위)`. 에러 봉투에 `source` 필드 추가.
- **왜:** 문제 터졌을 때 어느 모듈인지 즉시 갈리게. ReAct 구조와 자연스럽게 맞음.
- **주의:** 과분할 금지(~6~7 모듈). 장애 격리선을 넘는 분할은 오히려 추적을 어렵게 함.

### D4. 정적 모델 티어 매핑 (런타임 동적선택 ❌)
- **결정:** 단계(모듈)별로 필요 성능에 맞는 모델을 **구현 시 고정 배치.** `llm/` 창구가 단일 관리.
  - cheap: 라우팅·응답생성 / mid: 구조화추출·요건추출 / strong: 항목매칭·대체직군 Thought
- **왜:** 비용·속도 최적화하되, 런타임 난이도 자동감지는 또 하나의 불확실한 LLM 호출 + 테스트 불가 → 정적 매핑이 90% 이득을 10% 리스크로.
- **미확정(구현 태스크에서):** LLM 프레임워크(LangChain 등), 정확한 모델 ID/프로바이더. cheap 티어라도 structured output 지원 필수.

### D5. 진행 기록 폴더 신설
- **결정:** `Agent_Test/prototype_1.0.0/`에 결정로그(이 파일)·README(인덱스)·tasks/ 운영. 코드는 Agent_Test 루트.
- **왜:** 진행상황을 코드와 분리해 추적. "결정 서술" vs "태스크 계약"을 구분.

### D6. 문서 3종 존재의의·권위 확정 (코딩 = AGENTS.md만 참조)
- **결정 — 각 문서 역할:**
  - `agent 설계 명세서/agent_prototype_1.0.0.md` = **설계 확정 스냅샷(정본).** 툴 정의·시나리오·profile 스키마·시스템 구조·RAG 계약.
  - `ai-agent-repo/week-6/design.md` = **week-6 과제 제출물.** 과제 템플릿(§5·§6·§7)이 강제해 담긴 구체 디테일(에러코드·공고 JSON 샘플/경로·예외흐름·T/A/O trace)은 현재 여기가 임시 유일 출처.
  - `AGENTS.md`(생성 예정) = **구현 규약(코딩 헌법).** **코딩 중 LLM이 참조하는 유일 문서.**
- **권위:** 설계 개념 충돌 → 스냅샷 우선 / 구현 디테일 충돌 → AGENTS.md 우선.
- **흡수 규칙:** AGENTS.md 작성 시 design.md의 개발 조각을 이식하되, **"프로토타입 1.0.0에 진짜 필요한가"로 게이팅** 후에만 이식. 이식된 것은 AGENTS.md가 정본, design.md 사본은 과제용으로 **동결**.
- **이식 후보 사전판정(프로토타입 필요성):**
  - 에러 반환 계약(특히 `NOT_FOUND`) → **필요** (성공기준4·크래시 방지). `{error, source, detail}` 봉투로.
  - 공고 JSON 필드/데이터 경로 → **필요** (load_posting·analyze_gap가 실제 소비).
  - 예외흐름: URL 없음 → **필요** / 이력서 빈약 시 추가질의 → 싱글턴이라 **단순화·유보 검토**.
  - T/A/O trace 예시 → **코드 이식 대상 아님.** 태스크08(성공판정) 작성 시 참조 오라클로만.
- **별건(유보):** design.md §8·§9 마무리, week-6 제외 버전 파생.
- **왜:** 문서 역할 중복 제거 + "코딩 = AGENTS.md 하나만" 단순 규칙 확립 → LLM이 어느 문서 볼지 헷갈릴 여지 제거.

### D7. 프레임워크 = LangGraph, 프로바이더 = OpenAI 계열(GMS 경유) — D4 프로바이더 확정
- **오케스트레이션:** **LangGraph** (LangChain 위에 얹는 그래프). 노드 안에서 LangChain `ChatModel`·`with_structured_output`·tool 사용.
  - **왜:** 우리 Agent 핵심(`level 상/중/하 → 다음 행동`)을 **결정적 conditional edge**로 표현 → 성공기준 2·3이 "그 엣지를 탔는가"로 바로 판정(구조적 판정 철학과 일치). 노드=모듈(D3). max_steps·State 내장. 학습가치(에이전트 표준). 램프 있으나 우리 에이전트는 분기가 본질이라 값을 뽑음.
  - 분기는 **LLM 재량이 아니라 규칙** → conditional edge로 못박아 테스트 가능. (구체 그래프는 task 07)
- **프로바이더:** **OpenAI 계열 단일**, **GMS(SSAFY Gen AI 통합 게이트웨이) 경유.** → **D4의 "Claude 계열(예시)"를 이걸로 대체·확정.**
  - GMS = base_url만 바꿔 OpenAI/Gemini/Claude를 한 키로 호출하는 프록시. 인증 `Authorization: Bearer $GMS_KEY`, base_url `https://gms.ssafy.io/gmsapi/api.openai.com/v1`. **GMS_KEY는 환경변수(하드코딩 금지).**
  - **왜 OpenAI:** ① GMS+LangChain 데모 경로 그대로(`init_chat_model(model_provider="openai")`+`OPENAI_API_BASE`) 즉시 동작 ② structured output 신뢰도 최강(파싱 척추) ③ cheap 티어 1~2크레딧(Claude 최저 Haiku=10) ④ 단일 base_url 단순(D4 취지).
- **티어 매핑 시작안(정적, `llm/` 창구, task 02 확정):** cheap=`gpt-4o-mini`(2) / mid=`gpt-4.1-mini`(4) / strong=`gpt-4.1`(16)~`gpt-5`(20).
- **게이트(task 02):** GMS+LangChain에서 `with_structured_output` 실동작 확인, 정확한 model 문자열·크레딧 상한 확정.

### D8. 개발 환경 확정 (2026-07-26, task 01 중)
- **Python 3.11.9 + venv(`.venv`, 커밋 제외).** 의존성 = **`requirements.txt`(버전 핀, 커밋)** — 전체 스택 한 번에 설치(A안).
- 핀: pydantic 2.13.4 / langgraph 1.2.9 / langchain 1.3.14 / langchain-openai 1.4.1 / python-docx 1.2.0 / python-dotenv 1.2.2.
- `.env`(GMS_KEY·OPENAI_API_BASE)는 커밋 제외, `.env.example`만 커밋 예정(task 02~).
- **왜:** 격리·재현성. **AGENTS §0·§8이 `requirements.txt`를 환경 단일 출처로 참조** → 매 세션 LLM이 환경(3.11·이 스택)을 인지하고 코드 작성.

### D9. 라우팅 = LLM 동적 계획으로 확정 (AGENTS §5.2 교정, 2026-07-27)
- **결정:** 입구 라우팅은 **LLM이 자연어 쿼리를 읽고 툴을 동적으로 계획**(ReAct, 정본 §4). 고정 시나리오 규칙 분류 아님. 6 시나리오는 **행동 지침 + 테스트 케이스**로 존속(하드코딩 분기 아님).
- **하이브리드:** **입구 라우팅 = 동적(LLM)** / **level 상·중·하 분기(§5.3) = 결정적 규칙(워크플로우) 유지.** → D7의 "level 분기=결정적 edge"는 그대로 유효(정정 아님).
- **경위(교훈):** AGENTS §5.2가 소스 모순(정본 §4 ReAct ↔ §6.4 "라우팅=워크플로우")을 규칙 쪽으로 **조용히 봉합**해 "명시적 감지(플래그+정규식)"로 서술 → 실제 의도(동적)와 충돌해 교정. 재발방지 feedback 메모리화([[surface-ambiguity-not-silent-resolve]]).
- **⟨task 07 게이트⟩:** 동적 계획 ↔ 결정적 level 분기의 그래프 결합 방식. 성공기준 1·4(호출 여부)는 LLM 의존이 되므로 문구 다듬기.

### D10. load_posting 반환 = Posting(타입 객체) + URL 정확 일치 (task 04, 2026-07-27)
- **결정:** `load_posting(url)` 성공 시 **`Posting`(Pydantic)** 반환, 실패 시 `ToolError(NOT_FOUND)`. URL은 **정확 일치**.
- **경위(교훈 적용):** 설계(정본 §4.3 / AGENTS §4.1)는 "공고 JSON 1건(원본), 구조화 안 함"으로 **dict에 가깝게** 서술 → 반환 타입은 설계에 **미결정**이었음("기존에 Posting으로 정함"은 사실 아님, 문서 재확인으로 밝힘). 이번에 **새로 Posting 채택**: 파이프라인 전부 Pydantic이라 타입 안전 + `search_postings`도 `ScoredPosting(Posting)`이라 일관. 내용 동일·`.model_dump()`로 dict 복원 가능 → "구조화 안 함" 취지 위배 아님.
- **범위 밖:** URL 정규화(슬래시·http/https), 데이터팀 실제 DB 연동 → 백로그/외부.

### D11. task 07 아키텍처 = B (tool-calling ReAct + 결정적 level 엣지) — D9 게이트 해소 (2026-07-27)
- **결정:** LangGraph 아키텍처를 **A(순수 ReAct) / B(tool-calling + 결정적 edge) / C(LLM 라우터 + 결정적 edge)** 중 **B** 채택.
- **B 구조:** `agent`(LLM bind_tools — 툴 동적 선택) ↔ `tools` 루프 + **analyze_gap 직후 조건 엣지**(코드가 level 관찰 → 중/하면 `auto_search`로 search 강제, 상이면 종료로). = **동적 라우팅 + 결정적 level 분기.**
- **왜 B (A/C 아님):**
  - **agent다움**: LLM이 툴을 동적으로 운전(A와 동급) → D9 "동적 계획"에 최상 충실. C는 입구만 LLM이라 워크플로우처럼 보임.
  - **결정적 level 분기**: 성공기준 2·3(중/하→search)이 안정(A는 게이트도 LLM이라 search 건너뛸 위험).
  - **design.md agent 기준 충족**(§1 "관찰에 따라 결정" / §4 "Thought로 대체직군"): B에서 관찰-의존 흐름·Thought(대체직군 LLM 생성) 온전. 코드로 굳힌 건 "중/하→search" **이진 스위치뿐** — design도 이를 "(나뉘어진 워크플로우 툴)"로 인정한 부분.
  - **반전**: A의 "게이트까지 LLM 자유"는 agent다움이 아니라 **설계 의도(중/하→검색) 위반 리스크**. B가 그 의도를 결정적으로 보장 = 더 충실.
- **비용(감수):** 툴을 LLM이 부르므로 `@tool`/스키마 래핑 + 결과(Pydantic)→문자열 직렬화 필요(구조화 결과는 State에 별도 보관해 조건엣지·meta에 사용).
- **해소:** D9의 ⟨task 07 게이트⟩(동적↔결정적 결합 방식) = 이 D11로 확정. (D7의 "level 분기=결정적 edge"와도 정합)

### D12. 싱글턴 재확정 + 직접 테스트 기반 개선 (2026-07-27, task 07 후)
- **싱글턴 재확정(A)**: 대화형 직접 테스트(chat.py)에서 되묻기("네가 추천한 공고")·맥락 기억 불가 마찰을 겪었으나, 프로토타입은 **싱글턴(one-shot) 유지**(D1·설계 §9). 멀티턴은 **테스트로 동기부여된 명확한 다음 업그레이드**(백로그). 코어(툴·루프·분기)는 이미 검증됨.
- **6 시나리오 one-shot 전부 검증**: S1 추천 / S2 공고정리 / S3 갭분석+분기 / S4 직군검색 / S5 일상 안내 / S6 거절 + 실패(없는 URL·이미지 공고) 모두 정상.
- **직접 테스트 기반 개선 3건**(task 07 후속 커밋):
  - 실패 원인 명확화(공고없음/이미지공고/이력서없음 구분, ToolError detail 전달) `86e18c2`
  - S2 공고정리: load_posting 요약에 본문 발췌 → LLM이 실제 내용 요약 `d17f50f`
  - 공고 제시 시 URL 포함(추천·검색·대체직군) → 싱글턴 마찰 완화 `1e2883f`
- **잔여 약점(스코프 내)**: S1 추천 품질 = mock RAG 얕음. 실제 RAG 교체로 해결(계약 불변).

### D13. FastAPI(task 09) → 고도화 단계로 연기, 1.0.0 개발 완결 (2026-07-27)
- **결정:** **FastAPI(HTTP 노출·Java 연결)를 프로토타입 1.0.0 범위에서 제외, 고도화 이후로 연기.** core·검증은 완료됨.
- **근거:** 서버는 **실제 Java 백엔드 통합 시점에 얇게** 씌우면 됨(D2). 지금 급하지 않고, core가 로컬(`run.py`·`chat.py`)에서 완전히 동작·검증됨.
- **결과:** 프로토타입 1.0.0 **개발·검증 완결**(task 01~08·10). 검사 19/19, Eval 8케이스 3/3, 수동 S1~S4 + 성공기준 5개 런타임 시연.
- **고도화 백로그**: → D14 버전별 로드맵으로 정리.

### D14. 버전별 로드맵 확정 + 문서 위계 재확인 (2026-07-27)
- **1.0.0 (완결)**: 싱글턴 · 이력서 1건 · 텍스트 공고. 코어+검증 완료.
- **1.0.1 (고도화 — 기존 구조 유지)**: *"여러 입력·다양 케이스에도 잘 도나"*
  - 다중 입력 강건화(여러 **텍스트** 이력서 · 다양한 자연어 케이스 → 올바른 시나리오 라우팅 검증·강건화)
  - `analyze_gap` 매칭 정교화(동의어·연차) 시작 · **mock 검색 품질 개선**
  - 싱글턴 등 1.0.0 구조 + **텍스트 이력서 가정 유지**(AGENTS §0)
- **1.1.0 (구조 진화)**: 멀티턴 대화 상태 · Agent Eval 심화(품질 — LLM-judge/정답셋) · `analyze_gap` 정교화 **지속**
- **후순위(far)**: FastAPI(Java 연결)
- **유보(계획 아님)**: **표 이력서 파싱** — "표 없는 텍스트 이력서 가정"(AGENTS §0·task03)을 벗어날 필요가 생길 때만. 우선순위 낮음.
- **우리 스코프 밖**: 실제 RAG 구현(RAG팀) · OCR 이미지공고(데이터팀/크롤러). ※ mock 검색 개선은 우리(1.0.1)
- **문서 위계 재확인(D6)**: 로드맵·결정 단일 출처 = 이 decisions + checkpoints(**우리 기록**). 설계 개념 원출처 = **정본 `agent_prototype_1.0.0.md` §8**. **week-6 `design.md`는 과제 제출물이라 우리 활동 문서에서 인용하지 않는다**(배경 참고일 뿐).
  - 축 분리: 표파싱=이력서 파서(**유보**, 텍스트 가정) / analyze_gap 정교화=분석 알고리즘(1.0.1~1.1.0 **지속**) / OCR=공고 데이터(**우리 밖**).

---

## (이전 설계 확정 — 요약, 상세는 설계 명세서)
- 툴 3개 고정(`analyze_gap`·`search_postings`·`load_posting`), Thought는 툴 아님(대체직군·공고정리).
- Agent 정당화 = 시나리오 3의 관찰 기반 tool 체인(level 상/중/하 → 다음 행동).
- 싱글턴(멀티턴 범위 밖), ReAct, max_steps=10.
- profile 스키마 = `_UserProfileRead` 10필드(중심 계약). search_postings = mock(계약만 고정).
