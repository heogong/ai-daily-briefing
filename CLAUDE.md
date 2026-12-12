## Project Overview

Automated AI news briefing generator that collects RSS news, analyzes it with Claude API, and publishes a daily Korean-language HTML newsletter to GitHub Pages with optional email distribution.

**Live site:** heogong.github.io/ai-daily-briefing/
**Schedule:** cron-job.org calls the GitHub `workflow_dispatch` API daily at KST 06:00. Do NOT add a `schedule:` trigger to the workflow (causes duplicate runs/emails). See `SCHEDULING.md`.

## Running the Pipeline

```bash
# Install dependencies
pip install anthropic feedparser requests

# Generate today's briefing locally
python ai_daily_briefing.py

# Send email to subscribers
python send_email.py
```

**Required environment variables:**
- `ANTHROPIC_API_KEY` — Claude API key
- `GMAIL_ADDRESS` / `GMAIL_APP_PASSWORD` — for email distribution
- `GCP_TTS_KEY` — optional, for MP3 audio generation

Output files are written to `output/` (gitignored). The GitHub Actions workflow copies them to `docs/` for GitHub Pages.

## Architecture

The main pipeline (`ai_daily_briefing.py`) runs in 4 steps:

1. **RSS Collection** — Fetches from 6 feeds (Google News EN/KO, TechCrunch, VentureBeat, The Verge), filters to last 24h KST, deduplicates by title. Auto-expands timeframe if fewer than 5 articles found.

2. **Claude Analysis** — Sends collected articles to Claude with a system prompt (no company context). The user message also carries the last `BRIEFING_LOOKBACK_DAYS` (default 7) days of archived story titles, each tagged `[MMDD-N]`, used both to avoid re-reporting and as refs for the per-story 'flow' timeline. The model selects 5 stories and returns structured JSON.

3. **JSON Parsing** — Triple-layer defense: regex extraction → auto-fix (unescaped quotes, HTML tags) → fallback ask Claude to repair. Then `inject_article_urls()` fills source URLs and `resolve_flow_refs()` checks each flow ref against the archive (unknown refs dropped; no valid refs → no flow).

4. **HTML/TTS Generation** — `briefing_html.render_web()` renders the 'magazine spread' design (yellow cover with giant date, per-story color spreads, developer impact box, flow timeline, 'today's checklist'). `send_email.py` renders a separate Gmail-safe version from JSON via `render_email()` (tables + inline styles), falling back to stripping the web HTML. Optionally generates Korean MP3 via GCP Text-to-Speech (Wavenet-D voice) with special character stripping and pronunciation substitutions.

**`ai_daily_briefing_openai.py`** is a parallel implementation using OpenAI gpt-4o instead of Claude — same pipeline, different API client.

## Key Files

| File | Purpose |
|------|---------|
| `ai_daily_briefing.py` | Main generator (Claude API) |
| `ai_daily_briefing_openai.py` | Alternative generator (OpenAI) |
| `briefing_html.py` | Web and email HTML renderers |
| `send_email.py` | Gmail SMTP distribution (renders email HTML from JSON) |
| `prune_audio.py` | Deletes `docs/**/ai_briefing_YYYY_MM_DD.mp3` older than `AUDIO_RETENTION_DAYS` (default 30, by filename date, KST) and strips the audio player from pages whose mp3 is gone |
| `subscribers.txt` | One email per line; lines starting with `#` are comments |
| `docs/` | GitHub Pages output (HTML, JSON, MP3 archives + index.html) |
| `.github/workflows/daily-briefing.yml` | CI/CD (`workflow_dispatch` only, `concurrency` guarded): generate → copy to docs/ → prune old mp3 → commit & push → send emails |
| `SCHEDULING.md` | External scheduler (cron-job.org) setup guide |

## JSON Output Schema

Claude returns JSON that gets parsed and used for both HTML rendering and archival:

```json
{
  "date": "2026.03.25 (수)",
  "one_liner": "one-sentence summary",
  "news": [
    {
      "number": 1,
      "category": "모델 릴리스|제품 업데이트|일자리·사회|산업 동향|글로벌 이슈",
      "title": "...",
      "body": "2-3 paragraph summary with **markdown emphasis**",
      "insight": "industry-wide implication",
      "dev_tag": "[바로 써보기]|[공부해 둘 것]|[주의]|[지켜보기]",
      "dev_impact": "what changes for working developers (2-3 sentences)",
      "dev_try": "one concrete thing a developer can try today",
      "flow": {
        "summary": "one-sentence trend across past stories",
        "steps": [
          {"date": "12/03", "title": "short label", "page": "ai_briefing_2026_12_03.html"},
          {"date": "12/12", "title": "today's label", "now": true}
        ]
      }
    }
  ],
  "takeaways": ["insight 1", "insight 2", "insight 3"]
}
```

The model returns `flow` as `{"summary", "refs": [{"ref": "MMDD-N", "label"}], "today"}`; `resolve_flow_refs()` converts it to the `steps` form above before saving. Older archives contain the removed `isu_*` fields, which the renderer ignores. The IT company JSON (`it_company_*.json`) has no `dev_*`/`flow` fields.

`**text**` markdown in `body` fields is converted to `<strong>` tags in the HTML renderer.
