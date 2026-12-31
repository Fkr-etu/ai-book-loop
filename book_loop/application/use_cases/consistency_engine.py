from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol


def _assertion_pair(issue: object) -> tuple[str, str] | None:
    left = getattr(issue, "left_assertion_id", None)
    right = getattr(issue, "right_assertion_id", None)
    if not isinstance(left, str) or not left or not isinstance(right, str) or not right:
        return None
    left_id, right_id = sorted((left, right))
    return left_id, right_id


class ConsistencyDetector(Protocol):
    """A consistency detector that reuses the existing knowledge layer."""

    def detect(self, *, book_id: str) -> Sequence[object]: ...


class UnifiedConsistencyEngine:
    """Run registered consistency detectors and fuse their issues.

    Detectors own detection rules; the engine owns orchestration and stable deduplication.
    It deliberately knows nothing about assertion, Canon or LLM implementations, preventing
    future detectors from creating parallel consistency pipelines.
    """

    def __init__(self, detectors: Sequence[ConsistencyDetector]) -> None:
        self._detectors = tuple(detectors)

    def detect(self, *, book_id: str) -> list[object]:
        issues: dict[str, object] = {}
        seen_pairs: set[tuple[str, str]] = set()
        for detector in self._detectors:
            for issue in detector.detect(book_id=book_id):
                issue_id = getattr(issue, "id", None)
                if not isinstance(issue_id, str) or not issue_id:
                    raise ValueError("Consistency detector issues must expose a stable id")
                if issue_id in issues:
                    continue
                pair = _assertion_pair(issue)
                if pair is not None:
                    if pair in seen_pairs:
                        continue
                    seen_pairs.add(pair)
                issues[issue_id] = issue
        return list(issues.values())
