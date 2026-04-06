"""
Google Sheets writer for lead intelligence reports.
Uses Application Default Credentials (ADC) — no service account JSON key needed.

One-time setup:
1. Go to https://console.cloud.google.com
2. Enable "Google Sheets API" and "Google Drive API" for your project
3. Run: gcloud auth application-default login
   (opens a browser, sign in with your Google account)
4. Create a Google Sheet (you own it, so no sharing needed)
5. Copy the Sheet ID from the URL and set GOOGLE_SHEET_ID in .env

ADC credential precedence (google-auth picks the first one found):
  1. GOOGLE_APPLICATION_CREDENTIALS env var (if set)
  2. gcloud ADC file (~/.config/gcloud/application_default_credentials.json)
  3. GCE/GKE/Cloud Run metadata server (if running on GCP)
"""

import os
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
SHEET_NAME = os.getenv("GOOGLE_SHEET_NAME", "Lead Intelligence")


def _get_client():
    """Return an authenticated gspread client using ADC."""
    try:
        import gspread
        import google.auth
    except ImportError:
        raise RuntimeError(
            "Missing dependencies. Run: pip install gspread google-auth"
        )

    if not SHEET_ID:
        raise RuntimeError(
            "GOOGLE_SHEET_ID not set in .env.\n"
            "Copy the ID from your Google Sheet URL and add it to .env."
        )

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]

    try:
        creds, _ = google.auth.default(scopes=scopes)
    except google.auth.exceptions.DefaultCredentialsError:
        raise RuntimeError(
            "No Application Default Credentials found.\n"
            "Run: gcloud auth application-default login\n"
            "Then re-run this script."
        )

    return gspread.authorize(creds)


def _get_or_create_tab(spreadsheet, tab_name: str):
    """Get an existing worksheet or create it."""
    try:
        return spreadsheet.worksheet(tab_name)
    except Exception:
        return spreadsheet.add_worksheet(title=tab_name, rows=1000, cols=30)


def write_summary_tab(spreadsheet, analysis: dict) -> None:
    """Write executive summary to 'Summary' tab."""
    ws = _get_or_create_tab(spreadsheet, "Summary")
    r = analysis
    run_date = r["run_date"]

    rows = [
        ["Lead Intelligence Report", run_date],
        [""],
        ["EXECUTIVE SUMMARY"],
        ["Total Leads", r["total_leads"]],
        ["Appointment Rate", f"{r['appt_rate']}%"],
        ["Close Rate", f"{r['close_rate']}%"],
        ["Total Closings", r["closed_count"]],
        ["Total Revenue", f"${r['total_revenue']:,.0f}"],
        ["Revenue per Lead", f"${r['revenue_per_lead']:,.2f}"],
        ["Median Response Time (hrs)", r["median_response_hours"] or "N/A"],
        ["Never Contacted", len(r["never_contacted"])],
        ["Stale Leads (30+ days)", len(r["stale_leads"])],
        ["Avg Lead Quality Score", r["avg_quality"]],
    ]
    ws.clear()
    ws.update("A1", rows)


def write_leads_by_month_tab(spreadsheet, analysis: dict) -> None:
    ws = _get_or_create_tab(spreadsheet, "Leads by Month")
    rows = [["Month", "Lead Count", "Change"]]
    prev = None
    for month, count in analysis["leads_by_month"].items():
        chg = (count - prev) if prev is not None else ""
        rows.append([month, count, chg])
        prev = count
    ws.clear()
    ws.update("A1", rows)


def write_agents_tab(spreadsheet, analysis: dict) -> None:
    ws = _get_or_create_tab(spreadsheet, "Agent Performance")
    rows = [[
        "Agent", "Total Leads", "Appt Rate %", "Close Rate %",
        "Median Response (hrs)", "Revenue", "Avg Quality", "Stale Leads", "Never Contacted"
    ]]
    for a in analysis["agent_stats"]:
        rows.append([
            a["name"],
            a["total_leads"],
            a["appt_rate"],
            a["close_rate"],
            a["median_response_hours"] or "N/A",
            a["revenue"],
            a["avg_quality"],
            a["stale_count"],
            a["never_contacted"],
        ])
    ws.clear()
    ws.update("A1", rows)


