"""
briefing_html.py — 브리핑 HTML 렌더러 (매거진 스프레드 디자인)
================================================================
  - render_web(data, it_data, audio_filename): GitHub Pages용. 기사마다 다른 원색 지면,
    초대형 날짜 숫자, 개발자 영향·흐름 짚기·오늘 해볼 것 섹션.
  - render_email(data, it_data, web_url): 메일용. Gmail은 CSS 변수·clamp()·<script>·웹폰트를
    지원하지 않으므로 표 레이아웃과 인라인 스타일만 쓴다.

JSON 스키마는 CLAUDE.md 참고. 개발자 필드(dev_*, flow)가 없는 과거 JSON도 그대로 렌더링된다.
"""

import html as html_lib
import re

from briefing_core import get_body_and_note


# ============================================================
# 공통
# ============================================================
SITE_TAGLINE = "바쁜 사람을 위한 3분 AI 뉴스"
COPYRIGHT = "© keyboard@kakao.com"

# 지면 색 순환: (배경, 글자, 큰 숫자, 스티커 배경, 스티커 글자, 강조, 형광펜 배경, 형광펜 글자)
SPREADS = [
    ("#2335ff", "#ffffff", "#3b4cff", "#ffd400", "#111111", "#ffd400", "transparent", "#ffd400"),
    ("#ffffff", "#111111", "#f1f0ec", "#ff3d1f", "#ffffff", "#ff3d1f", "#ffd0c6", "#111111"),
    ("#ffb6d3", "#111111", "#ff9dc4", "#111111", "#ffffff", "#111111", "#ffffff", "#111111"),
    ("#111111", "#ffffff", "#1f1f1f", "#ff3d1f", "#ffffff", "#ffb6d3", "transparent", "#ffd400"),
    ("#ff3d1f", "#111111", "#ff5e44", "#111111", "#ffffff", "#ffffff", "#ffd400", "#111111"),
]
TOC_COLORS = ["#ffd400", "#ff3d1f", "#ffb6d3", "#7d89ff", "#ffffff"]


def _spread_colors(i: int) -> tuple:
    return SPREADS[(i - 1) % len(SPREADS)]


def esc(s) -> str:
    return html_lib.escape(str(s or ""), quote=False)


def attr(s) -> str:
    return html_lib.escape(str(s or ""), quote=True)


def inline(s, strong: str = "") -> str:
    """이스케이프 후 **강조**를 <strong>으로. strong에 인라인 스타일을 주면 메일용."""
    open_tag = f'<strong style="{strong}">' if strong else "<strong>"
    return re.sub(r'\*\*(.+?)\*\*', rf'{open_tag}\1</strong>', esc(s))


def paragraphs(s) -> list[str]:
    return [p.strip() for p in re.split(r'\n\s*\n', str(s or "")) if p.strip()]


def tag(s) -> str:
    return str(s or "").strip().strip("[]")


def ymd(date: str):
    """'2026.12.12 (토)' → ('2026', '12', '12', '토')"""
    m = re.search(r'(\d{4})\.(\d{1,2})\.(\d{1,2})(?:\s*\((.)\))?', str(date or ""))
    return m.groups() if m else ("", "", "", "")


def giant_date(date: str) -> tuple[str, str]:
    _, m, d, w = ymd(date)
    return (f"{int(m)}.{d}" if m else ""), (w or "")


def dev_tries(news: list) -> list[tuple[int, dict]]:
    return [(i, n) for i, n in enumerate(news, 1) if n.get("dev_try")]


# ============================================================
# 웹
# ============================================================
PRETENDARD = ('<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/pretendard@1.3.9/'
              'dist/web/variable/pretendardvariable-dynamic-subset.min.css">')
FONTS = ('<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,100..900'
         '&display=swap" rel="stylesheet">')

