"""
briefing_core.py — AI Daily Briefing 공통 로직
================================================
API 클라이언트에 의존하지 않는 모든 공통 코드:
  - RSS 수집 / 기사 파싱
  - 시스템 프롬프트 빌더
  - JSON 파싱 (fix_fn 주입 방식)
  - TTS 생성
  - HTML 렌더링 (briefing_html.py 위임)
"""

import feedparser
import json
import requests
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path


# ============================================================
# 설정
# ============================================================
MAX_TOKENS = 12000  # 개발자 영향·흐름 짚기 필드가 늘어 여유를 둔다 (실제 사용량만 과금)
MAX_FETCH_HOURS = 72  # 기사 부족 시 수집 기간 확장 상한 (24h → 48h → 72h)
OUTPUT_DIR = Path("output")
KST = timezone(timedelta(hours=9))
RSS_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


# ============================================================
# 날짜 / 시간 유틸
# ============================================================
def _kst_now() -> datetime:
    return datetime.now(tz=KST)


def get_news_window_str() -> str:
    now = _kst_now()
    since = now - timedelta(hours=24)
    return (f"{since.strftime('%Y년 %m월 %d일 %H:%M')} ~ "
            f"{now.strftime('%Y년 %m월 %d일 %H:%M')} (KST)")


def get_today_str() -> str:
    now = _kst_now()
    weekdays = ["월", "화", "수", "목", "금", "토", "일"]
    return f"{now.strftime('%Y.%m.%d')} ({weekdays[now.weekday()]})"


def get_file_date() -> str:
    return _kst_now().strftime("%Y_%m_%d")


# ============================================================
# Step 1: RSS 피드 수집
# ============================================================
def _rss_feeds_with_date() -> list[str]:
    yesterday = (_kst_now() - timedelta(hours=24)).strftime("%Y-%m-%d")
    return [
        f"https://news.google.com/rss/search?q=artificial+intelligence+LLM+after:{yesterday}&hl=en&gl=US&ceid=US:en",
        f"https://news.google.com/rss/search?q=OpenAI+Anthropic+Google+Gemini+after:{yesterday}&hl=en&gl=US&ceid=US:en",
        f"https://news.google.com/rss/search?q=인공지능+AI+LLM+after:{yesterday}&hl=ko&gl=KR&ceid=KR:ko",
        "https://techcrunch.com/tag/artificial-intelligence/feed/",
        "https://venturebeat.com/ai/feed/",
        "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    ]


def _it_company_rss_feeds_with_date() -> list[str]:
    yesterday = (_kst_now() - timedelta(hours=24)).strftime("%Y-%m-%d")
    return [
        f"https://news.google.com/rss/search?q=국내+IT+기업+M%26A+인수합병+after:{yesterday}&hl=ko&gl=KR&ceid=KR:ko",
        f"https://news.google.com/rss/search?q=스타트업+투자+펀딩+시리즈+after:{yesterday}&hl=ko&gl=KR&ceid=KR:ko",
        f"https://news.google.com/rss/search?q=IT+기업+경영+인사+CEO+after:{yesterday}&hl=ko&gl=KR&ceid=KR:ko",
        f"https://news.google.com/rss/search?q=테크+기업+사업+전략+확장+after:{yesterday}&hl=ko&gl=KR&ceid=KR:ko",
        f"https://news.google.com/rss/search?q=국내+IT+기업+실적+시장동향+after:{yesterday}&hl=ko&gl=KR&ceid=KR:ko",
    ]


def _parse_entry_date(entry) -> datetime | None:
    for attr in ('published_parsed', 'updated_parsed', 'created_parsed'):
        val = getattr(entry, attr, None)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc)
            except Exception:
                continue
    return None