def write_stale_leads_tab(spreadsheet, analysis: dict) -> None:
    ws = _get_or_create_tab(spreadsheet, "Stale Leads")
    rows = [["Name", "Agent", "Days Stale", "Stage", "Phone"]]
    for lead in analysis["stale_leads"]:
        rows.append([
            lead["name"],
            lead["assigned_name"],
            lead["days_since_activity"],
            lead["stage"],
            lead.get("phone") or "",
        ])
    ws.clear()
    ws.update("A1", rows)


def write_never_contacted_tab(spreadsheet, analysis: dict) -> None:
    ws = _get_or_create_tab(spreadsheet, "Never Contacted")
    rows = [["Name", "Agent", "Stage", "Days Since Created"]]
    from datetime import datetime as dt
    now = dt.now()
    for lead in analysis["never_contacted"]:
        created = lead.get("created")
        age = (now.date() - created.date()).days if created else "?"
        rows.append([
            lead["name"],
            lead["assigned_name"],
            lead["stage"],
            age,
        ])
    ws.clear()
    ws.update("A1", rows)


def write_quality_tab(spreadsheet, analysis: dict) -> None:
    ws = _get_or_create_tab(spreadsheet, "Lead Quality")
    total = analysis["total_leads"]
    qd = analysis["quality_dist"]
    rows = [
        ["Quality Tier", "Count", "Percentage"],
        ["High (7-10)", qd["high"], f"{qd['high']/total*100:.1f}%" if total else "0%"],
        ["Medium (4-6)", qd["medium"], f"{qd['medium']/total*100:.1f}%" if total else "0%"],
        ["Low (1-3)", qd["low"], f"{qd['low']/total*100:.1f}%" if total else "0%"],
        [""],
        ["Average Score", analysis["avg_quality"]],
    ]
    ws.clear()
    ws.update("A1", rows)


def write_speed_by_day_tab(spreadsheet, analysis: dict) -> None:
    ws = _get_or_create_tab(spreadsheet, "Speed by Day")
    rows = [["Day of Week", "Median Response (hrs)"]]
    day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for day in day_order:
        rows.append([day, analysis["speed_by_day"].get(day) or "N/A"])
    ws.clear()
    ws.update("A1", rows)


def write_run_history_tab(spreadsheet, analysis: dict) -> None:
    """Append a row to the Run History tab (never overwrites)."""
    ws = _get_or_create_tab(spreadsheet, "Run History")
    # Check if header exists
    try:
        first_row = ws.row_values(1)
    except Exception:
        first_row = []

    if not first_row:
        ws.append_row([
            "Date", "Total Leads", "Appt Rate %", "Close Rate %",
            "Median Response (hrs)", "Total Revenue", "Stale Leads", "Never Contacted"
        ])

    ws.append_row([
        analysis["run_date"],
        analysis["total_leads"],
        analysis["appt_rate"],
        analysis["close_rate"],
        analysis["median_response_hours"] or "N/A",
        analysis["total_revenue"],
        len(analysis["stale_leads"]),
        len(analysis["never_contacted"]),
    ])


def write_to_sheets(analysis: dict) -> str:
    """
    Write all analysis data to Google Sheets.
    Returns the sheet URL.
    """
    client = _get_client()
    spreadsheet = client.open_by_key(SHEET_ID)

    print("  Writing to Google Sheets...")
    write_summary_tab(spreadsheet, analysis)
    write_leads_by_month_tab(spreadsheet, analysis)
    write_agents_tab(spreadsheet, analysis)
    write_stale_leads_tab(spreadsheet, analysis)
    write_never_contacted_tab(spreadsheet, analysis)
    write_quality_tab(spreadsheet, analysis)
    write_speed_by_day_tab(spreadsheet, analysis)
    write_run_history_tab(spreadsheet, analysis)

    url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}"
    print(f"  → Sheet updated: {url}")
    return url


def is_sheets_configured() -> bool:
    """Check if Google Sheets is configured (sheet ID set + ADC available)."""
    if not SHEET_ID:
        return False
    # Check if ADC credentials exist (gcloud ADC or GOOGLE_APPLICATION_CREDENTIALS)
    adc_path = Path.home() / ".config" / "gcloud" / "application_default_credentials.json"
    explicit_creds = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    return adc_path.exists() or bool(explicit_creds)