CSS = """
:root{--ink:#111111;--paper:#ffffff;--yellow:#ffd400;--tomato:#ff3d1f;--cobalt:#2335ff;--pink:#ffb6d3}
*{box-sizing:border-box;min-width:0}
html{scroll-padding-top:60px;background:var(--ink)}
body{margin:0;background:var(--paper);color:var(--ink);overflow-x:clip;
  font:16px/1.75 "Pretendard Variable",Pretendard,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;
  word-break:keep-all;overflow-wrap:break-word;-webkit-font-smoothing:antialiased}
p{margin:0}a{color:inherit}
h1,h2,h3{margin:0;font-weight:900;letter-spacing:-.045em}
.in{position:relative;z-index:1;max-width:1280px;margin:0 auto;padding-left:max(5vw,20px);padding-right:max(5vw,20px)}

/* 상단 막대 */
.bar{position:sticky;top:0;z-index:60;background:var(--ink);color:#fff}
.bar .in{display:flex;align-items:center;justify-content:space-between;gap:12px;height:56px}
.brand{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:800;font-size:15px;letter-spacing:-.02em}
.brand i{font-style:normal;font-family:Archivo,sans-serif;font-weight:900;font-size:13px;background:var(--yellow);color:var(--ink);
  padding:4px 7px 3px;border-radius:4px;transform:rotate(-6deg)}
.tab-nav{display:flex;gap:4px}
.tab-btn{font:inherit;font-size:14px;font-weight:800;color:#bdbdbd;background:none;border:0;border-radius:999px;
  padding:0 14px;min-height:38px;cursor:pointer}
.tab-btn.active{background:var(--yellow);color:var(--ink)}
.tab-btn:focus-visible{outline:2px solid var(--yellow);outline-offset:2px}
.tab-pane{display:none}.tab-pane.active{display:block}
#read-bar{position:absolute;left:0;right:0;bottom:-3px;height:3px;background:var(--yellow);transform:scaleX(0);transform-origin:0 50%}
a:focus-visible,button:focus-visible{outline:3px solid currentColor;outline-offset:3px}

/* 표지 */
.cover{position:relative;overflow:hidden;background:var(--yellow);color:var(--ink);
  padding:clamp(28px,4vw,48px) 0 clamp(190px,30.5vw,460px)}
.cover.it{background:var(--cobalt);color:#fff}
.cover .meta{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px 20px;font-size:14px;font-weight:700;
  border-top:3px solid currentColor;padding-top:12px}
.sticker{display:inline-block;font-size:15px;font-weight:900;letter-spacing:-.02em;padding:7px 14px 6px;
  background:var(--ink);color:#fff;transform:rotate(-3deg);transform-origin:left center}
.cover .sticker{margin:clamp(32px,5vw,72px) 0 22px;background:var(--tomato);color:#fff;font-size:17px}
.cover h1{font-size:clamp(34px,5.6vw,80px);line-height:1.2;max-width:15em}
.cover h1 span{background:var(--paper);color:var(--ink);padding:0 .14em;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.cover.it h1 span{background:var(--ink);color:#fff}
.giant{position:absolute;left:-.04em;bottom:-.2em;z-index:0;font-family:Archivo,sans-serif;font-stretch:62%;font-variation-settings:'wdth' 62;font-weight:900;
  font-size:clamp(200px,40vw,600px);line-height:.86;letter-spacing:-.025em;color:var(--ink);white-space:nowrap;
  pointer-events:none;user-select:none}
.cover.it .giant{color:#3b4cff}
.giant small{font-size:.2em;letter-spacing:-.03em;margin-left:.2em;vertical-align:2.1em}

/* 오디오 */
.listen{display:flex;align-items:center;gap:14px;margin-top:32px;max-width:460px;background:var(--ink);color:#fff;
  border-radius:999px;padding:8px 22px 8px 8px}
.play{flex:none;width:48px;height:48px;border-radius:50%;border:0;background:var(--yellow);color:var(--ink);cursor:pointer;
  display:grid;place-items:center}
.play svg{width:20px;height:20px;fill:currentColor}
.play .i-pause,.play.on .i-play{display:none}.play.on .i-pause{display:inline}
.play:focus-visible{outline:3px solid #fff;outline-offset:2px}
.ltxt{display:flex;flex-direction:column;line-height:1.3;flex:none}
.ltxt b{font-size:14px}.ltxt span{font-size:12.5px;color:#bdbdbd;font-variant-numeric:tabular-nums}
.prog{flex:1;height:6px;border-radius:3px;background:#333;cursor:pointer;overflow:hidden}
.prog i{display:block;height:100%;width:0;background:var(--yellow)}

/* 차례 */
.toc{background:var(--ink);color:#fff;padding:clamp(40px,5vw,64px) 0}
.toc h2{font-size:15px;font-weight:800;color:#bdbdbd;letter-spacing:-.01em;margin-bottom:20px}
.toc .row{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:0}
.toc a{display:block;text-decoration:none;padding:18px 22px 22px 0;border-top:3px solid #fff;margin-right:22px}
.toc a:last-child{margin-right:0}
.toc .n{display:block;font-family:Archivo,sans-serif;font-stretch:62%;font-variation-settings:'wdth' 62;font-weight:900;font-size:72px;line-height:.9;color:var(--yellow);
  letter-spacing:-.01em;margin-bottom:14px}
.toc a:nth-child(2) .n{color:var(--tomato)}.toc a:nth-child(3) .n{color:var(--pink)}
.toc a:nth-child(4) .n{color:#7d89ff}.toc a:nth-child(5) .n{color:#fff}
.toc .c{display:block;font-size:12.5px;font-weight:700;color:#9a9a9a;margin-bottom:6px}
.toc b{display:block;font-size:16px;line-height:1.5;letter-spacing:-.02em}
.toc a:hover b{text-decoration:underline;text-underline-offset:4px}

/* 기사 지면 */
.spread{position:relative;overflow:hidden;background:var(--bg);color:var(--fg);padding:clamp(56px,8vw,120px) 0}
.spread .big{position:absolute;left:calc(max(5vw,20px) - .03em);bottom:-.13em;z-index:0;font-family:Archivo,sans-serif;font-stretch:62%;font-variation-settings:'wdth' 62;font-weight:900;
  font-size:clamp(260px,40vw,580px);line-height:.86;letter-spacing:-.03em;color:var(--n);pointer-events:none;user-select:none}
.spread .top{display:flex;flex-wrap:wrap;align-items:center;gap:12px 20px;margin-bottom:clamp(28px,3.4vw,44px);border-top:3px solid currentColor;padding-top:18px}
.spread .folio{margin-left:auto;font-family:Archivo,sans-serif;font-weight:700;font-size:13px;letter-spacing:.06em}
.spread .folio b{font-weight:900}
.spread .sticker{background:var(--sb);color:var(--sf)}
.spread .src{font-size:14px;font-weight:700;text-decoration:none;border-bottom:2px solid currentColor;padding-bottom:1px}
.spread .src:hover{opacity:.7}
.spread h2{font-size:clamp(34px,5.4vw,78px);line-height:1.12;max-width:13.5em}
.spread .cols{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:40px 64px;margin-top:clamp(36px,5vw,64px)}
.body{font-size:17.5px;line-height:1.85;font-weight:450;max-width:36em}
.body p+p{margin-top:1.05em}
.body p:first-child{font-size:clamp(19px,1.7vw,21px);line-height:1.7;font-weight:650;letter-spacing:-.02em}
.body strong{font-weight:800;color:var(--hlf);background:linear-gradient(transparent 58%,var(--hl) 58%);-webkit-box-decoration-break:clone;box-decoration-break:clone}
.note{margin-top:24px;padding-top:14px;border-top:1px solid currentColor;font-size:14px;line-height:1.7;opacity:.8}
.note b{margin-right:6px}
.quote::before{content:"\\201C";display:block;height:.46em;margin:-.04em 0 18px -.04em;font-family:Archivo,sans-serif;font-stretch:62%;font-variation-settings:'wdth' 62;font-weight:900;
  font-size:104px;line-height:.8;color:var(--acc)}
.quote .lb{display:inline-block;font-size:13.5px;font-weight:900;letter-spacing:-.01em;border-bottom:2px solid currentColor;padding-bottom:2px;margin-bottom:14px}
.quote p{font-size:clamp(20px,2.1vw,25px);line-height:1.55;font-weight:800;letter-spacing:-.03em}

/* 개발자에게 미치는 영향 */
.stamp{margin-top:36px;border:3px solid currentColor;padding:20px 22px;transform:rotate(-1deg)}
.stamp .lb{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;font-size:14px;font-weight:900;margin-bottom:10px}
.chip{font-size:12.5px;font-weight:800;background:var(--fg);color:var(--bg);padding:2px 9px}
.stamp p{font-size:16px;line-height:1.8;font-weight:500}
.stamp .try{margin-top:14px;padding-top:12px;border-top:2px dashed currentColor;font-weight:700}
.stamp .try b{display:block;font-size:13px;font-weight:900;margin-bottom:2px}

/* 흐름 짚기 */
.flow{margin-top:clamp(36px,4vw,52px);max-width:36em;position:relative}
.flow .lb{display:inline-block;font-size:13.5px;font-weight:900;border-bottom:2px solid currentColor;padding-bottom:2px;margin-bottom:12px}
.flow .fs{font-size:16.5px;line-height:1.7;font-weight:700;letter-spacing:-.02em;margin-bottom:18px}
.flow ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border-top:2px solid currentColor}
.flow ol.n3{grid-template-columns:repeat(3,minmax(0,1fr))}.flow ol.n2{grid-template-columns:repeat(2,minmax(0,1fr))}
.flow li{position:relative;padding:16px 14px 0 0;font-size:14px;line-height:1.5}
.flow li::before{content:"";position:absolute;top:-7px;left:0;width:12px;height:12px;border-radius:50%;background:var(--bg);border:2px solid currentColor}
.flow li.now::before{background:var(--acc);border-color:var(--acc)}
.flow .d{display:block;font-family:Archivo,sans-serif;font-stretch:62%;font-variation-settings:'wdth' 62;font-weight:900;font-size:22px;line-height:1;margin-bottom:6px;opacity:.6}
.flow li.now .d{opacity:1;color:var(--acc)}
.flow li.now .tt{font-weight:800}
.flow a.tt{text-decoration:none;border-bottom:1px solid transparent}
.flow a.tt:hover{border-bottom-color:currentColor}

/* 개발자 체크리스트 */
.todo-sec{background:var(--paper);padding:clamp(64px,9vw,128px) 0 0;position:relative;overflow:hidden}
.todo-sec .sticker{background:var(--cobalt);color:#fff}
.todo-sec h2{font-size:clamp(34px,5vw,64px);line-height:1.1;margin:22px 0 clamp(24px,3vw,40px)}
.todo-sec .word{display:block;margin:clamp(40px,6vw,88px) 0 -.2em -.04em;font-family:Archivo,sans-serif;font-weight:900;
  font-size:clamp(84px,21vw,310px);line-height:1;letter-spacing:-.06em;color:#f0f0ec;white-space:nowrap;pointer-events:none;user-select:none}
.todo{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 48px}
.todo a{display:grid;grid-template-columns:auto minmax(0,1fr);gap:18px;text-decoration:none;border-top:3px solid var(--ink);padding:18px 0 24px}
.todo .k{font-family:Archivo,sans-serif;font-stretch:62%;font-variation-settings:'wdth' 62;font-weight:900;font-size:44px;line-height:.9;color:var(--cobalt)}
.todo .t{font-size:18px;line-height:1.6;font-weight:700;letter-spacing:-.02em}
.todo .t strong{font-weight:900}
.todo small{display:block;margin-top:6px;font-size:13px;font-weight:700;color:#777}
.todo a:hover .t{text-decoration:underline;text-underline-offset:4px}

/* 테이크어웨이 */
.take{background:var(--tomato);color:var(--ink);padding:clamp(64px,9vw,128px) 0}
.take h2{font-size:clamp(40px,7vw,96px);line-height:1.02;margin-bottom:36px}
.take ul{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 48px}
.take li{display:grid;grid-template-columns:auto minmax(0,1fr);gap:16px;border-top:3px solid var(--ink);padding:20px 0 28px;
  font-size:18px;line-height:1.65;font-weight:600}
.take li::before{content:"\\2192";font-family:Archivo,sans-serif;font-weight:900;font-size:22px;line-height:1.3}
.take strong{font-weight:900;background:var(--ink);color:#fff;padding:0 .12em;-webkit-box-decoration-break:clone;box-decoration-break:clone}

.footer{background:var(--ink);color:#9a9a9a;padding:36px 0 56px;font-size:13px}
.footer .in{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px 24px}
.footer b{color:#fff;font-size:17px;margin-right:10px;letter-spacing:-.03em}
.empty{padding:120px 0;text-align:center}

@media (max-width:1000px){
  .toc .row{grid-template-columns:minmax(0,1fr)}
  .toc a{margin-right:0;display:grid;grid-template-columns:72px minmax(0,1fr);column-gap:16px;padding:16px 0}
  .toc .n{grid-row:span 2;font-size:44px;margin:0}
  .spread .cols{grid-template-columns:minmax(0,1fr)}
  .take ul,.todo{grid-template-columns:minmax(0,1fr)}
  .flow ol,.flow ol.n2,.flow ol.n3{grid-template-columns:minmax(0,1fr);border-top:0;border-left:2px solid currentColor;margin-left:6px}
  .flow li{padding:0 0 16px 22px}
  .flow li::before{top:2px;left:-7px}
}
@media (max-width:600px){
  .brand span{display:none}
  .tab-btn{padding:0 12px;font-size:13.5px}
  .listen{padding-right:16px}
  .cover{padding-bottom:calc(36vw + 28px)}
  .giant{font-size:44vw;bottom:-.2em}
  .spread .folio{display:none}
  .quote::before{font-size:84px}
  .stamp{transform:none}
}
@media (prefers-reduced-motion:no-preference){html{scroll-behavior:smooth}}
"""

