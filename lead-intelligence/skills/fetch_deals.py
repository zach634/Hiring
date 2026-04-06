"""
Pull deal data from FUB for revenue tracking.
"""

from skills.fub_client import get_paginated


def fetch_all_deals() -> list[dict]:
    """Fetch all deals from FUB."""
    deals = []
    print("  Fetching deals...")
    for deal in get_paginated("/deals"):
        deals.append(deal)
    print(f"  → {len(deals)} deals found")
    return deals


def build_deals_by_person(deals: list[dict]) -> dict[int, list[dict]]:
    """Index deals by person ID for fast lookup."""
    index: dict[int, list[dict]] = {}
    for deal in deals:
        # FUB deals may reference person via personId or contact fields
        person_id = deal.get("personId") or deal.get("contactId")
        if person_id:
            index.setdefault(int(person_id), []).append(deal)
    return index


def get_won_deal_value(deals: list[dict]) -> float:
    """
    Sum the value of all won deals.
    A deal is 'won' if stage = 'Won' or if price/closePrice > 0 with a closeDate.
    """
    total = 0.0
    for deal in deals:
        stage = (deal.get("stage") or "").lower()
        price = deal.get("price") or deal.get("closePrice") or 0
        close_date = deal.get("closeDate") or deal.get("closedDate")

        is_won = stage == "won" or (close_date and float(price or 0) > 0)
        if is_won:
            try:
                total += float(price or 0)
            except (TypeError, ValueError):
                pass
    return total


def get_won_deals(deals: list[dict]) -> list[dict]:
    """Return only won deals."""
    result = []
    for deal in deals:
        stage = (deal.get("stage") or "").lower()
        price = deal.get("price") or deal.get("closePrice") or 0
        close_date = deal.get("closeDate") or deal.get("closedDate")
        if stage == "won" or (close_date and float(price or 0) > 0):
            result.append(deal)
    return result
