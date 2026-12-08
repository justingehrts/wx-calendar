"""Send this year's and next year's events to Justin's Weather Desk. Used by the "Team calendar sync" GitHub Action.
    TURSO_DATABASE_URL=... TURSO_AUTH_TOKEN=... TEAM_CALENDAR_KEY=... python scripts/push_team_calendar.py

The file is the same as the iCal download on the Calendar tab (repeat rules expanded by calendar_core.ical),
for two years in one file. The Weather Desk replaces its copy of those years with it.
This repo is public, so nothing here prints the file, the key or the database address."""
import datetime as dt, os, sys, tempfile, urllib.error, urllib.request
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from calendar_core import db, ical

DEFAULT_URL = "https://justin-project-manager.fly.dev/desk/api/team-calendar/push"


def build_feed(con, years):
    """One VCALENDAR with the events of every year in `years`."""
    evs, cats = db.events(con), db.categories(con)
    head, body = None, []
    for y in years:
        lines = ical.export_ics(evs, cats, y).rstrip("\r\n").split("\r\n")
        first = lines.index("BEGIN:VEVENT") if "BEGIN:VEVENT" in lines else len(lines) - 1
        head = head or lines[:first]
        body += lines[first:-1]                       # drop END:VCALENDAR
    return "\r\n".join(head + body + ["END:VCALENDAR"]) + "\r\n"


def send(text, years, key, url=DEFAULT_URL, opener=urllib.request.urlopen):
    req = urllib.request.Request(f"{url}?years={','.join(map(str, years))}", data=text.encode("utf-8"), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "text/calendar; charset=utf-8",
                                          "User-Agent": "wx-calendar team sync"})
    with opener(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def fail(msg):
    print(f"::error title=Team calendar sync failed::{msg}")    # shows up as the annotation on the run page
    print(msg, file=sys.stderr); sys.exit(1)


def main():
    if not os.environ.get("TEAM_CALENDAR_KEY"):       # not set up yet: skip quietly rather than fail every 3 hours
        print("::notice title=Team calendar sync is off::Add the TEAM_CALENDAR_KEY repository secret to turn it on.")
        return
    missing = [k for k in ("TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN") if not os.environ.get(k)]
    if missing:
        fail(f"Missing repository secret(s): {', '.join(missing)}. Add them under GitHub > Settings > Secrets and variables > Actions > Repository secrets.")
    this_year = dt.datetime.now(ZoneInfo("America/New_York")).year
    years = [this_year, this_year + 1]
    try:
        with tempfile.TemporaryDirectory() as tmp:
            con = db.connect(os.path.join(tmp, "replica.db"))
            text = build_feed(con, years)
    except Exception as ex:
        fail(f"Could not read the hosted database ({type(ex).__name__}). Check that the URL starts with libsql:// and the token is valid and has not expired.")
    try:
        reply = send(text, years, os.environ["TEAM_CALENDAR_KEY"], os.environ.get("WEATHER_DESK_URL") or DEFAULT_URL)
    except urllib.error.HTTPError as ex:
        hint = {401: "The Weather Desk refused the key: TEAM_CALENDAR_KEY here must match PM_TEAMCAL_TOKEN on Fly.",
                429: "Too many wrong keys recently; the Weather Desk is refusing for 10 minutes.",
                503: "PM_TEAMCAL_TOKEN isn't set on the Fly app yet, or the new version isn't deployed."}.get(ex.code, "")
        fail(f"The Weather Desk answered {ex.code}. {hint}".strip())
    except (urllib.error.URLError, TimeoutError) as ex:
        fail(f"Could not reach the Weather Desk ({type(ex).__name__}). It may be restarting; the next run will try again.")
    msg = f"Sent {text.count('BEGIN:VEVENT')} event(s) for {years[0]}-{years[1]} to the Weather Desk."
    print(f"::notice title=Team calendar synced::{msg}")                 # shown on the run's main page
    print(f"{msg} It replied: {reply[:200]}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write(f"### Team calendar synced\n{msg}\n")


if __name__ == "__main__":
    main()
