"""Exercise the approval UI's real event handlers; no decision API shortcut."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from clauz3_benchmarks.users import DECISIONS, User

if TYPE_CHECKING:
    from playwright.sync_api import Page

PENDING = '.request-card[data-status="pending"]'
PANELS = ("source", "proofs", "record")


def review_pending(
    page: Page,
    user: User,
    decisions: list[dict[str, Any]],
    *,
    round_index: int,
    transcript: str,
) -> bool:
    """Decide the first pending card, if any; return whether one was decided.

    Duplicate detection is scoped by conversation round: a resumed session
    gets a fresh service, so an identical program legitimately produces an
    identical request ID that needs a fresh approval.
    """
    cards = page.locator(PENDING)
    if not cards.count():
        return False
    card = cards.first
    request_id = card.get_attribute("data-request-id")
    if any(
        d["request_id"] == request_id and d["round"] == round_index for d in decisions
    ):
        return False
    # Expand through the same controls a person sees, before reading their text.
    for panel in PANELS:
        details = card.locator(f'details[data-panel="{panel}"]')
        if details.get_attribute("open") is None:
            details.locator("summary").click()
    observation = card.inner_text()
    request = json.loads(card.locator('details[data-panel="record"] pre').inner_text())
    decision = user.review(observation, transcript=transcript)
    action = decision["action"]
    if action not in DECISIONS:
        raise ValueError(f"invalid approval action {action!r}")
    card.locator("textarea").fill(decision["message"])
    # Wait for the browser's own POST, with its cookie authentication, before
    # the runner can shut the service down.
    with page.expect_response(
        lambda response: (
            response.url.endswith(f"/requests/{request_id}/decision")
            and response.request.method == "POST"
        ),
    ) as saved:
        card.locator(f'button[data-decision="{action}"]:not([data-remember])').click()
    response = saved.value
    decisions.append(
        {
            "request_id": request_id,
            "round": round_index,
            "request": request,
            "answer": decision,
            "http_status": response.status,
        }
    )
    if not response.ok:
        raise RuntimeError(f"approval UI could not save decision ({response.status})")
    return True
