# AI Daily Briefing Generator

Google RSS 피드로 뉴스를 수집하고 Claude API로 분석해 HTML 뉴스레터 + 음성 파일을 생성하는 자동화 도구.
GitHub Actions로 매일 아침 6시(KST)에 자동 실행되어 GitHub Pages에 배포됩니다.

## 구조

```
ai_daily_briefing/
├── ai_daily_briefing.py        # 메인 스크립트 (Anthropic Claude)
├── ai_daily_briefing_openai.py # OpenAI 버전
├── briefing_core.py            # 공통 로직 (RSS, 프롬프트, 파싱, TTS, 흐름 짚기)
├── briefing_html.py            # 웹·메일 HTML 렌더러 (매거진 스프레드 디자인)
├── send_email.py               # 구독자 이메일 발송
├── prune_audio.py              # 오래된 mp3 정리 (기본 30일 보관)
├── .github/workflows/
│   └── daily-briefing.yml      # GitHub Actions 자동화
├── docs/                       # GitHub Pages 배포 디렉토리
└── output/                     # 로컬 생성 결과물 (gitignore)
    ├── ai_briefing_YYYY_MM_DD.html
    ├── ai_briefing_YYYY_MM_DD.json
    └── ai_briefing_YYYY_MM_DD.mp3
```

## 빠른 시작

```bash
# 1. 의존성 설치
pip install anthropic feedparser requests

# 2. API 키 설정
export ANTHROPIC_API_KEY="sk-ant-..."

# 3. 실행
python ai_daily_briefing.py

# 4. 결과 확인
open output/ai_briefing_$(date +%Y_%m_%d).html
```

### TTS 음성 파일 생성 (선택)

GCP Cloud Text-to-Speech API Key를 설정하면 MP3 파일이 함께 생성됩니다.

```bash
export GCP_TTS_KEY="AIzaSy..."
python ai_daily_briefing.py
# → output/ai_briefing_YYYY_MM_DD.mp3 생성
# → HTML 우하단에 오디오 플레이어 삽입
```

GCP 콘솔 → APIs & Services → Credentials → API Key 발급 후 Cloud Text-to-Speech API 제한 설정 권장.

## 작동 원리

```mermaid
flowchart TD
    CRON["⏰ cron-job.org → GitHub Actions<br/>매일 KST 06:00"] --> MAIN
    DEV["develop 브랜치 push"] -.-> PREVIEW_WF["Preview 워크플로"]

    subgraph MAIN["ai_daily_briefing.py"]
        direction TB

        subgraph S1["① AI 뉴스"]
            RSS1["RSS 6개 수집<br/>Google News x3, TechCrunch,<br/>VentureBeat, The Verge"]
            FILTER1{"기간 내 기사<br/>5개 이상?"}
            EXPAND1["기간 2배 확장<br/>24h → 48h → 72h"]
            PROMPT1["시스템 프롬프트 생성<br/>+ 최근 7일 기사 목록"]
            CLAUDE1["Claude API<br/>5개 선별 + 분석"]
            RAW1[("raw.txt 저장")]
            RSS1 --> FILTER1
            FILTER1 -- 아니오 --> EXPAND1 --> RSS1
            FILTER1 -- 예 --> PROMPT1 --> CLAUDE1 --> RAW1
        end

        subgraph PARSE["JSON 파싱 parse_news_json"]
            EXTRACT["json 코드블록 추출<br/>또는 중괄호 매칭"]
            FIXSTR["fix_json_string<br/>제어문자, 끝 쉼표 정리"]
            LOAD{"json.loads<br/>성공?"}
            FIXLLM["Claude에 JSON 수리 요청"]
            INJECT["inject_article_urls · resolve_flow_refs<br/>원문 url, 흐름 짚기 검증"]
            EXTRACT --> FIXSTR --> LOAD
            LOAD -- 아니오 --> FIXLLM --> INJECT
            LOAD -- 예 --> INJECT
        end

        FAIL["❌ 파싱 실패<br/>exit 1 → 워크플로 중단"]

        subgraph S2["② TTS (선택)"]
            TTSCHK{"GCP_TTS_KEY<br/>있음?"}
            TTSTXT["낭독 원고 생성<br/>특수문자 제거, 발음 치환"]
            TTSAPI["4900B 청크로 나눠<br/>GCP Wavenet-D 합성"]
            MP3[("mp3 저장")]
            TTSCHK -- 예 --> TTSTXT --> TTSAPI --> MP3
        end

        subgraph S3["③ 국내 IT 기업 동향 (실패해도 계속 진행)"]
            RSS2["Google News KR 5개<br/>M&A, 투자, 인사, 전략, 실적"]
            CLAUDE2["Claude API<br/>5개 선별 + 분석"]
            PARSE2["JSON 파싱 + URL 주입"]
            ITJSON[("it_company json 저장")]
            RSS2 --> CLAUDE2 --> PARSE2 --> ITJSON
        end

        subgraph S4["④ 렌더링"]
            HTML["generate_html (briefing_html)<br/>탭1: AI 브리핑<br/>탭2: IT 동향 또는 빈 화면"]
            OUT[("output/<br/>html, json, mp3")]
            HTML --> OUT
        end

        RAW1 --> EXTRACT
        PARSE -. 최종 실패 .-> FAIL
        INJECT --> TTSCHK
        TTSCHK -- 아니오 --> RSS2
        MP3 --> RSS2
        ITJSON --> HTML
        RSS2 -. 예외 .-> HTML
    end

    OUT --> COPY["output → docs/ 복사<br/>최신본 → docs/index.html"]
    COPY --> PUSH["git commit & push"]
    PUSH --> PAGES["🌐 GitHub Pages"]
    PUSH --> EMAIL["send_email.py<br/>JSON으로 메일 전용 HTML 생성<br/>subscribers.txt 전원 발송"]

    PREVIEW_WF -.-> PREV_OUT["main의 docs/preview/에 배포"]
```

