"""Calendars: free/busy parsing and common slots, events, calendar comparisons, CLI."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta

import pytest
import responses
from typer.testing import CliRunner

from diamante.cli.main import app
from diamante.core import secrets
from diamante.core.audit import AuditLog
from diamante.core.auth import NS_ADMIN
from diamante.core.profiles import ProfileStore
from diamante.core.soap import SoapClient
from diamante.core.writes import WriteModeDisabled
from diamante.modules.calendar import api
from diamante.modules.calendar.api import Slot
from diamante.modules.calendar.freebusy import Window, cell_kind, common_free, render_text
from diamante.modules.calendar.session import read_freebusy, user_side
from diamante.modules.compare.diff import DIFFERENT, MISSING
from diamante.modules.compare.sources import (
    Options,
    Target,
    events_access_change,
    run_comparison,
)
from diamante.modules.mailbox.api import NS_MAIL
from tests.conftest import HOST, PASSWORD, auth_ok, envelope

ADMIN_URL = f"https://{HOST}:6071/service/admin/soap"
USER_URL = f"https://{HOST}/service/soap"
ALICE = "alice@example.org"
BOB = "bob@example.org"
DAY = date(2026, 12, 7)  # a Monday
runner = CliRunner()


def at(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime.combine(day, time(hour, minute)).astimezone()


def ms(dt: datetime) -> int:
    return api.to_ms(dt)


def fb_reply(**people: list[tuple[str, datetime, datetime]]) -> dict:
    usr = []
    for email, slots in people.items():
        node: dict = {"id": email.replace("_", "@")}
        for tag, s, e in slots:
            node.setdefault(tag, []).append({"s": ms(s), "e": ms(e)})
        usr.append(node)
    return envelope("GetFreeBusyResponse", {"usr": usr}, NS_MAIL)


def factory(profile, pw) -> SoapClient:
    return SoapClient(profile, pw, retry_backoff_s=0)


@pytest.fixture
def mocked(router):
    router.on("AuthRequest", auth_ok())
    router.on(
        "DelegateAuthRequest",
        envelope(
            "DelegateAuthResponse", {"authToken": [{"_content": "0_del"}], "lifetime": 1}, NS_ADMIN
        ),
    )
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        rsps.add_callback(responses.POST, ADMIN_URL, callback=router)
        rsps.add_callback(responses.POST, USER_URL, callback=router)
        yield router


# --------------------------------------------------------------------------- free/busy
def test_window_validation_and_weekends():
    with pytest.raises(ValueError):
        Window(DAY, 0)
    with pytest.raises(ValueError):
        Window(DAY, 1, time(18), time(9))
    with pytest.raises(ValueError):
        Window(DAY, 1, step_minutes=20)
    assert len(Window(DAY, 7).dates()) == 5
    assert len(Window(DAY, 7, skip_weekends=False).dates()) == 7
    assert len(Window(DAY, 1, time(9), time(10), step_minutes=15).cells(DAY)) == 4


def test_cell_kind_priority():
    slots = [Slot(at(9), at(10), "tentative"), Slot(at(9, 30), at(11), "busy")]
    assert cell_kind(slots, at(9), at(9, 30)) == "tentative"
    assert cell_kind(slots, at(9, 15), at(9, 45)) == "busy"
    assert cell_kind(slots, at(12), at(13)) == "free"


def test_common_free_slots():
    window = Window(DAY, 1, time(9), time(13))
    slots = {
        ALICE: [Slot(at(9), at(10), "busy")],
        BOB: [Slot(at(11), at(11, 30), "tentative"), Slot(at(12, 30), at(13), "nodata")],
    }
    assert common_free(slots, window) == [(at(10), at(11)), (at(11, 30), at(12, 30))]
    joined = common_free(slots, window, tentative_is_busy=False)
    assert joined == [(at(10), at(12, 30))]  # no-data time is never free
    assert len(common_free(slots, window, min_minutes=60)) == 2
    assert common_free(slots, window, min_minutes=90) == []


def test_render_text_has_one_row_per_person():
    window = Window(DAY, 1, time(9), time(11))
    lines = render_text({ALICE: [Slot(at(9), at(10), "busy")], BOB: []}, window, {})
    rows = [line for line in lines if ALICE in line or BOB in line]
    assert rows[0].endswith("██··") and rows[1].endswith("····")
    assert "09" in lines[1] and "10" in lines[1]


def test_freebusy_request_and_parsing(admin_profile, mocked):
    mocked.on(
        "GetFreeBusyRequest",
        fb_reply(
            **{
                "Alice_example.org": [("b", at(9), at(10)), ("t", at(14), at(15))],
                "bob_example.org": [("n", at(9), at(18))],
            }
        ),
    )
    window = Window(DAY, 1)
    slots = read_freebusy(
        admin_profile, lambda: PASSWORD, [ALICE, BOB], window, client_factory=factory
    )
    body = mocked.bodies("GetFreeBusyRequest")[0]
    start, end = window.bounds()
    assert body["s"] == ms(start) and body["e"] == ms(end)
    assert body["name"] == f"{ALICE},{BOB}"
    assert [s.kind for s in slots[ALICE]] == ["busy", "tentative"]  # matched case-insensitively
    assert slots[BOB][0].kind == "nodata"
    # an admin profile uses its own account on the user endpoint: account AuthRequest
    auth = mocked.bodies("AuthRequest")[0]
    assert auth["_jsns"] == "urn:zimbraAccount"
    assert "DelegateAuthRequest" not in mocked.names()


def test_user_side_is_a_copy(admin_profile):
    copy = user_side(admin_profile)
    assert not copy.use_admin and admin_profile.use_admin and copy.id == admin_profile.id


def test_read_freebusy_rejects_bad_addresses(admin_profile):
    with pytest.raises(ValueError):
        read_freebusy(admin_profile, lambda: PASSWORD, ["not-an-address"], Window(DAY, 1))


# --------------------------------------------------------------------------- events
def appt(uid, name, start, minutes=60, loc="", insts=None, **extra):
    node = {"uid": uid, "name": name, "dur": minutes * 60000, "loc": loc, **extra}
    node["inst"] = insts if insts is not None else [{"s": ms(start)}]
    return node


def folders_reply():
    return envelope(
        "GetFolderResponse",
        {
            "folder": [
                {
                    "id": "1",
                    "folder": [
                        {"id": "2", "name": "Inbox", "absFolderPath": "/Inbox", "view": "message"},
                        {
                            "id": "10",
                            "name": "Calendar",
                            "absFolderPath": "/Calendar",
                            "view": "appointment",
                        },
                        {
                            "id": "20",
                            "name": "Team",
                            "absFolderPath": "/Team",
                            "view": "appointment",
                        },
                    ],
                }
            ]
        },
        NS_MAIL,
    )


def test_events_query_and_instances(user_profile, mocked):
    mocked.on("GetFolderRequest", folders_reply())
    recurring = appt(
        "u-2",
        "Weekly",
        at(9),
        insts=[
            {"s": ms(at(9)), "ridZ": "20261207T080000Z"},
            {
                "s": ms(at(9, day=DAY + timedelta(days=7))),
                "ridZ": "20261214T080000Z",
                "name": "Weekly (moved)",
            },
        ],
    )
    mocked.on(
        "SearchRequest",
        envelope(
            "SearchResponse",
            {"more": False, "appt": [appt("u-1", "Review", at(11), loc="Room 1"), recurring]},
            NS_MAIL,
        ),
    )
    session = factory(user_profile, lambda: PASSWORD)
    found = api.events(session, at(0), at(0) + timedelta(days=14))
    body = mocked.bodies("SearchRequest")[0]
    assert body["types"] == "appointment"
    assert body["calExpandInstStart"] == ms(at(0))
    assert body["query"]["_content"] == '(in:"Calendar" OR in:"Team")'
    assert [(e.subject, e.rid) for e in found] == [
        ("Weekly", "20261207T080000Z"),
        ("Review", ""),
        ("Weekly (moved)", "20261214T080000Z"),
    ]
    assert found[1].location == "Room 1" and found[1].duration == timedelta(hours=1)
    assert found[0].key == "u-2|20261207T080000Z"


# --------------------------------------------------------------------------- comparisons
def test_calendar_shares_comparison(admin_profile, mocked):
    def shares(owner, *items):
        return envelope(
            "GetShareInfoResponse",
            {
                "share": [
                    {
                        "ownerEmail": owner,
                        "folderPath": path,
                        "view": view,
                        "rights": rights,
                        "granteeType": gt,
                        "granteeName": gn,
                    }
                    for path, view, rights, gt, gn in items
                ]
            },
            NS_ADMIN,
        )

    mocked.on(
        "GetShareInfoRequest",
        shares(
            ALICE,
            ("/Calendar", "appointment", "r", "usr", BOB),
            ("/Inbox", "message", "r", "usr", BOB),
        ),
    )
    mocked.on(
        "GetShareInfoRequest",
        shares(
            BOB,
            ("/Calendar", "appointment", "rwidx", "usr", BOB),
            ("/Calendar", "appointment", "r", "pub", ""),
        ),
    )
    result = run_comparison(
        "calendar",
        [Target(admin_profile, ALICE), Target(admin_profile, BOB)],
        lambda p: PASSWORD,
        client_factory=factory,
    )
    rows = {r.key: r for r in result.sections[0].rows}
    assert set(rows) == {f"/Calendar → {BOB}", "/Calendar → public"}  # mail folders ignored
    assert rows[f"/Calendar → {BOB}"].status == DIFFERENT
    assert rows["/Calendar → public"].status == MISSING


def test_events_comparison_needs_write_mode(admin_profile, mocked):
    with pytest.raises(WriteModeDisabled):
        run_comparison(
            "events",
            [Target(admin_profile, ALICE), Target(admin_profile, BOB)],
            lambda p: PASSWORD,
            client_factory=factory,
        )
    assert "DelegateAuthRequest" not in mocked.names()


@pytest.mark.usefixtures("english")
def test_events_comparison_delegated_and_audited(admin_profile, mocked):
    writable = admin_profile.model_copy(update={"write_mode_enabled": True})
    mocked.on("GetFolderRequest", folders_reply())
    a_events = [appt("u-1", "Review", at(11)), appt("u-3", "Only Alice", at(15))]
    b_events = [appt("u-1", "Review", at(12))]
    mocked.on("SearchRequest", envelope("SearchResponse", {"appt": a_events}, NS_MAIL))
    mocked.on("SearchRequest", envelope("SearchResponse", {"appt": b_events}, NS_MAIL))
    options = Options(start=at(0), end=at(0) + timedelta(days=1))
    targets = [Target(writable, ALICE), Target(writable, BOB)]
    change = events_access_change(targets, options)
    assert len(change.lines) == 2 and ALICE in change.lines[0]
    result = run_comparison("events", targets, lambda p: PASSWORD, options, client_factory=factory)
    rows = {r.key: r for r in result.sections[0].rows}
    review = next(k for k in rows if "Review" in k)
    assert rows[review].status == DIFFERENT  # same meeting, different time
    assert any("Only Alice" in k and r.status == MISSING for k, r in rows.items())
    assert mocked.names().count("DelegateAuthRequest") == 2
    audited = [e for e in AuditLog().entries() if e["action"] == "mailbox.delegate"]
    assert [e["target"] for e in audited] == [ALICE, BOB]


def test_event_range_validation():
    with pytest.raises(ValueError):
        Options(start=at(10), end=at(9)).event_range()
    start, end = Options().event_range()
    assert end - start == timedelta(days=31)


# --------------------------------------------------------------------------- CLI
def _save(profile) -> None:
    ProfileStore().add(profile)
    secrets.set_password(profile.id, PASSWORD)


def test_cli_freebusy_exit_codes(admin_profile, mocked):
    _save(admin_profile)
    mocked.on("GetFreeBusyRequest", fb_reply(**{"alice_example.org": [("b", at(9), at(18))]}))
    args = [
        "calendar",
        "freebusy",
        ALICE,
        "-p",
        admin_profile.name,
        "--from",
        DAY.isoformat(),
        "--days",
        "1",
    ]
    busy = runner.invoke(app, args)
    assert busy.exit_code == 1, busy.output
    assert "█" in busy.output
    mocked.script["GetFreeBusyRequest"] = []
    mocked.on("GetFreeBusyRequest", fb_reply(**{"alice_example.org": [("b", at(9), at(10))]}))
    free = runner.invoke(app, [*args, "--json"])
    assert free.exit_code == 0, free.output
    data = json.loads(free.output)
    assert data["common_free"][0]["start"].startswith(f"{DAY.isoformat()}T10:00")


def test_cli_freebusy_bad_input(admin_profile):
    _save(admin_profile)
    bad = runner.invoke(
        app, ["calendar", "freebusy", ALICE, "-p", admin_profile.name, "--start", "9am"]
    )
    assert bad.exit_code == 2


def test_cli_compare_events_refused_without_write_mode(admin_profile, mocked):
    _save(admin_profile)
    result = runner.invoke(
        app, ["compare", "events", ALICE, BOB, "-p", admin_profile.name, "--yes"]
    )
    assert result.exit_code != 0
    assert "DelegateAuthRequest" not in mocked.names()


def test_cli_compare_events_confirmation_declined(admin_profile, mocked):
    _save(admin_profile.model_copy(update={"write_mode_enabled": True}))
    result = runner.invoke(
        app, ["compare", "events", ALICE, BOB, "-p", admin_profile.name], input="n\n"
    )
    assert result.exit_code != 0
    assert "DelegateAuthRequest" not in mocked.names()