def _fetch_from_feeds(feeds: list[str], max_hours: int, retry_fn) -> list:
    """공통 RSS fetch 로직. retry_fn 은 max_hours 를 받아 재귀 호출하는 함수."""
    cutoff = _kst_now() - timedelta(hours=max_hours)
    articles = []
    seen_titles: set[str] = set()

    for url in feeds:
        try:
            try:
                resp = requests.get(url, headers={"User-Agent": RSS_USER_AGENT}, timeout=15)
            except requests.exceptions.SSLError:
                resp = requests.get(url, headers={"User-Agent": RSS_USER_AGENT}, timeout=15, verify=False)
            feed = feedparser.parse(resp.content)
            status = getattr(feed, 'status', 0)
            total = len(feed.entries)

            if status not in (0, 200, 301, 302) and status != 0:
                print(f"   ⚠️ HTTP {status}: {url[:60]}")
                continue

            within = 0
            no_date = 0
            for entry in feed.entries:
                published = _parse_entry_date(entry)

                if published is None:
                    # 발행일을 알 수 없으면 기간 필터를 적용할 수 없으므로 제외
                    no_date += 1
                    continue
                if published < cutoff:
                    continue
                within += 1
                pub_str = published.astimezone(KST).strftime('%Y-%m-%d %H:%M KST')

                title = entry.get('title', '').strip()
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)

                summary = entry.get('summary', entry.get('description', ''))
                summary = re.sub(r'<[^>]+>', '', summary).strip()[:400]

                articles.append({
                    'title': title,
                    'summary': summary,
                    'link': entry.get('link', ''),
                    'published': pub_str,
                    'source': feed.feed.get('title', url.split('/')[2]),
                })

            print(f"   {url.split('/')[2][:40]:40s} 전체:{total:3d} | {max_hours}h이내:{within:3d} | 날짜없음:{no_date:2d}")

        except Exception as e:
            print(f"   ⚠️ RSS 피드 오류 ({url[:60]}): {e}")

    articles.sort(key=lambda x: x['published'], reverse=True)

    if len(articles) < 5 and max_hours < MAX_FETCH_HOURS:
        extended = min(max_hours * 2, MAX_FETCH_HOURS)
        print(f"   ⚠️ 기사 부족 ({len(articles)}개) → {extended}시간으로 범위 확장 재시도")
        return retry_fn(max_hours=extended)

    return articles


def fetch_rss_articles(max_hours: int = 24) -> list:
    return _fetch_from_feeds(_rss_feeds_with_date(), max_hours, fetch_rss_articles)


def fetch_it_company_articles(max_hours: int = 24) -> list:
    return _fetch_from_feeds(_it_company_rss_feeds_with_date(), max_hours, fetch_it_company_articles)


def format_articles_text(articles: list) -> str:
    text = ""
    for i, a in enumerate(articles, 1):
        text += f"\n[{i}] {a['published']} | {a['source']}\n제목: {a['title']}\n요약: {a['summary']}\n"
    return text


ARCHIVE_DIR = Path("docs")
# 중복 선별 방지와 '흐름 짚기'에 함께 쓰는 과거 브리핑 범위 (일). 환경변수로 조정 가능.
RECENT_COVERAGE_DAYS = int(os.environ.get("BRIEFING_LOOKBACK_DAYS", "7"))
# 과거 기사마다 넘길 정보: title(제목·날짜·카테고리, 기본) | insight(시사점 한 줄 추가, 입력 토큰 약 3~4배)
FLOW_CONTEXT = os.environ.get("BRIEFING_FLOW_CONTEXT", "title").strip().lower()

FRESHNESS_RULES = (
    "신선도 규칙 (반드시 지킬 것):\n"
    "- 기사 등록일이 최근이어도, **수집 기간 이전에 이미 발표·보도된 사안**을 다룬 후속 리뷰·사용기·분석·재정리 기사는 선별하지 마세요.\n"
    "- 수집 기간 안에 **새로 발표되거나 처음 발생한 사건**을 최우선으로 선별하세요.\n"
    "- 아래 '최근 브리핑에서 이미 다룬 뉴스'와 같은 사안은 제외하세요. "
    "단, 가격 확정·출시일 발표·규제 결정처럼 **실질적으로 새로운 사실**이 나온 경우에만 포함하고, "
    "이때 제목과 본문에서 새로 바뀐 점을 중심으로 쓰세요.\n"
)


