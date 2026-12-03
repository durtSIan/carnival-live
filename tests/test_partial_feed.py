import requests

from app import create_app
from models import Match
from services import MatchService


GOOD = "11111111-1111-1111-1111-111111111111"
BAD = "22222222-2222-2222-2222-222222222222"


class Source:
    failing = {BAD}
    scorecard_error = False

    def get_matches(self, grade, timezone):
        if grade in self.failing:
            raise requests.Timeout("upstream unavailable")
        return [Match(grade, "", "New South Wales", "Western Australia", "", "Round 6", "Four Day", "LIVE",
                      "2026-12-04", "10:00 AM")]

    def add_scorecard(self, match):
        if self.scorecard_error:
            raise ValueError("malformed scorecard")
        return match


def test_failed_grade_does_not_hide_healthy_feed_and_recovers():
    source = Source()
    service = MatchService(source)
    result = service.matches_for_grades([BAD, GOOD], "2026-12-04", "Australia/Sydney", grade_names={BAD: "Failed Grade"})
    assert len(result) == 1
    assert result[0].home_team == "New South Wales"
    assert result.failed_grades == ["Failed Grade"]
    assert result.successful_grades == 1
    source.failing = set()
    recovered = service.matches_for_grades([BAD, GOOD], "2026-12-04", "Australia/Sydney")
    assert len(recovered) == 2
    assert recovered.failed_grades == []
    # Results are request-local, not mutable shared state between users.
    assert result.failed_grades == ["Failed Grade"]


def test_partial_page_is_refreshable_and_shows_warning():
    client = create_app(MatchService(Source())).test_client()
    page = client.get(f"/?grade_ids={BAD},{GOOD}&grade_labels=Failed%20Grade,Sheffield%20Shield&date=2026-12-04")
    assert page.status_code == 200
    assert "New South Wales" in page.text and "Western Australia" in page.text
    assert "Could not refresh: Failed Grade" in page.text
    assert "data-refresh-failed" not in page.text
    assert "No live matches yet" not in page.text


def test_total_failure_tells_browser_to_keep_previous_scores():
    source = Source()
    source.failing = {BAD, GOOD}
    client = create_app(MatchService(source)).test_client()
    page = client.get(f"/?grade_ids={BAD},{GOOD}&date=2026-12-04")
    assert "data-refresh-failed" in page.text
    assert "No live matches yet" not in page.text


def test_empty_successful_grade_with_failed_grade_is_not_no_matches_claim():
    class EmptySource(Source):
        def get_matches(self, grade, timezone):
            if grade == BAD:
                raise ValueError("bad feed")
            return []
    page = create_app(MatchService(EmptySource())).test_client().get(f"/?grade_ids={BAD},{GOOD}&date=2026-12-04")
    assert "Could not refresh" in page.text
    assert "No live matches yet" not in page.text
    assert "data-refresh-failed" not in page.text


def test_malformed_scorecard_keeps_fixture_and_other_matches():
    source = Source()
    source.failing = set()
    source.scorecard_error = True
    result = MatchService(source).matches_for_grades([GOOD, BAD], "2026-12-04", "Australia/Sydney")
    assert len(result) == 2
