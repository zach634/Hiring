#!/usr/bin/env python3
"""
Lead Intelligence Agent — Main Orchestrator
Run: python run.py

Before running: ensure .env is configured with FUB_API_KEY.
For Google Sheets output: complete Google Sheets setup in CLAUDE.md.
"""

import os
import sys
import json
from datetime import datetime
from pathlib import Path

# Ensure skills/ is importable
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv()

from skills.fub_client import test_connection
from skills.fetch_leads import fetch_leads
from skills.fetch_events import fetch_events_for_leads
from skills.fetch_deals import fetch_all_deals
from skills.analyze import run_analysis
from skills.report_builder import build_report, save_report
from skills.sheets_client import write_to_sheets, is_sheets_configured


def banner(msg: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {msg}")
    print(f"{'='*60}")


def update_memory(analysis: dict, report_text: str) -> None:
    """Update all memory files after a successful run."""
    memory = Path("memory")
    memory.mkdir(exist_ok=True)

    run_date = analysis["run_date"]

    # 1. Overwrite last-run.md
    last_run_lines = [
        f"# Last Run: {run_date}",
        "",
        f"- Total leads: {analysis['total_leads']}",
        f"- Appointment rate: {analysis['appt_rate']}%",
        f"- Close rate: {analysis['close_rate']}%",
        f"- Median response: {analysis['median_response_hours']}h",
        f"- Never contacted: {len(analysis['never_contacted'])}",
        f"- Stale leads: {len(analysis['stale_leads'])}",
        f"- Total revenue: ${analysis['total_revenue']:,.0f}",
        f"- Avg lead quality: {analysis['avg_quality']}/10",
        "",
        "## Agent Summary",
    ]
    for a in analysis["agent_stats"]:
        last_run_lines.append(
            f"- {a['name']}: {a['total_leads']} leads, {a['close_rate']}% close, "
            f"{a['median_response_hours']}h response"
        )
    (memory / "last-run.md").write_text("\n".join(last_run_lines))

    # 2. Append to run-history.md
    history_path = memory / "run-history.md"
    history_line = (
        f"| {run_date} | {analysis['total_leads']} | {analysis['appt_rate']}% | "
        f"{analysis['close_rate']}% | {analysis['median_response_hours']}h | "
        f"${analysis['total_revenue']:,.0f} | {len(analysis['stale_leads'])} stale |"
    )
    if not history_path.exists():
        header = "| Date | Leads | Appt% | Close% | Med. Response | Revenue | Stale |\n"
        header += "|------|-------|-------|--------|---------------|---------|-------|\n"
        history_path.write_text(header + history_line + "\n")
    else:
        with history_path.open("a") as f:
            f.write(history_line + "\n")

    # 3. Cache leads to known-leads.json
    leads_cache = []
    for lead in analysis["enriched_leads"]:
        leads_cache.append({
            "id": lead["id"],
            "name": lead["name"],
            "stage": lead["stage"],
            "created_month": lead["created_month"],
            "assigned_name": lead["assigned_name"],
            "quality_score": lead["quality_score"],
        })
    (memory / "known-leads.json").write_text(json.dumps(leads_cache, indent=2))

    # 4. Append to self-improvement.md
    improvement_path = memory / "self-improvement.md"
    imp_lines = [
        f"\n## Run {run_date}",
        f"- Pulled {analysis['total_leads']} leads successfully",
    ]
    if analysis["median_response_hours"] and analysis["median_response_hours"] > 5:
        imp_lines.append("- Watch: response time still above 5h — worth flagging each run")
    if len(analysis["never_contacted"]) > 0:
        imp_lines.append(f"- Watch: {len(analysis['never_contacted'])} leads still never contacted")

    with improvement_path.open("a") as f:
        f.write("\n".join(imp_lines) + "\n")

    # 5. Ensure insights.md exists
    insights_path = memory / "insights.md"
    if not insights_path.exists():
        insights_path.write_text(
            "# Accumulated Insights\n\n"
            "_Patterns discovered across runs. Added automatically — do not overwrite._\n\n"
        )

    print("  Memory files updated.")


def main():
    banner("Lead Intelligence Agent — Starting")

    # ── Step 1: Test API connection ───────────────────────────────────────────
    print("\n[1/5] Testing Follow Up Boss API connection...")
    try:
        result = test_connection()
        account = result.get("account", {})
        account_name = account.get("name") or account.get("account") or "your account"
        print(f"  ✓ Connected to FUB — {account_name}")
    except Exception as e:
        print(f"\n  ✗ API connection failed:\n  {e}")
        sys.exit(1)

    # ── Step 2: Fetch leads ───────────────────────────────────────────────────
    print("\n[2/5] Fetching leads from Property Insider Pro...")
    try:
        leads = fetch_leads()
        if not leads:
            print("  No leads found for the configured source(s). Check FUB_LEAD_SOURCES in .env.")
            sys.exit(0)
    except Exception as e:
        print(f"  ✗ Failed to fetch leads: {e}")
        sys.exit(1)

    # ── Step 3: Fetch events and deals ────────────────────────────────────────
    print(f"\n[3/5] Fetching interaction history for {len(leads)} leads...")
    try:
        events_by_lead = fetch_events_for_leads(leads)
    except Exception as e:
        print(f"  ✗ Failed to fetch events: {e}")
        print("  Continuing with empty event data...")
        events_by_lead = {}

    print("\n  Fetching deals...")
    try:
        deals = fetch_all_deals()
    except Exception as e:
        print(f"  ✗ Failed to fetch deals: {e}")
        print("  Continuing with empty deal data...")
        deals = []

    # ── Step 4: Run analysis ──────────────────────────────────────────────────
    print("\n[4/5] Running analysis...")
    try:
        analysis = run_analysis(leads, events_by_lead, deals)
    except Exception as e:
        print(f"  ✗ Analysis failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    # ── Step 5: Generate report ───────────────────────────────────────────────
    print("\n[5/5] Generating report...")
    report_output = os.getenv("REPORT_OUTPUT", "sheets").lower()

    report_text = build_report(analysis)
    report_path = save_report(report_text, analysis["run_date"])
    print(f"  Markdown backup saved: {report_path}")

    sheet_url = None
    if report_output in ("sheets", "both"):
        if is_sheets_configured():
            try:
                sheet_url = write_to_sheets(analysis)
            except Exception as e:
                print(f"  ✗ Google Sheets write failed: {e}")
                print("  Report saved to markdown as fallback.")
        else:
            print(
                "\n  ⚠ Google Sheets not configured yet.\n"
                "  Follow the setup steps in CLAUDE.md > Google Sheets Setup.\n"
                "  Report saved to markdown in the meantime."
            )

    # ── Update memory ─────────────────────────────────────────────────────────
    update_memory(analysis, report_text)

    # ── Print executive summary ───────────────────────────────────────────────
    banner("Executive Summary")
    print(f"\nSource: Property Insider Pro  |  Run date: {analysis['run_date']}\n")
    print(f"  Total leads:        {analysis['total_leads']}")
    print(f"  Appointment rate:   {analysis['appt_rate']}%")
    print(f"  Close rate:         {analysis['close_rate']}%")
    print(f"  Median response:    {analysis['median_response_hours']}h")
    print(f"  Never contacted:    {len(analysis['never_contacted'])} leads")
    print(f"  Stale leads:        {len(analysis['stale_leads'])} leads")
    print(f"  Total revenue:      ${analysis['total_revenue']:,.0f}")
    print(f"  Avg lead quality:   {analysis['avg_quality']}/10")

    if analysis["agent_stats"]:
        print("\n  Agent Leaderboard (by close rate):")
        for a in analysis["agent_stats"][:5]:
            print(f"    {a['name']:<25} close: {a['close_rate']}%  |  response: {a['median_response_hours']}h")

    print(f"\n  Full report: {report_path}")
    if sheet_url:
        print(f"  Google Sheet: {sheet_url}")

    banner("Done")


if __name__ == "__main__":
    main()