def load_recent_index(prefix: str = "ai_briefing", days: int = RECENT_COVERAGE_DAYS) -> list[dict]:
    """최근 N일 브리핑 아카이브(output/, docs/)의 기사 목록.

    각 항목: ref('MMDD-번호'), date(date), category, title, insight, page(해당일 HTML 파일명)
    """
    today = _kst_now().date()
    index = []
    for offset in range(1, days + 1):
        d = today - timedelta(days=offset)
        stem = f"{prefix}_{d.strftime('%Y_%m_%d')}"
        for base in (OUTPUT_DIR, ARCHIVE_DIR):
            path = base / f"{stem}.json"
            if not path.exists():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                break
            for i, item in enumerate(data.get("news", []), 1):
                title = item.get("title", "").strip()
                if not title:
                    continue
                index.append({
                    "ref": f"{d.strftime('%m%d')}-{item.get('number', i)}",
                    "date": d,
                    "category": item.get("category", "").strip(),
                    "title": title,
                    "insight": re.sub(r"\*\*", "", item.get("insight", "")).strip(),
                    "page": f"{prefix}_{d.strftime('%Y_%m_%d')}.html",
                })
            break
    return index


def build_recent_coverage_text(prefix: str = "ai_briefing", days: int = RECENT_COVERAGE_DAYS) -> str:
    """중복 선별 방지 + 흐름 짚기용 과거 기사 목록 (ref로 지목할 수 있게 번호를 붙인다)."""
    lines = []
    for it in load_recent_index(prefix, days):
        line = f"- [{it['ref']}] {it['date'].strftime('%m/%d')} · {it['category']} · {it['title']}"
        if FLOW_CONTEXT == "insight" and it["insight"]:
            line += f"\n    시사점: {it['insight'][:160]}"
        lines.append(line)
    if not lines:
        return ""
    return ("최근 브리핑에서 이미 다룬 뉴스 (중복 선별 금지 · 흐름 짚기에서 [번호]로 지목):\n"
            + "\n".join(lines) + "\n")


def build_freshness_block(prefix: str = "ai_briefing") -> str:
    return FRESHNESS_RULES + "\n" + build_recent_coverage_text(prefix)


def resolve_flow_refs(news_data: dict, prefix: str = "ai_briefing") -> dict:
    """모델이 지목한 과거 기사 ref를 실제 아카이브와 대조해 '흐름 짚기' 타임라인으로 바꾼다.

    입력(모델 출력): flow = {"summary", "refs": [{"ref", "label"}], "today": "오늘 단계 라벨"}
    출력(저장·렌더링): flow = {"summary", "steps": [{"date", "title", "page"}..., {"date", "title", "now": True}]}
    아카이브에 없는 ref는 버리고, 남는 과거 단계가 없으면 flow 자체를 지운다 (없는 과거를 지어내지 않게).
    """
    index = {it["ref"]: it for it in load_recent_index(prefix)}
    today = _kst_now()
    for item in news_data.get("news", []):
        flow = item.get("flow")
        if not isinstance(flow, dict):
            item.pop("flow", None)
            continue
        steps, seen = [], set()
        for r in flow.get("refs") or []:
            ref = str((r or {}).get("ref", "")).strip().strip("[]") if isinstance(r, dict) else str(r).strip("[] ")
            hit = index.get(ref)
            if not hit or ref in seen:
                continue
            seen.add(ref)
            label = (r.get("label") if isinstance(r, dict) else "") or hit["title"]
            steps.append({"date": hit["date"].strftime("%m/%d"), "title": label.strip(),
                          "page": hit["page"], "_d": hit["date"]})
        steps.sort(key=lambda x: x.pop("_d"))
        steps = steps[-3:]
        summary = str(flow.get("summary", "")).strip()
        if not steps or not summary:
            item.pop("flow", None)
            continue
        steps.append({"date": today.strftime("%m/%d"),
                      "title": str(flow.get("today") or item.get("title", "")).strip(), "now": True})
        item["flow"] = {"summary": summary, "steps": steps}
    return news_data