TABS = """<nav class="tab-nav">
      <button class="tab-btn active" id="btn-ai" onclick="switchTab(this,'tab-ai')">AI 브리핑</button>
      <button class="tab-btn" id="btn-it" onclick="switchTab(this,'tab-it')">국내 IT 동향</button>
    </nav>"""

SCRIPT = """<script>
{
  function switchTab(btn, id) {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById(id).classList.add('active');
    window.scrollTo({ top: 0 });
    const au = document.querySelector('.listen audio');
    if (au && id !== 'tab-ai') au.pause();
  }
  window.switchTab = switchTab;
  const au = document.querySelector('.listen audio'), btn = document.getElementById('play-btn'),
        prog = document.getElementById('play-prog'), time = document.getElementById('play-time');
  const fmt = s => isFinite(s) ? Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0') : '0:00';
  if (au && btn) {
    btn.addEventListener('click', () => { au.paused ? au.play().catch(() => {}) : au.pause(); });
    au.addEventListener('play', () => { btn.classList.add('on'); btn.setAttribute('aria-label', '일시정지'); });
    au.addEventListener('pause', () => { btn.classList.remove('on'); btn.setAttribute('aria-label', '재생'); });
    const tick = () => {
      prog.firstChild.style.width = (au.duration ? au.currentTime / au.duration * 100 : 0) + '%';
      time.textContent = au.currentTime ? fmt(au.currentTime) + ' / ' + fmt(au.duration) : fmt(au.duration);
    };
    au.addEventListener('timeupdate', tick); au.addEventListener('loadedmetadata', tick);
    prog.addEventListener('click', e => {
      const r = prog.getBoundingClientRect();
      if (au.duration) au.currentTime = (e.clientX - r.left) / r.width * au.duration;
    });
  }
  const bar = document.getElementById('read-bar');
  if (bar) {
    const upd = () => {
      const h = document.documentElement.scrollHeight - innerHeight;
      bar.style.transform = 'scaleX(' + (h > 0 ? scrollY / h : 0) + ')';
    };
    addEventListener('scroll', upd, { passive: true }); upd();
  }
}
</script>"""


