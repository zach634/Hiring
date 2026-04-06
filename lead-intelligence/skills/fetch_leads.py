"""
Pull all leads from FUB filtered by source(s).
Returns a list of lead dicts with full field data.
"""

import os
from dotenv import load_dotenv
from skills.fub_client import get_paginated

load_dotenv()


def fetch_leads(sources: list[str] | None = None) -> list[dict]:
    """
    Fetch all leads for the configured source(s).

    FUB filters by source using the `source` query param.
    Multiple sources require separate calls — results are merged.
    """
    if sources is None:
        raw = os.getenv("FUB_LEAD_SOURCES", "")
        sources = [s.strip() for s in raw.split(",") if s.strip()]

    if not sources:
        raise ValueError("No lead sources configured. Set FUB_LEAD_SOURCES in .env")

    all_leads: list[dict] = []
    seen_ids: set[int] = set()

    for source in sources:
        print(f"  Fetching leads from source: '{source}'...")
        count = 0
        for lead in get_paginated("/people", {"source": source, "fields": "allFields"}):
            lead_id = lead.get("id")
            if lead_id and lead_id not in seen_ids:
                all_leads.append(lead)
                seen_ids.add(lead_id)
                count += 1
        print(f"    → {count} leads found for '{source}'")

    print(f"  Total unique leads: {len(all_leads)}")
    return all_leads


def get_lead_ids(leads: list[dict]) -> list[int]:
    return [lead["id"] for lead in leads if lead.get("id")]
