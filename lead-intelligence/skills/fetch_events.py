"""
Pull interaction events for each lead.
Events represent calls, emails, texts, notes — the full contact history.
"""

import sys
from skills.fub_client import get_paginated


# FUB event types that count as outbound agent contact
OUTBOUND_TYPES = {
    "call",
    "email_sent",
    "text_sent",
    "note",          # includes manual notes from agents
    "email",         # some FUB versions use this
    "sms",           # some FUB versions use this
}

INBOUND_TYPES = {
    "email_received",
    "text_received",
    "form_submission",
    "inquiry",
    "inbound_call",
}


def fetch_events_for_lead(person_id: int) -> list[dict]:
    """Fetch all events for a single lead."""
    events = []
    for event in get_paginated("/events", {"personId": person_id}):
        events.append(event)
    return events


def fetch_events_for_leads(leads: list[dict], verbose: bool = True) -> dict[int, list[dict]]:
    """
    Fetch events for all leads. Returns dict of {person_id: [events]}.
    This makes one API call per page per lead — rate limiter handles spacing.
    """
    events_by_lead: dict[int, list[dict]] = {}
    total = len(leads)

    for i, lead in enumerate(leads):
        person_id = lead.get("id")
        if not person_id:
            continue

        if verbose and i % 25 == 0:
            pct = round(i / total * 100)
            print(f"  Fetching events... {i}/{total} ({pct}%)", end="\r", flush=True)

        events_by_lead[person_id] = fetch_events_for_lead(person_id)

    if verbose:
        print(f"  Fetching events... {total}/{total} (100%) — done          ")

    return events_by_lead


def get_first_outbound_event(events: list[dict]) -> dict | None:
    """
    Find the earliest outbound event for a lead.
    Checks `type` field and `direction` field (some FUB setups use direction=outbound).
    """
    outbound = []
    for e in events:
        etype = (e.get("type") or "").lower()
        direction = (e.get("direction") or "").lower()
        is_outbound = etype in OUTBOUND_TYPES or direction == "outbound"
        if is_outbound and e.get("createdTime"):
            outbound.append(e)

    if not outbound:
        return None

    return min(outbound, key=lambda e: e["createdTime"])


def has_inbound_response(events: list[dict]) -> bool:
    """Did the lead ever respond (inbound event exists)?"""
    for e in events:
        etype = (e.get("type") or "").lower()
        direction = (e.get("direction") or "").lower()
        if etype in INBOUND_TYPES or direction == "inbound":
            return True
    return False


def get_last_activity_date(events: list[dict]) -> str | None:
    """Return the most recent event date (any type)."""
    dated = [e for e in events if e.get("createdTime")]
    if not dated:
        return None
    return max(dated, key=lambda e: e["createdTime"])["createdTime"]
