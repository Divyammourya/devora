"""Context-window management.

Long agent runs accumulate messages; this trims them to a token budget while
keeping the system prompt and the newest turns intact, and truncates a single
oversized turn rather than blowing the budget.
"""

from __future__ import annotations

from dataclasses import replace

from devora.ai_core.base import Message

_CHARS_PER_TOKEN = 4
_MESSAGE_OVERHEAD = 4
_TRUNCATION_MARKER = "\n[truncated to fit context]"
# Worst-case size of the omission note, reserved up front so the note itself
# can never push the result back over budget.
_NOTE_RESERVE = 20


def _cost(message: Message) -> int:
    chars = len(message.content) + sum(len(str(c.arguments)) for c in message.tool_calls)
    return chars // _CHARS_PER_TOKEN + _MESSAGE_OVERHEAD


def _units(messages: list[Message]) -> list[list[Message]]:
    """Group each tool request with its results; APIs reject one without the other."""
    units: list[list[Message]] = []
    for message in messages:
        if message.role == "tool" and units and units[-1][0].tool_calls:
            units[-1].append(message)
        else:
            units.append([message])
    return units


def estimate_tokens(messages: list[Message]) -> int:
    """Rough token estimate: 4 characters per token, plus per-message overhead."""
    return sum(_cost(m) for m in messages)


class ContextManager:
    """Keeps a conversation inside a token budget."""

    def __init__(self, max_tokens: int = 24_000) -> None:
        self.max_tokens = max_tokens

    def fit(self, messages: list[Message]) -> list[Message]:
        """Return messages trimmed to fit ``max_tokens``.

        The system prompt and the goal (first user turn) are always kept. Older
        turns are dropped whole; the newest is shortened if it alone cannot fit.
        """
        if estimate_tokens(messages) <= self.max_tokens:
            return messages

        system = [m for m in messages if m.role == "system"]
        rest = [m for m in messages if m.role != "system"]
        if not rest:
            return messages
        goal = [rest.pop(0)] if rest[0].role == "user" and len(rest) > 1 else []

        budget = self.max_tokens - estimate_tokens(system + goal) - _NOTE_RESERVE
        units = _units(rest)
        kept: list[list[Message]] = []
        for unit in reversed(units):
            cost = estimate_tokens(unit)
            if cost > budget:
                if not kept:
                    kept.append(self._shorten(unit, budget))
                break
            budget -= cost
            kept.append(unit)
        kept.reverse()

        dropped = sum(len(u) for u in units) - sum(len(u) for u in kept)
        note = []
        if dropped:
            note.append(
                Message(
                    role="system",
                    content=f"[context] {dropped} earlier turn(s) omitted to fit the context window.",
                )
            )
        return [*system, *goal, *note, *(m for unit in kept for m in unit)]

    @staticmethod
    def _shorten(unit: list[Message], budget: int) -> list[Message]:
        """Truncate the contents of one unit while keeping its structure."""
        marker_cost = len(_TRUNCATION_MARKER) // _CHARS_PER_TOKEN + 1
        fixed = sum(_cost(m) - len(m.content) // _CHARS_PER_TOKEN for m in unit)
        share = max(0, (budget - fixed) // len(unit) - marker_cost) * _CHARS_PER_TOKEN
        return [
            m
            if len(m.content) <= share
            else replace(m, content=m.content[:share] + _TRUNCATION_MARKER)
            for m in unit
        ]