def _rich(s) -> str:
    return "".join(f"<p>{inline(p)}</p>" for p in paragraphs(s))


def _source_link(item: dict) -> str:
    src = item.get("source") or "원문"
    url = item.get("url")
    if not url:
        return f'<span class="src">{esc(src)}</span>' if item.get("source") else ""
    return (f'<a class="src" href="{attr(url)}" target="_blank" rel="noopener noreferrer">'
            f'{esc(src)} 원문 보기 ↗</a>')


def _listen(audio_filename) -> str:
    """오디오 플레이어. 메일 폴백 변환 시 <!--listen--> ~ <!--/listen--> 사이를 걷어낸다."""
    if not audio_filename:
        return ""
    return (f'<!--listen--><div class="listen"><button type="button" class="play" id="play-btn" aria-label="재생">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true"><path class="i-play" d="M7 4.5v15l13-7.5z"/>'
            f'<path class="i-pause" d="M6 4.5h4.2v15H6zM13.8 4.5H18v15h-4.2z"/></svg></button>'
            f'<div class="ltxt"><b>오늘 브리핑 듣기</b><span class="time" id="play-time">0:00</span></div>'
            f'<div class="prog" id="play-prog"><i></i></div>'
            f'<audio src="{attr(audio_filename)}" preload="metadata"></audio></div><!--/listen-->')


