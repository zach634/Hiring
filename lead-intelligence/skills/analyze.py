"""
All metric calculations for the lead intelligence agent.
Input: leads list, events dict, deals list
Output: structured analysis dict ready for report building
"""

import os
import statistics
from datetime import datetime, timezone
from collections import defaultdict
from dotenv import load_dotenv

from skills.fetch_events import (
    get_first_outbound_event,
    has_inbound_response,
    get_last_activity_date,
)
from skills.fetch_deals import build_deals_by_person, get_won_deal_value, get_won_deals

load_dotenv()

CLOSED_STAGES = {"closed", "past client", "won", "sold"}
APPOINTMENT_STAGES = {"appointment set", "met", "under contract", "closed", "past client", "won", "sold"}
DEAD_STAGES = {"inactive", "trash", "dead", "unqualified"}
STALE_DAYS = 30


def parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S+00:00", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(s[:len(fmt)], fmt)
            return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def hours_between(a: datetime, b: datetime) -> float:
    return abs((b - a).total_seconds()) / 3600


def run_analysis(
    leads: list[dict],
    events_by_lead: dict[int, list[dict]],
    deals: list[dict],
) -> dict:
    """
    Run all metrics. Returns a structured dict with all analysis results.
    """
    monthly_spend = None
    spend_str = os.getenv("MONTHLY_SPEND", "").strip()
    if spend_str:
        try:
            monthly_spend = float(spend_str.replace("$", "").replace(",", ""))
        except ValueError:
            pass

    deals_by_person = build_deals_by_person(deals)
    now = now_utc()

    # ── Per-lead data enrichment ──────────────────────────────────────────────
    enriched = []
    for lead in leads:
        pid = lead.get("id")
        events = events_by_lead.get(pid, [])
        person_deals = deals_by_person.get(pid, [])

        stage = (lead.get("stage") or "").strip().lower()
        created_str = lead.get("created") or lead.get("createdTime") or lead.get("createdAt")
        created = parse_dt(created_str)
        assigned_id = lead.get("assignedUserId") or lead.get("ownerId")
        assigned_name = (
            lead.get("assignedUser") or
            lead.get("ownerName") or
            lead.get("assignedTo") or
            "Unassigned"
        )
        if isinstance(assigned_name, dict):
            assigned_name = assigned_name.get("name") or assigned_name.get("email") or "Unassigned"

        first_outbound = get_first_outbound_event(events)
        first_outbound_dt = parse_dt(first_outbound["createdTime"]) if first_outbound else None
        response_hours = (
            hours_between(created, first_outbound_dt)
            if created and first_outbound_dt else None
        )

        last_activity_str = get_last_activity_date(events)
        last_activity = parse_dt(last_activity_str)
        days_since_activity = (
            (now - last_activity).days if last_activity else None
        )

        has_response = has_inbound_response(events)
        won_value = get_won_deal_value(person_deals)

        # Lead quality score
        quality = 0
        if lead.get("emails") or lead.get("email"):
            quality += 1
        if lead.get("phones") or lead.get("phone"):
            quality += 1
        if lead.get("propertyAddress") or lead.get("priceMin") or lead.get("priceMax"):
            quality += 1
        if has_response:
            quality += 2
        if stage in APPOINTMENT_STAGES - {"appointment set"}:
            quality += 2
        elif stage == "appointment set":
            quality += 2
        elif stage in {"active", "met"}:
            quality += 1
        if last_activity and (now - last_activity).days <= 30:
            quality += 1
        if person_deals:
            quality += 1
        quality = min(quality, 10)

        enriched.append({
            "id": pid,
            "name": lead.get("name") or lead.get("displayName") or f"Lead #{pid}",
            "stage": stage,
            "created": created,
            "created_month": created.strftime("%Y-%m") if created else "Unknown",
            "assigned_id": assigned_id,
            "assigned_name": assigned_name,
            "response_hours": response_hours,
            "last_activity": last_activity,
            "days_since_activity": days_since_activity,
            "has_inbound_response": has_response,
            "won_value": won_value,
            "quality_score": quality,
            "deals": person_deals,
            "phone": (lead.get("phones") or [{}])[0].get("value") if lead.get("phones") else lead.get("phone", ""),
        })

    total = len(enriched)

    # ── 1. Total leads by month ───────────────────────────────────────────────
    by_month: dict[str, int] = defaultdict(int)
    for e in enriched:
        by_month[e["created_month"]] += 1
    leads_by_month = dict(sorted(by_month.items()))

    # ── 2 & 3. Conversion rates ───────────────────────────────────────────────
    appt_count = sum(1 for e in enriched if e["stage"] in APPOINTMENT_STAGES)
    closed_count = sum(1 for e in enriched if e["stage"] in CLOSED_STAGES)
    appt_rate = (appt_count / total * 100) if total else 0
    close_rate = (closed_count / total * 100) if total else 0

    # ── 4. Response time ─────────────────────────────────────────────────────
    response_times = [e["response_hours"] for e in enriched if e["response_hours"] is not None]
    mean_response = statistics.mean(response_times) if response_times else None
    median_response = statistics.median(response_times) if response_times else None
    never_contacted = [e for e in enriched if e["response_hours"] is None and e["stage"] not in DEAD_STAGES]
    slow_response = [e for e in enriched if e["response_hours"] and e["response_hours"] > 24]

    # ── 5. Revenue per lead ──────────────────────────────────────────────────
    total_revenue = sum(e["won_value"] for e in enriched)
    revenue_per_lead = (total_revenue / total) if total else 0

    # ── 6. Lead quality distribution ─────────────────────────────────────────
    quality_dist = {"low": 0, "medium": 0, "high": 0}
    for e in enriched:
        q = e["quality_score"]
        if q <= 3:
            quality_dist["low"] += 1
        elif q <= 6:
            quality_dist["medium"] += 1
        else:
            quality_dist["high"] += 1

    avg_quality = statistics.mean(e["quality_score"] for e in enriched) if enriched else 0

    # ── 7. Stale leads ───────────────────────────────────────────────────────
    stale = [
        e for e in enriched
        if e["stage"] not in CLOSED_STAGES | DEAD_STAGES
        and e["days_since_activity"] is not None
        and e["days_since_activity"] >= STALE_DAYS
    ]
    stale.sort(key=lambda x: x["days_since_activity"], reverse=True)

    # ── 8. Agent performance ─────────────────────────────────────────────────
    agents: dict[str, dict] = {}
    for e in enriched:
        name = e["assigned_name"]
        if name not in agents:
            agents[name] = {
                "name": name,
                "leads": [],
            }
        agents[name]["leads"].append(e)

    agent_stats = []
    for name, data in agents.items():
        a_leads = data["leads"]
        a_total = len(a_leads)
        a_appt = sum(1 for l in a_leads if l["stage"] in APPOINTMENT_STAGES)
        a_closed = sum(1 for l in a_leads if l["stage"] in CLOSED_STAGES)
        a_response = [l["response_hours"] for l in a_leads if l["response_hours"] is not None]
        a_revenue = sum(l["won_value"] for l in a_leads)
        a_stale = sum(
            1 for l in a_leads
            if l["stage"] not in CLOSED_STAGES | DEAD_STAGES
            and l["days_since_activity"] is not None
            and l["days_since_activity"] >= STALE_DAYS
        )

        agent_stats.append({
            "name": name,
            "total_leads": a_total,
            "appt_rate": round(a_appt / a_total * 100, 1) if a_total else 0,
            "close_rate": round(a_closed / a_total * 100, 1) if a_total else 0,
            "median_response_hours": round(statistics.median(a_response), 1) if a_response else None,
            "revenue": a_revenue,
            "avg_quality": round(statistics.mean(l["quality_score"] for l in a_leads), 1),
            "stale_count": a_stale,
            "never_contacted": sum(1 for l in a_leads if l["response_hours"] is None and l["stage"] not in DEAD_STAGES),
        })

    agent_stats.sort(key=lambda x: x["close_rate"], reverse=True)

    # ── 9. Cost per lead / ROI ───────────────────────────────────────────────
    cost_metrics = None
    if monthly_spend:
        current_month = now.strftime("%Y-%m")
        leads_this_month = by_month.get(current_month, 0)
        cost_metrics = {
            "monthly_spend": monthly_spend,
            "cost_per_lead": monthly_spend / leads_this_month if leads_this_month else None,
            "cost_per_appt": monthly_spend / appt_count if appt_count else None,
            "cost_per_closing": monthly_spend / closed_count if closed_count else None,
            "roi_pct": (total_revenue - monthly_spend) / monthly_spend * 100 if monthly_spend else None,
        }

    # ── 10. Speed to lead by day of week ─────────────────────────────────────
    day_response: dict[str, list[float]] = defaultdict(list)
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for e in enriched:
        if e["created"] and e["response_hours"] is not None:
            day = days[e["created"].weekday()]
            day_response[day].append(e["response_hours"])

    speed_by_day = {
        day: round(statistics.median(times), 1) if times else None
        for day, times in day_response.items()
    }

    return {
        "run_date": now.strftime("%Y-%m-%d"),
        "total_leads": total,
        "leads_by_month": leads_by_month,
        "appt_count": appt_count,
        "appt_rate": round(appt_rate, 1),
        "closed_count": closed_count,
        "close_rate": round(close_rate, 1),
        "mean_response_hours": round(mean_response, 1) if mean_response else None,
        "median_response_hours": round(median_response, 1) if median_response else None,
        "never_contacted": never_contacted,
        "slow_response_leads": slow_response,
        "total_revenue": total_revenue,
        "revenue_per_lead": round(revenue_per_lead, 2),
        "quality_dist": quality_dist,
        "avg_quality": round(avg_quality, 1),
        "stale_leads": stale,
        "agent_stats": agent_stats,
        "cost_metrics": cost_metrics,
        "speed_by_day": speed_by_day,
        "enriched_leads": enriched,
    }