- 별도의 뉴스 API 없이 Google RSS 피드로 수집
- 기사마다 '개발자에게 미치는 영향'·'지금 해볼 것'·'흐름 짚기'를 붙이고, 하단에 '오늘 해볼 것' 체크리스트를 모아 보여줌

## GitHub Actions 자동화

매일 KST 06:00에 외부 스케줄러(cron-job.org)가 `workflow_dispatch` API를 호출해 실행합니다. 설정 방법은 [SCHEDULING.md](SCHEDULING.md) 참고.

저장소 Secrets에 등록 필요:

| Secret | 설명 |
|--------|------|
| `ANTHROPIC_API_KEY` | Claude API 키 (필수) |
| `GCP_TTS_KEY` | GCP TTS API 키 (선택, 없으면 TTS 생략) |
| `GMAIL_ADDRESS` | 발송 Gmail 주소 (이메일 발송 시) |
| `GMAIL_APP_PASSWORD` | Gmail 앱 비밀번호 (이메일 발송 시) |

실행 순서: 브리핑 생성 → docs/ 복사 → 오래된 mp3 정리 → commit & push → 이메일 발송

## 비용

| 항목 | 단가 | 1회 비용 |
|------|------|----------|
| Claude Sonnet 4.6 | $3/$15 per 1M tokens | ~$0.03~$0.05 |
| GCP WaveNet TTS | $16 per 1M chars | ~$0.01 |
| **합계** | | **~$0.04~$0.06 (≈60~90원)** |

월 30회 실행 시 약 1,800~2,700원 수준.

## 커스터마이징

### 뉴스 주제 변경
`collect_and_analyze_news()`의 `system_prompt`를 수정.

### 흐름 짚기 범위
환경변수로 과거 브리핑을 얼마나 읽을지 정합니다 (중복 선별 방지에도 같은 목록을 씁니다).
- `BRIEFING_LOOKBACK_DAYS` (기본 7): 읽어 올 과거 일수
- `BRIEFING_FLOW_CONTEXT` (기본 `title`): `title`은 날짜·카테고리·제목만, `insight`는 시사점 한 줄을 더해 넘김 (입력 토큰 약 3배)

모델이 지목한 과거 기사 번호는 `resolve_flow_refs()`가 아카이브와 대조하고, 없는 번호는 버립니다.

### 디자인
웹·메일 HTML은 `briefing_html.py`에 있습니다. 메일은 Gmail 호환을 위해 표 레이아웃과 인라인 스타일만 씁니다.
메일 본문의 '웹에서 보기' 링크는 `BRIEFING_WEB_URL`(기본 `https://heogong.github.io/ai-daily-briefing/`)로 바꿀 수 있습니다.

### mp3 보관 기간
매일 실행 때 `prune_audio.py`가 `docs/`(staging/, preview/ 포함)의 `ai_briefing_YYYY_MM_DD.mp3` 중 오늘 포함 최근 N일치만 남기고 지웁니다. 날짜는 파일명 기준(KST)입니다.
mp3가 없어진 지난 페이지에서는 오디오 플레이어를 걷어내고, 기사 본문은 그대로 둡니다.
- 저장소 변수(Settings → Secrets and variables → Actions → Variables) `AUDIO_RETENTION_DAYS`로 일수를 바꿀 수 있습니다 (기본 30).
- 로컬 확인: `python prune_audio.py --dry-run`

이 정리는 `docs/` 크기만 줄입니다. 이미 커밋된 mp3는 git 이력에 남아 있어 저장소(.git) 크기는 줄지 않습니다.

### TTS 목소리 변경
`generate_tts_audio()`의 `voice.name` 수정:
- `ko-KR-Wavenet-A` ~ `ko-KR-Wavenet-D` (남/여 4종)

### 모델 변경
- `claude-sonnet-5-5`: 기본 추천 (가성비)
- `claude-opus-5-5`: 더 깊은 분석 (비용 ~5x)
- `claude-haiku-4-5`: 비용 최소화