def _head(data: dict) -> str:
    date = esc(data.get("date", ""))
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#111111">
<meta name="color-scheme" content="light">
<title>AI Daily Briefing — {date}</title>
<link rel="icon" type="image/svg+xml" href="favicon.svg">
<meta property="og:title" content="AI Daily Briefing — {date}">
<meta property="og:description" content="{attr(data.get('one_liner') or SITE_TAGLINE)}">
<meta property="og:image" content="og-image.png">
<meta property="og:type" content="article">
{PRETENDARD}
{FONTS}
<style>{CSS}</style>
</head>"""


def _cover(label: str, date: str, one_liner: str, extra: str = "", cls: str = "") -> str:
    giant, wd = giant_date(date)
    return f"""
<section class="cover {cls}">
  <div class="in">
    <div class="meta"><span>{esc(date)}</span><span>매일 아침 6시 · 3분 읽기</span></div>
    <span class="sticker">{label}</span>
    <h1><span>{esc(one_liner)}</span></h1>{extra}
  </div>
  <div class="giant" aria-hidden="true">{giant}<small>{esc(wd)}</small></div>
</section>"""


def _toc(prefix: str, news: list) -> str:
    rows = "".join(f'<a href="#{prefix}-{i}"><span class="n">{i}</span><span class="c">{esc(n.get("category"))}</span>'
                   f'<b>{esc(n.get("title"))}</b></a>' for i, n in enumerate(news, 1))
    return (f'<section class="toc"><div class="in"><h2>오늘의 기사 {len(news)}건</h2>'
            f'<div class="row">{rows}</div></div></section>')


def _dev_box(item: dict) -> str:
    if not (item.get("dev_impact") or item.get("dev_try")):
        return ""
    chip = f'<span class="chip">{esc(tag(item.get("dev_tag")))}</span>' if item.get("dev_tag") else ""
    impact = f'<p>{inline(item.get("dev_impact"))}</p>' if item.get("dev_impact") else ""
    try_html = f'<p class="try"><b>지금 해볼 것</b>{inline(item.get("dev_try"))}</p>' if item.get("dev_try") else ""
    return f'<div class="stamp"><div class="lb">개발자에게 미치는 영향 {chip}</div>{impact}{try_html}</div>'


def _flow(item: dict) -> str:
    fl = item.get("flow") or {}
    steps = fl.get("steps") or []
    if not steps:
        return ""
    lis = ""
    for st in steps:
        title = esc(st.get("title"))
        title = (f'<a class="tt" href="{attr(st["page"])}">{title}</a>' if st.get("page")
                 else f'<span class="tt">{title}</span>')
        lis += f'<li{" class=now" if st.get("now") else ""}><span class="d">{esc(st.get("date"))}</span>{title}</li>'
    summary = f'<p class="fs">{inline(fl["summary"])}</p>' if fl.get("summary") else ""
    return (f'<div class="flow"><div class="lb">흐름 짚기</div>{summary}'
            f'<ol class="n{len(steps)}">{lis}</ol></div>')


def _spread(prefix: str, i: int, item: dict, total: int, with_dev: bool) -> str:
    bg, fg, n, sb, sf, acc, hl, hlf = _spread_colors(i)
    style = f"--bg:{bg};--fg:{fg};--n:{n};--sb:{sb};--sf:{sf};--acc:{acc};--hl:{hl};--hlf:{hlf}"
    body, note = get_body_and_note(item)
    note_html = f'<p class="note"><b>참고</b>{inline(note)}</p>' if note else ""
    dev = _dev_box(item) if with_dev else ""
    flow = _flow(item) if with_dev else ""
    insight = (f'<div class="quote"><span class="lb">시사점</span><p>{inline(item.get("insight"))}</p></div>'
               if item.get("insight") else "")
    return f"""
<article class="spread" id="{prefix}-{i}" style="{attr(style)}">
  <div class="big" aria-hidden="true">{i}</div>
  <div class="in">
    <div class="top"><span class="sticker">{esc(item.get('category'))}</span>{_source_link(item)}<span class="folio"><b>{i:02d}</b> / {total:02d}</span></div>
    <h2>{esc(item.get('title'))}</h2>
    <div class="cols">
      <div class="main"><div class="body">{_rich(body)}{note_html}</div>{flow}</div>
      <aside>{insight}{dev}</aside>
    </div>
  </div>
