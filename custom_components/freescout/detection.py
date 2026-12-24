"""New-conversation detection logic, free of Home Assistant imports.

The detector keeps the set of conversation IDs already seen. The very
first cycle only establishes a baseline (no events for old tickets);
later cycles report IDs that were not seen before, exactly once, even
across restarts when the seen IDs are persisted by the caller.
"""

from __future__ import annotations

from collections.abc import Iterable

from .const import MAX_SEEN_IDS


class NewConversationDetector:
    """Track seen conversation IDs and report genuinely new ones."""

    def __init__(
        self,
        seen_ids: Iterable[int] | None = None,
        *,
        max_seen: int = MAX_SEEN_IDS,
    ) -> None:
        # ``None`` means "no baseline yet"; an empty iterable means the
        # baseline exists and simply contained no conversations.
        self._seen: list[int] | None = (
            None if seen_ids is None else list(dict.fromkeys(seen_ids))
        )
        self._max_seen = max_seen

    @property
    def has_baseline(self) -> bool:
        """Return True once the baseline cycle has run."""
        return self._seen is not None

    @property
    def seen_ids(self) -> list[int]:
        """Return the seen IDs, newest first, for persistence."""
        return list(self._seen or [])

    def process(self, conversation_ids: Iterable[int]) -> list[int]:
        """Feed the latest conversation IDs (newest first).

        Returns the IDs that are new in this cycle, newest first. The
        first call establishes the baseline and always returns [].
        """
        current = list(dict.fromkeys(conversation_ids))
        if self._seen is None:
            self._seen = current[: self._max_seen]
            return []

        seen_set = set(self._seen)
        new_ids = [cid for cid in current if cid not in seen_set]
        # Keep the newest IDs; older ones fall off the end. A ticket
        # that old reappearing in the latest page is not realistic, and
        # the page size bounds what can be reported anyway.
        merged = current + [cid for cid in self._seen if cid not in set(current)]
        self._seen = merged[: self._max_seen]
        return new_ids