def inject_article_urls(news_data: dict, articles: list) -> dict:
    """article_ref 번호를 이용해 url 필드에 원본 링크를 주입한다."""
    for item in news_data.get("news", []):
        ref = item.pop("article_ref", None)
        if isinstance(ref, int) and 1 <= ref <= len(articles):
            item["url"] = articles[ref - 1]["link"]
        else:
            item.setdefault("url", "")
    return news_data


# ============================================================
# Step 2: 시스템 프롬프트 빌더
# ============================================================
def build_ai_briefing_prompt(today: str) -> str:
    return f"""당신은 AI 산업 전문 뉴스레터 에디터입니다.
오늘은 {today}입니다.

대상 독자:
- AI에 관심은 있지만 너무 바빠서 뉴스를 못 보는 직장인, 특히 현업 개발자
- 기술적 깊이보다는 "그래서 나한테 뭐가 달라지는데?"를 궁금해하는 사람

뉴스 선별 기준 (중요도 순):
1. 새로운 AI 모델/제품 출시 (GPT, Claude, Gemini 등)
2. 빅테크의 AI 전략 변화 (구조조정, 투자, 인수합병)
3. AI가 실제 업무/산업에 미치는 영향
4. AI 규제/정책 변화
5. AI 연구 브레이크스루

각 뉴스에 반드시 포함할 것:
- 카테고리 태그 (모델 릴리스 / 제품 업데이트 / 일자리·사회 / 산업 동향 / 글로벌 이슈 중 택1)
- 제목 (한국어, 임팩트 있게)
- 본문 요약 (2~3문단, 핵심 숫자/사실 포함)
- 시사점: 업계 전반에 어떤 변화를 의미하는지, 독자가 알아야 할 맥락 (특정 회사 관점 아닌 해당 뉴스 시사점)
- 개발자에게 미치는 영향: 이 뉴스로 현업 개발자(백엔드·프론트엔드·데이터·인프라)의 일에서 실제로 달라지는 것
- 지금 해볼 것: 개발자가 오늘 30분 안에 해볼 수 있는 구체적인 행동 1가지
- 흐름 짚기: 최근 브리핑 목록에 이 뉴스와 이어지는 기사가 있을 때만, 그 흐름

최종 출력 형식 (반드시 이 JSON 형식으로):
```json
{{
  "date": "{today}",
  "one_liner": "오늘의 AI를 한 문장으로 요약",
  "news": [
    {{
      "number": 1,
      "category": "모델 릴리스",
      "title": "뉴스 제목",
      "body": "본문 요약. 핵심 키워드는 **별표두개**로 강조. 큰따옴표 대신 작은따옴표 사용.",
      "note": "기사 정보의 한계·추가 확인 필요 사항이 있을 때만 1문장 (없으면 빈 문자열)",
      "insight": "이 뉴스가 업계 전반에 미치는 의미와 맥락",
      "dev_tag": "[바로 써보기]",
      "dev_impact": "개발자의 일에서 달라지는 것 2~3문장. 핵심은 **별표두개**로 강조 가능",
      "dev_try": "오늘 해볼 구체적 행동 1문장 (~보기, ~하기로 끝냄)",
      "flow": {{
        "summary": "과거 기사들과 이어 보면 보이는 흐름 1문장",
        "refs": [
          {{"ref": "1203-1", "label": "그 기사를 25자 안팎으로 줄인 라벨"}}
        ],
        "today": "오늘 뉴스를 25자 안팎으로 줄인 라벨"
      }},
      "article_ref": 3,
      "source": "출처명 (예: TechCrunch, VentureBeat, Google News)"
    }}
  ],
  "takeaways": [
    "핵심 테이크어웨이 1 (**별표두개**로 강조 가능)",
    "핵심 테이크어웨이 2",
    "핵심 테이크어웨이 3"
  ]
}}
```

중요 규칙:
- JSON 문자열 값 안에서 큰따옴표(")를 절대 사용하지 마세요. 작은따옴표(')를 쓰세요.
- HTML 태그를 사용하지 마세요. 강조는 **별표두개**만 사용하세요.
- JSON이 유효한지 반드시 확인 후 출력하세요.
- article_ref 는 해당 뉴스의 원본 기사 번호([1], [2], ... 형식)를 정수로 입력하세요.
- body에는 기사에서 확인된 사실만 쓰세요. '제목과 짧은 요약만 확인되어', '세부 내용은 원문 확인이 필요합니다', '구체적인 내용은 알려지지 않았습니다'처럼 정보 출처의 한계나 추가 확인 필요성을 언급하는 문장은 body·insight에 절대 쓰지 말고, 꼭 필요할 때만 note 필드에 1문장으로 작성하세요.

개발자 섹션 규칙:
- dev_tag는 [바로 써보기] [공부해 둘 것] [주의] [지켜보기] 중 1개.
  바로 써보기=오늘 써 볼 수 있는 도구·API, 공부해 둘 것=곧 필요해질 개념·기술, 주의=비용·보안·라이선스·계약 위험, 지켜보기=아직 영향이 불확실한 변화.
- dev_impact는 기사 사실에 근거해 쓰고, 과장하거나 기사에 없는 기능·수치를 지어내지 마세요.
- dev_try는 특정 회사 내부 사정을 가정하지 말고 누구나 할 수 있는 행동으로 쓰세요. URL, 설치 명령어, 패키지 이름을 지어내지 마세요.
- 개발과 거리가 먼 뉴스(규제·인사 등)라도 개발자가 챙길 점(데이터 처리 기준, 로그, 비용 등)을 찾아 쓰되, 억지로 연결하지 마세요.

흐름 짚기 규칙:
- refs의 ref는 사용자 메시지의 '최근 브리핑에서 이미 다룬 뉴스' 목록에 있는 [번호]만 그대로 쓰세요. 목록에 없는 번호를 만들지 마세요.
- 같은 주제·회사·기술로 실제로 이어지는 과거 기사만 1~2개 고르세요. 억지로 연결해야 하면 flow를 빈 객체 {{}}로 두세요.
- summary는 과거에서 오늘로 이어지는 변화를 한 문장으로 쓰세요."""


