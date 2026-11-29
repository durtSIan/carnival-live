from app import create_app, favourite_grade_scopes


class ClubSource:
    fail = False

    def get_organisation_seasons(self, organisation):
        return [{"id": "current", "isCurrentSeason": True}, {"id": "old"}]

    def get_organisation_grades(self, *args):
        return []

    def get_organisation_teams(self, organisation, season):
        if self.fail:
            raise RuntimeError("upstream unavailable")
        return [
            {"name": "Club Firsts", "grade": {"id": "11111111-1111-1111-1111-111111111111", "name": "A Grade", "owningOrganisation": {"name": "Association"}}},
            {"name": "Club Seconds", "grade": {"id": "22222222-2222-2222-2222-222222222222", "name": "B Grade", "owningOrganisation": {"name": "Association"}}},
            {"name": "Club Seconds Red", "grade": {"id": "22222222-2222-2222-2222-222222222222", "name": "B Grade"}},
            {"name": "Invalid", "grade": {"id": "invalid"}},
        ]


def test_follow_all_is_additive_club_scoped_and_idempotent():
    source = ClubSource()
    app = create_app(setup_source=source)
    client = app.test_client()
    a, b = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
    other = "33333333-3333-3333-3333-333333333333"
    client.post("/setup/favourite", data={"grade_id": a, "grade_name": "A Grade"})
    client.post("/setup/favourite", data={"grade_id": other, "grade_name": "Other Carnival"})
    page = client.get("/setup/organisation/club?name=My+Club")
    assert "Follow all teams" in page.text
    data = {"name": "My Club", "season": "current"}
    for _ in range(2):
        result = client.post("/setup/organisation/club/follow-all", data=data, follow_redirects=True)
        assert result.status_code == 200
        assert "All teams followed" in result.text
    with client.session_transaction() as session:
        saved = session["carnival_live_feed"]
    assert len(saved["grades"]) == 3
    assert saved["club_filters"] == ["My Club"]
    scopes = favourite_grade_scopes(saved["grades"])
    assert scopes[a] is None  # Grade-wide follow must not narrow to this club.
    assert scopes[b] == ["My Club"]
    assert scopes[other] is None
    # Ordinary per-grade removal and re-follow work on the bulk-added selections.
    client.post("/setup/favourite/remove", data={"grade_id": b, "club_name": "My Club"})
    assert "Follow all teams" in client.get("/setup/organisation/club?name=My+Club").text


def test_follow_all_leaves_separate_browsers_unchanged():
    app = create_app(setup_source=ClubSource())
    first, second = app.test_client(), app.test_client()
    first.post("/setup/organisation/club/follow-all", data={"name": "My Club", "season": "current"})
    with first.session_transaction() as session:
        assert len(session["carnival_live_feed"]["grades"]) == 2
    with second.session_transaction() as session:
        assert "carnival_live_feed" not in session


def test_follow_all_failure_and_bad_season_do_not_save():
    source = ClubSource()
    client = create_app(setup_source=source).test_client()
    assert client.post("/setup/organisation/club/follow-all", data={"name": "My Club", "season": "old"}).status_code == 400
    source.fail = True
    result = client.post("/setup/organisation/club/follow-all", data={"name": "My Club", "season": "current"})
    assert result.status_code == 302
    assert "follow_error=" in result.location
    with client.session_transaction() as session:
        assert "carnival_live_feed" not in session
