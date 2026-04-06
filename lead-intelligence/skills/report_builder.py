"""
Assembles the final markdown report from analysis results.
Also saves to the reports/ folder as a dated file.
"""

import os
import json
from datetime import datetime
from pathlib import Path


def fmt_currency(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"${val:,.0f}"


def fmt_hours(h: float | None) -> str:
    if h is None:
        return "N/A"
    if h < 1:
        return f"{int(h * 60)}m"
    if h < 24:
        return f"{h:.1f}h"
    days = int(h // 24)
    rem = h % 24
    return f"{days}d {rem:.0f}h"


def fmt_pct(p: float | None) -> str:
    if p is None:
        return "N/A"
    return f"{p:.1f}%"


def load_last_run() -> dict:
    path = Path("memory/last-run.md")
    if not path.exists():
        return {}
    text = path.read_text()
    # Extract key numbers from last run for comparison
    result = {}
    for line in text.splitlines():
        if "Total leads:" in line:
            try:
                result["total_leads"] = int(line.split(":")[-1].strip().split()[0])
            except (ValueError, IndexError):
                pass
        if "Close rate:" in line:
            try:
                result["close_rate"] = float(line.split(":")[-1].strip().replace("%", ""))
            except (ValueError, IndexError):
                pass
        if "Median response:" in line:
            try:
                result["median_response"] = line.split(":")[-1].strip()
            except (ValueError, IndexError):
                pass
    return result


def delta(current: float | None, previous: float | None, higher_is_better: bool = True) -> str:
    if current is None or previous is None:
        return ""
    diff = current - previous
    if abs(diff) < 0.01:
        return " (unchanged)"
    direction = "▲" if diff > 0 else "▼"
    good = (diff > 0) == higher_is_better
    sign = "+" if diff > 0 else ""
    tag = "better" if good else "worse"
    return f" ({direction} {sign}{diff:.1f} — {tag})"


def build_report(analysis: dict, source_name: str = "Property Insider Pro") -> str:
    r = analysis
    last = load_last_run()
    run_date = r["run_date"]

    lines = []

    # ── Header ────────────────────────────────────────────────────────────────
    lines += [
        f"# Lead Intelligence Report — {run_date}",
        f"**Source:** {source_name}  |  **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}",
        "",
    ]

    # ── Executive Summary ─────────────────────────────────────────────────────
    lines += ["## Executive Summary", ""]

    summary_bullets = []

    # Lead volume
    months = list(r["leads_by_month"].items())
    if months:
        latest_month, latest_count = months[-1]
        if len(months) >= 2:
            prev_count = months[-2][1]
            trend = f" ({'+' if latest_count >= prev_count else ''}{latest_count - prev_count} vs prior month)"
        else:
            trend = ""
        summary_bullets.append(f"**{r['total_leads']} total leads** from Property Insider Pro. {latest_count} arrived in {latest_month}{trend}.")

    # Response time
    if r["median_response_hours"] is not None:
        never = len(r["never_contacted"])
        slow = len(r["slow_response_leads"])
        summary_bullets.append(
            f"**Median response time: {fmt_hours(r['median_response_hours'])}**. "
            f"{never} leads never contacted. {slow} leads took >24h to reach."
        )

    # Conversion
    summary_bullets.append(
        f"**Funnel:** {fmt_pct(r['appt_rate'])} appointment rate → {fmt_pct(r['close_rate'])} close rate. "
        f"{r['closed_count']} closings total."
    )

    # Stale
    if r["stale_leads"]:
        summary_bullets.append(
            f"**{len(r['stale_leads'])} stale leads** with no activity in {30}+ days — immediate follow-up needed."
        )

    for b in summary_bullets:
        lines.append(f"- {b}")
    lines.append("")

    # ── Leads by Month ─────────────────────────────────────────────────────────
    lines += ["## Lead Volume by Month", ""]
    lines += ["| Month | Leads | Change |", "|-------|-------|--------|"]
    prev = None
    for month, count in r["leads_by_month"].items():
        if prev is not None:
            chg = count - prev
            chg_str = f"{'+' if chg >= 0 else ''}{chg}"
        else:
            chg_str = "—"
        lines.append(f"| {month} | {count} | {chg_str} |")
        prev = count
    lines.append("")

    # ── Conversion Funnel ─────────────────────────────────────────────────────
    lines += ["## Conversion Funnel", ""]
    appt_delta = delta(r["appt_rate"], None)
    close_delta = delta(r["close_rate"], last.get("close_rate"), higher_is_better=True)
    lines += [
        f"| Stage | Count | Rate |",
        f"|-------|-------|------|",
        f"| Total Leads | {r['total_leads']} | 100% |",
        f"| Appointment Set | {r['appt_count']} | {fmt_pct(r['appt_rate'])}{appt_delta} |",
        f"| Closed / Won | {r['closed_count']} | {fmt_pct(r['close_rate'])}{close_delta} |",
        "",
    ]

    # ── Response Time ─────────────────────────────────────────────────────────
    lines += ["## Speed to Lead", ""]
    lines += [
        f"- **Mean response time:** {fmt_hours(r['mean_response_hours'])}",
        f"- **Median response time:** {fmt_hours(r['median_response_hours'])}",
        f"- **Never contacted:** {len(r['never_contacted'])} leads",
        f"- **Responded in >24h:** {len(r['slow_response_leads'])} leads",
        "",
    ]

    if r["never_contacted"]:
        lines += ["**Leads never contacted (top 10):**", ""]
        lines += ["| Name | Agent | Stage | Days Since Created |", "|------|-------|-------|--------------------|"]
        for lead in r["never_contacted"][:10]:
            age = (datetime.now().date() - lead["created"].date()).days if lead["created"] else "?"
            lines.append(f"| {lead['name']} | {lead['assigned_name']} | {lead['stage']} | {age} days |")
        lines.append("")

    # Speed by day of week
    if r["speed_by_day"]:
        lines += ["**Median response time by day lead arrived:**", ""]
        lines += ["| Day | Median Response |", "|-----|----------------|"]
        day_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        for day in day_order:
            val = r["speed_by_day"].get(day)
            lines.append(f"| {day} | {fmt_hours(val)} |")
        lines.append("")

    # ── Revenue ───────────────────────────────────────────────────────────────
    lines += ["## Revenue", ""]
    lines += [
        f"- **Total revenue from closed deals:** {fmt_currency(r['total_revenue'])}",
        f"- **Revenue per lead:** {fmt_currency(r['revenue_per_lead'])}",
        "",
    ]

    # ── Lead Quality ─────────────────────────────────────────────────────────
    lines += ["## Lead Quality Distribution", ""]
    qd = r["quality_dist"]
    total = r["total_leads"]
    lines += [
        f"| Score Tier | Count | % |",
        f"|------------|-------|---|",
        f"| High (7–10) | {qd['high']} | {fmt_pct(qd['high']/total*100 if total else 0)} |",
        f"| Medium (4–6) | {qd['medium']} | {fmt_pct(qd['medium']/total*100 if total else 0)} |",
        f"| Low (1–3) | {qd['low']} | {fmt_pct(qd['low']/total*100 if total else 0)} |",
        f"",
        f"**Average quality score:** {r['avg_quality']} / 10",
        "",
    ]

    # ── Stale Leads ───────────────────────────────────────────────────────────
    lines += [f"## Stale Leads ({len(r['stale_leads'])} leads, {30}+ days no activity)", ""]
    if r["stale_leads"]:
        lines += ["| Name | Agent | Days Stale | Stage | Phone |", "|------|-------|------------|-------|-------|"]
        for lead in r["stale_leads"][:25]:
            phone = lead.get("phone") or "—"
            lines.append(
                f"| {lead['name']} | {lead['assigned_name']} | "
                f"{lead['days_since_activity']} | {lead['stage']} | {phone} |"
            )
    else:
        lines.append("No stale leads. Great job!")
    lines.append("")

    # ── Agent Performance ─────────────────────────────────────────────────────
    lines += ["## Agent Performance", ""]
    lines += [
        "| Agent | Leads | Appt% | Close% | Med. Response | Revenue | Avg Quality | Stale | Never Contacted |",
        "|-------|-------|-------|--------|---------------|---------|-------------|-------|-----------------|",
    ]
    for a in r["agent_stats"]:
        lines.append(
            f"| {a['name']} | {a['total_leads']} | {a['appt_rate']}% | {a['close_rate']}% | "
            f"{fmt_hours(a['median_response_hours'])} | {fmt_currency(a['revenue'])} | "
            f"{a['avg_quality']}/10 | {a['stale_count']} | {a['never_contacted']} |"
        )
    lines.append("")

    # ── Cost / ROI ────────────────────────────────────────────────────────────
    if r["cost_metrics"]:
        cm = r["cost_metrics"]
        lines += ["## Cost & ROI", ""]
        lines += [
            f"- **Monthly spend:** {fmt_currency(cm['monthly_spend'])}",
            f"- **Cost per lead:** {fmt_currency(cm['cost_per_lead'])}",
            f"- **Cost per appointment:** {fmt_currency(cm['cost_per_appt'])}",
            f"- **Cost per closing:** {fmt_currency(cm['cost_per_closing'])}",
            f"- **ROI:** {fmt_pct(cm['roi_pct'])}",
            "",
        ]

    # ── Action Items ──────────────────────────────────────────────────────────
    lines += ["## Action Items", ""]
    actions = []

    if r["never_contacted"]:
        actions.append(f"Contact {len(r['never_contacted'])} leads that have never been reached.")
    if r["median_response_hours"] and r["median_response_hours"] > 5:
        actions.append(f"Median response time is {fmt_hours(r['median_response_hours'])} — aim for under 1 hour.")
    if r["stale_leads"]:
        actions.append(f"Re-engage {len(r['stale_leads'])} stale leads before they go cold permanently.")
    if r["agent_stats"]:
        worst = max(r["agent_stats"], key=lambda a: a.get("median_response_hours") or 9999)
        if worst.get("median_response_hours") and worst["median_response_hours"] > 24:
            actions.append(f"Work with {worst['name']} on response speed — median {fmt_hours(worst['median_response_hours'])}.")
        best = max(r["agent_stats"], key=lambda a: a["close_rate"])
        if best["close_rate"] > 0:
            actions.append(f"Replicate {best['name']}'s approach — highest close rate at {best['close_rate']}%.")

    speed_vals = [(day, v) for day, v in r["speed_by_day"].items() if v is not None]
    if speed_vals:
        slowest_day = max(speed_vals, key=lambda x: x[1])
        fastest_day = min(speed_vals, key=lambda x: x[1])
        if slowest_day[1] > fastest_day[1] * 2:
            actions.append(
                f"{slowest_day[0]} leads wait {fmt_hours(slowest_day[1])} vs {fmt_hours(fastest_day[1])} on {fastest_day[0]} — add coverage on {slowest_day[0]}."
            )

    if not actions:
        actions.append("No urgent actions — maintain current performance.")

    for a in actions:
        lines.append(f"- {a}")
    lines.append("")

    # ── Comparison to Last Run ─────────────────────────────────────────────────
    if last:
        lines += ["## Comparison to Last Run", ""]
        if "total_leads" in last:
            diff = r["total_leads"] - last["total_leads"]
            lines.append(f"- Total leads: {last['total_leads']} → {r['total_leads']} ({'+' if diff >= 0 else ''}{diff})")
        if "close_rate" in last:
            lines.append(f"- Close rate: {last['close_rate']}% → {r['close_rate']}%{delta(r['close_rate'], last['close_rate'])}")
        lines.append("")

    return "\n".join(lines)


def save_report(report_text: str, run_date: str) -> str:
    """Save report to reports/ folder. Returns the file path."""
    reports_dir = Path("reports")
    reports_dir.mkdir(exist_ok=True)
    path = reports_dir / f"report-{run_date}.md"
    path.write_text(report_text)
    return str(path)