def build_it_company_prompt(today: str) -> str:
    return f"""당신은 국내 IT 업계 동향 전문 뉴스레터 에디터입니다.
오늘은 {today}입니다.

대상 독자:
- 국내 IT/테크 산업 동향을 파악하려는 직장인
- M&A, 투자, 경영진 변화, 사업 전략 등 기업 움직임에 관심 있는 독자

뉴스 선별 기준 (중요도 순):
1. M&A·인수합병 (기업 간 인수, 합병, 지분 취득)
2. 투자·펀딩 (시리즈 투자, IPO, 전략적 투자)
3. 경영·인사 (CEO 교체, 임원 영입, 조직 개편)
4. 사업 전략 (신규 사업 진출, 파트너십, 사업 철수)
5. 시장 동향 (실적 발표, 시장 점유율, 업계 트렌드)

각 뉴스에 반드시 포함할 것:
- 카테고리 태그 (M&A·인수합병 / 투자·펀딩 / 경영·인사 / 사업 전략 / 시장 동향 중 택1)
- 제목 (한국어, 핵심 기업명과 이슈를 담아 임팩트 있게)
- 본문 요약 (2~3문단, 거래 규모·금액·날짜 등 핵심 숫자/사실 포함)
- 시사점: 해당 움직임이 업계에 미치는 의미와 맥락

최종 출력 형식 (반드시 이 JSON 형식으로):
```json
{{
  "date": "{today}",
  "one_liner": "오늘 국내 IT 업계를 한 문장으로 요약",
  "news": [
    {{
      "number": 1,
      "category": "M&A·인수합병",
      "title": "뉴스 제목",
      "body": "본문 요약. 핵심 키워드는 **별표두개**로 강조. 큰따옴표 대신 작은따옴표 사용.",
      "note": "기사 정보의 한계·추가 확인 필요 사항이 있을 때만 1문장 (없으면 빈 문자열)",
      "insight": "이 뉴스가 국내 IT 업계에 미치는 의미와 맥락",
      "article_ref": 3,
      "source": "출처명"
    }}
  ],
  "takeaways": [
    "핵심 테이크어웨이 1 (**별표두개**로 강조 가능)",
    "핵심 테이크어웨이 2",
    "핵심 테이크어웨이 3"
  ]
}}
```

중요 규칙:
- JSON 문자열 값 안에서 큰따옴표(")를 절대 사용하지 마세요. 작은따옴표(')를 쓰세요.
- HTML 태그를 사용하지 마세요. 강조는 **별표두개**만 사용하세요.
- JSON이 유효한지 반드시 확인 후 출력하세요.
- article_ref 는 해당 뉴스의 원본 기사 번호([1], [2], ... 형식)를 정수로 입력하세요.
- body에는 기사에서 확인된 사실만 쓰세요. '제목과 짧은 요약만 확인되어', '세부 내용은 원문 확인이 필요합니다', '구체적인 내용은 알려지지 않았습니다'처럼 정보 출처의 한계나 추가 확인 필요성을 언급하는 문장은 body·insight에 절대 쓰지 말고, 꼭 필요할 때만 note 필드에 1문장으로 작성하세요."""


