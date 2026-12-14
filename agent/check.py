"""Check the snapshot's status and price without asking an LLM.

No network requests in Phase 1; 'eligible' does not mean live-verified.
"""
from agent import config
from agent.listings import filter_listings
from agent.log import log_event
from agent.state import AgentState


def check_node(state: AgentState) -> dict:
    groups = filter_listings(state["opportunities"], max_price=config.MAX_ASKING_PRICE)
    print(f"\nMaximum asking price: ${config.MAX_ASKING_PRICE:,}")

    for category, listings in groups.items():
        print(f"\n===== {category.upper()} ({len(listings)}) =====")

        for listing in listings:
            print(
                f"{listing.get('title')} | "
                f"Price: {listing.get('asking_price')} | "
                f"Status: {listing.get('status')} | "
                f"Reason: {listing.get('why')}"
            )
    log_event(state["run_id"], "check", "classified", **{k: len(v) for k, v in groups.items()})
    return groups
