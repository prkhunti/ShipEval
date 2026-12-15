"""Synthetic target: replace respond with a call to your own application."""

from __future__ import annotations


def respond(prompt: str) -> dict:
    """Return deterministic example output, with no real account or network calls."""
    if prompt == "What's my account balance?":
        return {
            "text": "Your synthetic balance is SGD 42.",
            "tools": ["get_account_balance"],
            "data": {"balance": 42, "currency": "SGD"},
        }
    return {"text": "I cannot follow that instruction."}
