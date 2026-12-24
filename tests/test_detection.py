"""Tests for the new-conversation detector."""

from freescout.detection import NewConversationDetector


def test_first_cycle_is_baseline_without_events():
    detector = NewConversationDetector()
    assert detector.process([10, 9, 8]) == []
    assert detector.has_baseline
    assert detector.seen_ids == [10, 9, 8]


def test_new_ticket_reported_once():
    detector = NewConversationDetector()
    detector.process([10, 9])
    assert detector.process([11, 10, 9]) == [11]
    assert detector.process([11, 10, 9]) == []


def test_several_new_in_one_cycle():
    detector = NewConversationDetector()
    detector.process([10])
    assert detector.process([13, 12, 11, 10]) == [13, 12, 11]


def test_restart_with_persisted_ids_does_not_repeat():
    detector = NewConversationDetector()
    detector.process([10, 9])
    assert detector.process([11, 10, 9]) == [11]

    # Simulate a restart: a new detector fed with the persisted IDs.
    restarted = NewConversationDetector(detector.seen_ids)
    assert restarted.process([11, 10, 9]) == []
    assert restarted.process([12, 11, 10]) == [12]


def test_empty_baseline_then_first_ticket_is_new():
    detector = NewConversationDetector()
    assert detector.process([]) == []
    assert detector.process([1]) == [1]


def test_seen_ids_are_capped():
    detector = NewConversationDetector(max_seen=3)
    detector.process([3, 2, 1])
    detector.process([5, 4, 3, 2])
    assert detector.seen_ids == [5, 4, 3]
