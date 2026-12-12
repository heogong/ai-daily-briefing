"""
오래된 브리핑 MP3 정리

docs/ 아래(staging/, preview/ 포함)의 ai_briefing_YYYY_MM_DD.mp3 중
보관 기간이 지난 파일을 지우고, 지운 파일을 참조하던 아카이브 HTML에서
오디오 플레이어를 걷어낸다. 날짜는 파일 수정 시각이 아니라 파일명 기준(KST).

  python prune_audio.py              # 기본 30일 보관
  python prune_audio.py --days 14    # 보관 일수 지정
  python prune_audio.py --dry-run    # 지울 대상만 출력

보관 일수는 --days > 환경변수 AUDIO_RETENTION_DAYS > 30 순으로 정한다.
오늘을 포함해 최근 N일치만 남긴다 (N=30이면 오늘~29일 전).
"""

import argparse
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
DEFAULT_DAYS = 30
DOCS_DIR = Path(__file__).resolve().parent / "docs"

MP3_RE = re.compile(r"^ai_briefing_(\d{4})_(\d{2})_(\d{2})\.mp3$")
# 지금 렌더러(briefing_html._listen)가 만드는 플레이어 블록
LISTEN_BLOCK_RE = re.compile(r"<!--listen-->.*?<!--/listen-->", re.DOTALL)
# 예전 렌더러가 만든 단독 <audio> 태그
AUDIO_TAG_RE = re.compile(r'<audio\b[^>]*\bsrc="([^"]+)"[^>]*>.*?</audio>\s*', re.DOTALL)


def retention_days(cli_value):
    if cli_value is not None:
        days = cli_value
    else:
        raw = os.environ.get("AUDIO_RETENTION_DAYS", "").strip()
        days = int(raw) if raw else DEFAULT_DAYS
    if days < 1:
        raise SystemExit(f"보관 일수는 1 이상이어야 합니다: {days}")
    return days


def mp3_date(path: Path):
    m = MP3_RE.match(path.name)
    if not m:
        return None
    try:
        return date(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None


def strip_missing_audio(html: str, folder: Path) -> str:
    """같은 폴더에 없는 로컬 mp3를 가리키는 플레이어를 제거한다."""

    def missing(src: str) -> bool:
        return "/" not in src and src.endswith(".mp3") and not (folder / src).exists()

    def drop_block(m):
        srcs = re.findall(r'<audio\b[^>]*\bsrc="([^"]+)"', m.group(0))
        return "" if srcs and all(missing(s) for s in srcs) else m.group(0)

    def drop_tag(m):
        return "" if missing(m.group(1)) else m.group(0)

    html = LISTEN_BLOCK_RE.sub(drop_block, html)
    return AUDIO_TAG_RE.sub(drop_tag, html)


def main():
    ap = argparse.ArgumentParser(description="오래된 브리핑 MP3 정리")
    ap.add_argument("--days", type=int, default=None, help="보관 일수 (기본 30)")
    ap.add_argument("--dry-run", action="store_true", help="지우지 않고 대상만 출력")
    ap.add_argument("--docs", type=Path, default=DOCS_DIR, help="docs 폴더 경로")
    args = ap.parse_args()

    days = retention_days(args.days)
    today = datetime.now(KST).date()
    cutoff = today - timedelta(days=days - 1)  # 이 날짜 이상은 보관
    print(f"🧹 MP3 보관: 최근 {days}일 ({cutoff} ~ {today}, KST)")

    targets = sorted(p for p in args.docs.rglob("ai_briefing_*.mp3")
                     if (d := mp3_date(p)) is not None and d < cutoff)
    for p in targets:
        print(f"   - {p.relative_to(args.docs)}")
        if not args.dry_run:
            p.unlink()

    # 이번에 지운 파일뿐 아니라 이미 없던 파일을 가리키는 플레이어도 정리 (멱등)
    edited = 0
    for html_path in sorted(args.docs.rglob("*.html")):
        if args.dry_run:
            continue
        html = html_path.read_text(encoding="utf-8")
        new = strip_missing_audio(html, html_path.parent)
        if new != html:
            html_path.write_text(new, encoding="utf-8")
            edited += 1

    verb = "삭제 예정" if args.dry_run else "삭제"
    print(f"✅ MP3 {len(targets)}개 {verb}, 플레이어 제거한 HTML {edited}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