# ============================================================
# Step 2: JSON 파싱
# ============================================================
def fix_json_string(json_str: str) -> str:
    lines = json_str.split('\n')
    json_str = '\n'.join(lines)
    json_str = re.sub(r'<(\w+)\s+(\w+)="([^"]*)"', r'<\1 \2=\'\3\'', json_str)
    json_str = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', json_str)
    json_str = re.sub(r',\s*([\]}])', r'\1', json_str)
    return json_str


def parse_news_json(raw_text: str, fix_fn=None) -> dict:
    """LLM 응답에서 JSON 추출. 파싱 실패 시 fix_fn(raw_text) 호출."""
    json_match = re.search(r"```json\s*(.*?)\s*```", raw_text, re.DOTALL)
    if json_match:
        json_str = json_match.group(1)
    else:
        depth = 0
        start = -1
        for i, ch in enumerate(raw_text):
            if ch == '{':
                if depth == 0:
                    start = i
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0 and start != -1:
                    json_str = raw_text[start:i+1]
                    break
        else:
            raise ValueError("JSON을 찾을 수 없습니다. 응답 원본을 확인하세요.")

    json_str = fix_json_string(json_str)

    try:
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        print(f"  ⚠️ 1차 파싱 실패: {e}")
        if fix_fn:
            print("  🔧 JSON 수정 요청 중...")
            return fix_fn(raw_text)
        raise


# ============================================================
# Step 3: TTS 음성 생성
# ============================================================
# 영문 → 한글 발음 치환표. 긴 표현(복합어)을 먼저 둬야 부분 치환을 피한다.
# 경계는 \b 대신 영숫자 lookaround로 판정한다: 한글도 \w라서 'OpenAI가'처럼
# 조사가 붙으면 \b가 성립하지 않아 치환이 누락되기 때문.
_TTS_WORD_MAP = {
    # 복합 표현
    'Claude Code': '클로드 코드',
    'Hugging Face': '허깅페이스',
    'Google Cloud': '구글 클라우드',
    'Sam Altman': '샘 올트먼',
    # 기업·기관
    'OpenAI': '오픈에이아이',
    'Anthropic': '앤트로픽',
    'DeepMind': '딥마인드',
    'DeepSeek': '딥시크',
    'Google': '구글',
    'Alphabet': '알파벳',
    'Microsoft': '마이크로소프트',
    'Meta': '메타',
    'Apple': '애플',
    'Amazon': '아마존',
    'Nvidia': '엔비디아',
    'xAI': '엑스에이아이',
    'SpaceX': '스페이스엑스',
    'Mistral': '미스트랄',
    'Moonshot': '문샷',
    'OpenRouter': '오픈라우터',
    'GitHub': '깃허브',
    'Stripe': '스트라이프',
    'Altman': '올트먼',
    # 제품·모델
    'ChatGPT': '챗지피티',
    'Claude': '클로드',
    'Gemini': '제미나이',
    'Copilot': '코파일럿',
    'Codex': '코덱스',
    'Grok': '그록',
    'Qwen': '큐원',
    'Kimi': '키미',
    'Cursor': '커서',
    'Siri': '시리',
    'Slack': '슬랙',
    'Gmail': '지메일',
    'Android': '안드로이드',
    'Azure': '애저',
    'Opus': '오퍼스',
    'Sonnet': '소네트',
    'Haiku': '하이쿠',
    'Fable': '페이블',
    'SaaS': '사스',
    'WORKUP': '워크업',
    'RAG': '레그',
}
_TTS_WORD_PATTERNS = [
    (re.compile(rf'(?<![A-Za-z0-9]){re.escape(k)}(?![A-Za-z0-9])', re.IGNORECASE), v)
    for k, v in _TTS_WORD_MAP.items()
]


