"""scripts/push_team_calendar.py: the file sent to the Weather Desk, and the request it makes (no network)."""
import importlib.util, os, sys, pytest
from calendar_core import db

_spec = importlib.util.spec_from_file_location("push_team_calendar",
                                               os.path.join(os.path.dirname(__file__), "..", "scripts", "push_team_calendar.py"))
push = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(push)


def test_feed_has_both_years_in_one_calendar(con):
    db.load_federal_holidays(con)
    db.add_event(con, "Pumpkin Show", "2026-10-21", "2026-10-25", notes="Circleville")
    text = push.build_feed(con, [2026, 2027])
    assert text.count("BEGIN:VCALENDAR") == 1 and text.rstrip().endswith("END:VCALENDAR")
    assert "DTSTART;VALUE=DATE:20261126" in text and "DTSTART;VALUE=DATE:20271125" in text    # Thanksgiving, both years
    assert text.count("SUMMARY:Pumpkin Show") == 1                                           # a one-off stays in its year
    assert text.count("BEGIN:VEVENT") == text.count("END:VEVENT")


def test_feed_with_no_events_is_still_a_calendar(con):
    text = push.build_feed(con, [2026, 2027])
    assert text.startswith("BEGIN:VCALENDAR") and "BEGIN:VEVENT" not in text and text.rstrip().endswith("END:VCALENDAR")


def test_send_posts_with_the_key_and_years():
    seen = {}

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"ok": true, "count": 1}'

    def opener(req, timeout):
        seen.update(url=req.full_url, method=req.get_method(), auth=req.get_header("Authorization"), body=req.data)
        return Reply()
    out = push.send("BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n", [2026, 2027], "k3y", "https://desk.example/push", opener)
    assert out == '{"ok": true, "count": 1}'
    assert seen["url"] == "https://desk.example/push?years=2026,2027" and seen["method"] == "POST"
    assert seen["auth"] == "Bearer k3y" and seen["body"].startswith(b"BEGIN:VCALENDAR")


def test_missing_secrets_fail_without_printing_values(monkeypatch, capsys):
    for k in ("TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN", "TEAM_CALENDAR_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("TEAM_CALENDAR_KEY", "should-not-print")
    with pytest.raises(SystemExit):
        push.main()
    out = capsys.readouterr()
    assert "TURSO_DATABASE_URL, TURSO_AUTH_TOKEN" in out.out and "should-not-print" not in out.out + out.err


def test_without_the_key_it_skips_quietly(monkeypatch, capsys):
    monkeypatch.delenv("TEAM_CALENDAR_KEY", raising=False)
    push.main()                                       # no SystemExit: the run passes
    assert "Team calendar sync is off" in capsys.readouterr().out