</article>"""


def _todo(news: list) -> str:
    tries = dev_tries(news)
    if not tries:
        return ""
    lis = "".join(f'<li><a href="#ai-{i}"><span class="k">{i:02d}</span><span class="t">{inline(n.get("dev_try"))}'
                  f'<small>{esc(n.get("category"))}</small></span></a></li>' for i, n in tries)
    return (f'<section class="todo-sec"><div class="in"><span class="sticker">개발자 체크리스트</span>'
            f'<h2>오늘 해볼 것 {len(tries)}가지</h2><ul class="todo">{lis}</ul></div>'
            f'<div class="word" aria-hidden="true">TRY THIS</div></section>')


def _take(items: list) -> str:
    if not items:
        return ""
    lis = "".join(f"<li><span>{inline(t)}</span></li>" for t in items)
    return f'<section class="take"><div class="in"><h2>핵심<br>테이크어웨이</h2><ul>{lis}</ul></div></section>'


def render_web(data: dict, it_data: dict = None, audio_filename=None) -> str:
    date = data.get("date", "")
    ai = data.get("news", [])
    if it_data:
        it = it_data.get("news", [])
        it_pane = (_cover("국내 IT 회사 동향", it_data.get("date") or date, it_data.get("one_liner"), cls="it")
                   + _toc("it", it)
                   + "".join(_spread("it", i, n, len(it), False) for i, n in enumerate(it, 1))
                   + _take(it_data.get("takeaways", [])))
    else:
        it_pane = '<p class="empty">국내 IT 회사 동향은 준비 중입니다.</p>'
    return _head(data) + f"""
<body>
<header class="bar"><div id="read-bar" aria-hidden="true"></div><div class="in"><a class="brand" href="#top"><i>AI</i><span>데일리 브리핑</span></a>
    {TABS}