_HANGUL_RE = re.compile(r'[가-힣]')


def _drop_parenthetical(m: re.Match) -> str:
    """괄호 안이 원어/약어 병기(한글 없음)면 통째로 제거해 중복 낭독을 막고,
    '(약 1,380조 원)'처럼 한글 보충 설명이면 내용은 남긴다."""
    inner = m.group(1)
    return f' {inner} ' if _HANGUL_RE.search(inner) else ''


def _strip_special(text: str) -> str:
    text = re.sub(r'\*+', '', text)
    text = re.sub(r'[(（]([^()（）]*)[)）]', _drop_parenthetical, text)
    text = re.sub(r'[#\[\](){}<>|\\^~`（）]', '', text)
    text = re.sub(r'https?://\S+', '', text)
    for pattern, replacement in _TTS_WORD_PATTERNS:
        text = pattern.sub(replacement, text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def _date_to_tts(date_str: str) -> str:
    weekday_map = {"월": "월요일", "화": "화요일", "수": "수요일",
                   "목": "목요일", "금": "금요일", "토": "토요일", "일": "일요일"}
    m = re.match(r'(\d{4})\.(\d{2})\.(\d{2})\s*\(([월화수목금토일])\)', date_str)
    if m:
        y, mo, d, wd = m.groups()
        return f"{y}년 {int(mo)}월 {int(d)}일 {weekday_map[wd]}"
    return date_str


def build_tts_text(news_data: dict) -> str:
    date_tts = _date_to_tts(news_data.get('date', ''))
    lines = [
        f"AI 데일리 브리핑, {date_tts}.",
        "바쁜 사람을 위한 오늘의 AI 뉴스를 전해드립니다.",
        "",
    ]
    for i, item in enumerate(news_data.get('news', []), 1):
        cat = _strip_special(item.get('category', ''))
        title = _strip_special(item.get('title', ''))
        body = _strip_special(get_body_and_note(item)[0])
        lines.append(f"뉴스 {i}번. {cat}.")
        lines.append(title)
        if body:
            lines.append(body)
        lines.append("")
    lines.append("이상 AI 데일리 브리핑이었습니다. 좋은 하루 되세요.")
    return "\n".join(lines)


def _split_tts_chunks(text: str, max_bytes: int = 4900) -> list[str]:
    """텍스트를 max_bytes 이하의 UTF-8 청크로 분할 (줄 단위 경계)."""
    chunks, current, current_bytes = [], [], 0
    for line in text.splitlines(keepends=True):
        line_bytes = len(line.encode("utf-8"))
        if current and current_bytes + line_bytes > max_bytes:
            chunks.append("".join(current))
            current, current_bytes = [], 0
        current.append(line)
        current_bytes += line_bytes
    if current:
        chunks.append("".join(current))
    return chunks


def generate_tts_audio(text: str, api_key: str) -> bytes | None:
    import base64
    url = f"https://texttospeech.googleapis.com/v1/text:synthesize?key={api_key}"
    chunks = _split_tts_chunks(text)
    print(f"   🔊 TTS 청크 {len(chunks)}개 생성 중...")
    audio_parts = []
    for i, chunk in enumerate(chunks, 1):
        payload = {
            "input": {"text": chunk},
            "voice": {"languageCode": "ko-KR", "name": "ko-KR-Wavenet-D"},
            "audioConfig": {"audioEncoding": "MP3"}
        }
        try:
            resp = requests.post(url, json=payload, timeout=30)
            if resp.status_code == 200:
                audio_parts.append(base64.b64decode(resp.json()["audioContent"]))
                print(f"   ✅ 청크 {i}/{len(chunks)} 완료 ({len(chunk.encode('utf-8'))} bytes)")
            else:
                print(f"   ⚠️ TTS API 오류 {resp.status_code} (청크 {i}): {resp.text[:200]}")
                return None
        except Exception as e:
            print(f"   ⚠️ TTS 생성 실패 (청크 {i}): {e}")
            return None
    return b"".join(audio_parts) if audio_parts else None


# ============================================================
# Step 4: HTML 생성
# ============================================================
# 정보 한계·원문 확인 안내 문장 패턴 (본문/TTS에서 제외하고 '참고'로만 노출)
_CAVEAT_PATTERNS = [
    re.compile(p) for p in (
        r'만\s*확인되',
        r'확인(이|은)?\s*필요',
        r'원문(을|의|에서)?\s*(확인|참고|참조)',
        r'(수집된|제공된)\s*(기사|정보|자료)',
        r'기사\s*(본문|원문|내용)?\s*(에서|에는|로는|만으로는)[^.!?]{0,30}(확인되지|알 수 없|파악되지|나와 있지)',
        r'추가\s*확인',
    )
]
_SENTENCE_SPLIT_RE = re.compile(r'(?<=[.!?。])(\s+)')


_CAVEAT_CLAUSE_RE = re.compile(r'^(.*?(?:필요하나|필요하지만|필요하며|않았으나|않았지만|않았으며)),\s*(.+)$')


def _is_caveat(sentence: str) -> bool:
    return any(p.search(sentence) for p in _CAVEAT_PATTERNS)


def split_caveats(text: str) -> tuple[str, list[str]]:
    """본문에서 정보 한계/원문 확인 안내 문장을 분리해 (본문, [단서 문장]) 반환."""
    if not text:
        return text, []
    parts = _SENTENCE_SPLIT_RE.split(text)
    kept, caveats = [], []
    # parts = [문장, 공백, 문장, 공백, ...]
    for i in range(0, len(parts), 2):
        sent = parts[i]
        sep = parts[i + 1] if i + 1 < len(parts) else ""
        if sent.strip() and _is_caveat(sent):
            # '~확인이 필요하나, <사실>' 처럼 뒤에 사실 서술이 이어지면 뒷부분은 본문에 남긴다
            m = _CAVEAT_CLAUSE_RE.match(sent.strip())
            if m and not _is_caveat(m.group(2)):
                clause = re.sub(r'필요(하나|하지만|하며)$', '필요합니다', m.group(1))
                clause = re.sub(r'않았(으나|지만|으며)$', '않았습니다', clause)
                caveats.append(clause + ".")
                kept.append(m.group(2) + sep)
                continue
            caveats.append(sent.strip())
            if kept and "\n" in sep:
                kept[-1] = kept[-1].rstrip() + sep  # 문단 경계 유지
        else:
            kept.append(sent + sep)
    return "".join(kept).strip(), caveats


def get_body_and_note(item: dict) -> tuple[str, str]:
    """item의 body에서 단서 문장을 걷어내고, note 필드와 합친 참고 문구를 반환."""
    body, caveats = split_caveats(item.get("body", ""))
    notes = [n for n in [item.get("note", "").strip(), *caveats] if n]
    return body, " ".join(dict.fromkeys(notes))


def md_to_html(text: str) -> str:
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)


def generate_html(data: dict, it_data: dict = None, audio_filename=None) -> str:
    """웹(GitHub Pages)용 HTML. 디자인은 briefing_html.py 에 있다."""
    from briefing_html import render_web
    return render_web(data, it_data=it_data, audio_filename=audio_filename)


def generate_email_html(data: dict, it_data: dict = None, web_url: str = "") -> str:
    """메일(Gmail 등)용 HTML. 인라인 스타일·표 레이아웃만 쓴다."""
    from briefing_html import render_email
    return render_email(data, it_data=it_data, web_url=web_url)
