# Lead Intelligence Agent — Claude Instructions

## What This Project Does
Pulls lead data from Follow Up Boss (FUB), analyzes performance metrics for the
"Property Insider Pro" source, and writes results to Google Sheets. Designed for
team analysis with per-agent breakdowns.

## BEFORE EVERY RUN — Read These Files
1. `memory/last-run.md` — what happened last time (avoid repeating findings)
2. `memory/insights.md` — accumulated patterns and learnings
3. `memory/self-improvement.md` — known issues and process improvements

## AFTER EVERY RUN — Update These Files
1. `memory/last-run.md` — overwrite with this run's findings
2. `memory/run-history.md` — APPEND a one-line trend summary (never overwrite)
3. `memory/insights.md` — ADD new patterns only (don't repeat existing ones)
4. `memory/self-improvement.md` — log what worked, what broke, what to watch
5. `memory/known-leads.json` — overwrite with latest lead cache

## Project Structure
```
lead-intelligence/
├── CLAUDE.md                  ← you are here
├── .env                       ← API keys and config (gitignored)
├── run.py                     ← main entry point
├── agents/
│   └── lead-analyzer.md      ← metric definitions and analysis logic
├── memory/
│   ├── last-run.md           ← most recent findings (overwritten each run)
│   ├── run-history.md        ← append-only trend log
│   ├── insights.md           ← accumulated learnings
│   ├── self-improvement.md   ← process improvement log
│   └── known-leads.json      ← lead cache (gitignored)
├── reports/                  ← dated markdown reports (backup)
├── skills/
│   ├── fub_client.py         ← FUB API client (auth, rate limiting, pagination)
│   ├── fetch_leads.py        ← pull all leads by source
│   ├── fetch_events.py       ← pull interaction history per lead
│   ├── fetch_deals.py        ← pull deal/revenue data
│   ├── analyze.py            ← all metric calculations
│   ├── sheets_client.py      ← Google Sheets writer
│   └── report_builder.py     ← assembles final report
└── credentials/              ← Google service account JSON (gitignored)
```

## How to Run
```bash
cd /home/user/Hiring/lead-intelligence
python run.py
```

Or ask Claude: "Run the lead analysis. Pull fresh data and generate today's report."

## Google Sheets Setup (one-time, uses ADC — no service account key file needed)
1. Go to https://console.cloud.google.com → create or select a project
2. Enable **Google Sheets API** and **Google Drive API**
3. Run in your terminal: `gcloud auth application-default login`
   - Opens a browser, sign in with your Google account
   - Credentials are saved to `~/.config/gcloud/application_default_credentials.json`
4. Create a Google Sheet (it's in your account — no sharing required)
5. Copy the Sheet ID from the URL (the long string between `/d/` and `/edit`)
6. Add to `.env`: `GOOGLE_SHEET_ID=your-sheet-id-here`

## Dependencies
```bash
pip install requests python-dotenv gspread google-auth
```

## FUB API Notes
- Auth: Basic auth — API key as username, blank password
- Rate limit: 120 req/min — client enforces 0.5s delay between requests
- Pagination: 100 per page, loop until `total` is reached
- Source filter: `?source=Property+Insider+Pro`
- Use `fields=allFields` to get full lead data in one pass

## Configuration (.env keys)
| Key | Description |
|-----|-------------|
| `FUB_API_KEY` | Your Follow Up Boss API key |
| `FUB_LEAD_SOURCES` | Comma-separated source names to analyze |
| `TRACKING_MODE` | `team` or `solo` |
| `MONTHLY_SPEND` | Dollar amount for cost/ROI (blank = skip) |
| `GOOGLE_SHEET_ID` | Google Sheet ID from URL |
| `REPORT_OUTPUT` | `sheets`, `markdown`, or `both` |

> **Auth note:** Google Sheets uses Application Default Credentials (ADC).
> No JSON key file required. Just run `gcloud auth application-default login` once.