</div></header>
<main id="top">
<div id="tab-ai" class="tab-pane active">{_cover("오늘의 한 줄", date, data.get("one_liner"), _listen(audio_filename))}
{_toc("ai", ai)}
{"".join(_spread("ai", i, n, len(ai), True) for i, n in enumerate(ai, 1))}
{_todo(ai)}
{_take(data.get("takeaways", []))}
</div><!-- /tab-ai -->
<div id="tab-it" class="tab-pane">{it_pane}
</div><!-- /tab-it -->
</main>
<footer class="footer"><div class="in"><span><b>AI 데일리 브리핑</b>{SITE_TAGLINE}</span><span>{esc(date)} · {COPYRIGHT}</span></div></footer>
{SCRIPT}
</body>
</html>"""


# ============================================================
# 메일 (Gmail 호환: 표 레이아웃 + 인라인 스타일, 스크립트·웹폰트·CSS 변수 없음)
# ============================================================
E_SANS = "'Apple SD Gothic Neo','Malgun Gothic','Noto Sans KR',Arial,sans-serif"
E_NUM = "Impact,'Arial Narrow','Arial Black',Arial,sans-serif"
E_PAD = "padding:36px 28px"


def _e_strong(fg: str, hl: str, hlf: str) -> str:
    bgc = f"background-color:{hl};" if hl != "transparent" else ""
    return f"font-weight:800;color:{hlf};{bgc}"


def _e_sticker(text: str, bg: str, fg: str, size: int = 13) -> str:
    return (f'<span style="display:inline-block;background-color:{bg};color:{fg};font-size:{size}px;'
            f'font-weight:900;padding:5px 11px 4px;letter-spacing:-0.3px">{esc(text)}</span>')


def _e_row(inner: str, bg: str, fg: str, pad: str = E_PAD) -> str:
    return (f'<tr><td bgcolor="{bg}" style="background-color:{bg};color:{fg};{pad};'
            f'font-family:{E_SANS}">{inner}</td></tr>')


def _e_link(url: str, text: str, color: str, extra: str = "") -> str:
    return (f'<a href="{attr(url)}" target="_blank" style="color:{color};font-weight:700;'
            f'text-decoration:underline;{extra}">{text}</a>')


def _e_cover(label: str, date: str, one_liner: str, bg: str, fg: str, span_bg: str, span_fg: str,
             num_color: str, sticker_bg: str) -> str:
    giant, wd = giant_date(date)
    inner = (
        f'<div style="border-top:3px solid {fg};padding-top:10px;font-size:13px;font-weight:700">'
        f'{esc(date)} · 3분 읽기</div>'
        f'<div style="margin:28px 0 14px">{_e_sticker(label, sticker_bg, "#ffffff", 14)}</div>'
        f'<div style="font-size:26px;line-height:1.45;font-weight:900;letter-spacing:-0.8px">'
        f'<span style="background-color:{span_bg};color:{span_fg};padding:0 4px">{esc(one_liner)}</span></div>'
        f'<div style="margin-top:22px;font-family:{E_NUM};font-size:112px;line-height:0.9;font-weight:900;'
        f'color:{num_color};letter-spacing:-2px">{giant}'
        f'<span style="font-size:24px;letter-spacing:0;vertical-align:top;margin-left:6px">{esc(wd)}</span></div>'
    )
    return _e_row(inner, bg, fg, "padding:28px 28px 22px")


def _e_toc(news: list, web_url: str, prefix: str) -> str:
    rows = ""
    for i, n in enumerate(news, 1):
        color = TOC_COLORS[(i - 1) % len(TOC_COLORS)]
        href = f"{web_url}#{prefix}-{i}" if web_url else f"#{prefix}-{i}"
        rows += (f'<tr><td valign="top" width="44" style="border-top:2px solid #ffffff;padding:12px 0 12px;'
                 f'font-family:{E_NUM};font-size:34px;line-height:1;color:{color}">{i}</td>'
                 f'<td valign="top" style="border-top:2px solid #ffffff;padding:12px 0 12px 8px;font-family:{E_SANS}">'
                 f'<div style="font-size:12px;font-weight:700;color:#9a9a9a">{esc(n.get("category"))}</div>'
                 f'<a href="{attr(href)}" target="_blank" style="color:#ffffff;text-decoration:none;font-size:15px;'
                 f'line-height:1.5;font-weight:800">{esc(n.get("title"))}</a></td></tr>')
    inner = (f'<div style="font-size:13px;font-weight:800;color:#bdbdbd;margin-bottom:12px">오늘의 기사 {len(news)}건</div>'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>')
    return _e_row(inner, "#111111", "#ffffff", "padding:28px 28px 20px")


def _e_story(prefix: str, i: int, item: dict, total: int, with_dev: bool, web_url: str) -> str:
    bg, fg, _n, sb, sf, acc, hl, hlf = _spread_colors(i)
    strong = _e_strong(fg, hl, hlf)
    body, note = get_body_and_note(item)
    top = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
           f'<td style="border-top:3px solid {fg};padding-top:12px">{_e_sticker(item.get("category"), sb, sf)}'
           + (f'&nbsp;&nbsp;{_e_link(item["url"], esc(item.get("source") or "원문") + " 원문 ↗", fg, "font-size:13px")}'
              if item.get("url") else "")
           + f'</td><td align="right" style="border-top:3px solid {fg};padding-top:12px;font-family:{E_NUM};'
           f'font-size:15px;color:{fg}">{i:02d} / {total:02d}</td></tr></table>')
    title = (f'<div style="margin:18px 0 20px;font-size:25px;line-height:1.35;font-weight:900;letter-spacing:-0.8px">'
             f'{esc(item.get("title"))}</div>')
    paras = paragraphs(body)
    body_html = "".join(
        f'<p style="margin:0 0 14px;font-size:{17 if k == 0 else 15.5}px;line-height:1.8;'
        f'font-weight:{700 if k == 0 else 400}">{inline(p, strong)}</p>'
        for k, p in enumerate(paras))
    note_html = (f'<p style="margin:4px 0 0;padding-top:10px;border-top:1px solid {fg};font-size:13px;line-height:1.7">'
                 f'<b>참고</b> {inline(note, "font-weight:800")}</p>') if note else ""
    insight = ""
    if item.get("insight"):
        insight = (f'<div style="margin-top:26px;border-left:6px solid {acc};padding:2px 0 2px 14px">'
                   f'<div style="font-size:12.5px;font-weight:900;margin-bottom:6px">시사점</div>'
                   f'<div style="font-size:17px;line-height:1.6;font-weight:800;letter-spacing:-0.4px">'
                   f'{inline(item["insight"], "font-weight:900")}</div></div>')
    dev = ""
    if with_dev and (item.get("dev_impact") or item.get("dev_try")):
        chip = (f'&nbsp;<span style="background-color:{fg};color:{bg};font-size:12px;font-weight:800;padding:2px 8px">'
                f'{esc(tag(item.get("dev_tag")))}</span>') if item.get("dev_tag") else ""
        impact = (f'<p style="margin:8px 0 0;font-size:15px;line-height:1.75">{inline(item.get("dev_impact"), "font-weight:800")}</p>'
                  if item.get("dev_impact") else "")
        tryp = (f'<p style="margin:12px 0 0;padding-top:10px;border-top:2px dashed {fg};font-size:15px;line-height:1.7;font-weight:700">'
                f'<span style="display:block;font-size:12.5px;font-weight:900">지금 해볼 것</span>'
                f'{inline(item.get("dev_try"), "font-weight:900")}</p>') if item.get("dev_try") else ""
        dev = (f'<div style="margin-top:24px;border:3px solid {fg};padding:16px 18px">'
               f'<div style="font-size:13.5px;font-weight:900">개발자에게 미치는 영향{chip}</div>{impact}{tryp}</div>')
    flow = ""
    steps = ((item.get("flow") or {}).get("steps") or []) if with_dev else []
    if steps:
        rows = ""
        for st in steps:
            now = st.get("now")
            title_txt = esc(st.get("title"))
            if st.get("page") and web_url:
                title_txt = _e_link(f'{web_url.rstrip("/")}/{st["page"]}', title_txt, fg, "font-weight:500")
            rows += (f'<tr><td valign="top" width="58" style="padding:6px 0;font-family:{E_NUM};font-size:17px;'
                     f'color:{acc if now else fg}">{esc(st.get("date"))}</td>'
                     f'<td valign="top" style="padding:6px 0;font-family:{E_SANS};font-size:14px;line-height:1.55;'
                     f'font-weight:{800 if now else 500};color:{fg}">{title_txt}</td></tr>')
        summary = (f'<div style="font-size:15px;line-height:1.65;font-weight:700;margin:6px 0 8px">'
                   f'{inline(item["flow"].get("summary"), "font-weight:900")}</div>')
        flow = (f'<div style="margin-top:24px;border-top:2px solid {fg};padding-top:12px">'
                f'<div style="font-size:12.5px;font-weight:900">흐름 짚기</div>{summary}'
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table></div>')
    anchor = f'<a name="{prefix}-{i}" id="{prefix}-{i}"></a>'
    return _e_row(anchor + top + title + body_html + note_html + insight + dev + flow, bg, fg)


def _e_todo(news: list, web_url: str) -> str:
    tries = dev_tries(news)
    if not tries:
        return ""
    rows = "".join(
        f'<tr><td valign="top" width="44" style="border-top:3px solid #111111;padding:12px 0;font-family:{E_NUM};'
        f'font-size:28px;line-height:1;color:#2335ff">{i:02d}</td>'
        f'<td valign="top" style="border-top:3px solid #111111;padding:12px 0 14px 6px;font-family:{E_SANS};'
        f'font-size:15.5px;line-height:1.6;font-weight:700;color:#111111">{inline(n.get("dev_try"), "font-weight:900")}'
        f'<div style="font-size:12px;color:#777777;margin-top:4px">{esc(n.get("category"))}</div></td></tr>'
        for i, n in tries)
    inner = (f'{_e_sticker("개발자 체크리스트", "#2335ff", "#ffffff")}'
             f'<div style="margin:14px 0 16px;font-size:28px;line-height:1.2;font-weight:900;letter-spacing:-1px">'
             f'오늘 해볼 것 {len(tries)}가지</div>'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>')
    return _e_row(inner, "#ffffff", "#111111")


def _e_take(items: list) -> str:
    if not items:
        return ""
    strong = "font-weight:900;background-color:#111111;color:#ffffff;padding:0 2px"
    rows = "".join(
        f'<tr><td valign="top" width="28" style="border-top:3px solid #111111;padding:12px 0;font-size:18px;'
        f'font-weight:900;color:#111111">&rarr;</td>'
        f'<td valign="top" style="border-top:3px solid #111111;padding:12px 0 14px;font-family:{E_SANS};font-size:15.5px;'
        f'line-height:1.65;font-weight:600;color:#111111">{inline(t, strong)}</td></tr>' for t in items)
    inner = (f'<div style="font-size:30px;line-height:1.1;font-weight:900;letter-spacing:-1px;margin-bottom:16px">'
             f'핵심 테이크어웨이</div>'
             f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>')
    return _e_row(inner, "#ff3d1f", "#111111")


def render_email(data: dict, it_data: dict = None, web_url: str = "") -> str:
    date = data.get("date", "")
    ai = data.get("news", [])
    web = web_url.rstrip("/") + "/" if web_url else ""
    header_links = ""
    if web:
        header_links = (_e_link(web, "웹에서 보기", "#ffd400", "font-size:13px") + "&nbsp;&nbsp;"
                        + _e_link(web, "듣기", "#ffffff", "font-size:13px"))
    header = (f'<tr><td bgcolor="#111111" style="background-color:#111111;padding:14px 28px;font-family:{E_SANS}">'
              f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
              f'<td style="color:#ffffff;font-size:15px;font-weight:800">'
              f'<span style="background-color:#ffd400;color:#111111;font-family:{E_NUM};font-size:13px;padding:2px 6px">AI</span>'
              f'&nbsp; 데일리 브리핑</td><td align="right">{header_links}</td></tr></table></td></tr>')
    rows = [header,
            _e_cover("오늘의 한 줄", date, data.get("one_liner"), "#ffd400", "#111111", "#ffffff", "#111111",
                     "#111111", "#ff3d1f"),
            _e_toc(ai, web, "ai")]
    rows += [_e_story("ai", i, n, len(ai), True, web) for i, n in enumerate(ai, 1)]
    rows += [_e_todo(ai, web), _e_take(data.get("takeaways", []))]
    if it_data and it_data.get("news"):
        it = it_data["news"]
        rows += [_e_cover("국내 IT 회사 동향", it_data.get("date") or date, it_data.get("one_liner"),
                          "#2335ff", "#ffffff", "#111111", "#ffffff", "#3b4cff", "#111111"),
                 _e_toc(it, web, "it")]
        rows += [_e_story("it", i, n, len(it), False, web) for i, n in enumerate(it, 1)]
        rows.append(_e_take(it_data.get("takeaways", [])))
    footer = (f'<tr><td bgcolor="#111111" style="background-color:#111111;padding:24px 28px 32px;font-family:{E_SANS};'
              f'color:#9a9a9a;font-size:12.5px;line-height:1.7"><b style="color:#ffffff;font-size:15px">AI 데일리 브리핑</b>'
              f'&nbsp; {SITE_TAGLINE}<br>{esc(date)} · {COPYRIGHT}'
              + (f'<br>{_e_link(web, "웹에서 전체 보기", "#ffd400")}' if web else "")
              + '</td></tr>')
    rows.append(footer)
    preheader = (f'<div style="display:none;max-height:0;overflow:hidden;mso-hide:all">'
                 f'{esc(data.get("one_liner"))}</div>')
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light">
<title>AI Daily Briefing — {esc(date)}</title>
</head>
<body style="margin:0;padding:0;background-color:#111111;word-break:keep-all">
{preheader}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#111111" style="background-color:#111111">
<tr><td align="center" style="padding:0">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" style="width:100%;max-width:600px">
{"".join(r for r in rows if r)}
</table>
</td></tr>
</table>
</body>
</html>"""
