"""Qt pages of the modules ported in M16 step 16b (headless, Qt "offscreen" platform).

Server calls are never made: results are fed to the pages' callbacks directly, and the
confirmation dialog is replaced by a stub that records what it was shown.
"""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6.QtWidgets")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from diamante.core.i18n import t
from diamante.core.profiles import ProfileStore
from diamante.core.writes import PlannedChange


@pytest.fixture(scope="module")
def qapp():
    from diamante.qt.app import create_app

    return create_app([])


@pytest.fixture
def window_for(qapp, config_dir):
    from diamante.qt.app import MainWindow

    windows = []

    def make(profile):
        ProfileStore().add(profile)
        window = MainWindow(open_wizard=False)
        windows.append(window)
        return window

    yield make
    for window in windows:
        window.close()
        window.deleteLater()
    QApplication.processEvents()


@pytest.fixture
def confirmations(monkeypatch):
    """Answer every confirmation dialog with yes, recording the change and dry-run flag."""
    from diamante.qt import confirm

    seen: list[tuple[PlannedChange, bool]] = []

    def fake(_parent, change, *, dry_run):
        seen.append((change, dry_run))
        return True

    monkeypatch.setattr(confirm, "ask_confirmation", fake)
    return seen


def wait_idle(page, timeout=5.0):
    deadline = time.monotonic() + timeout
    while page.busy:
        if time.monotonic() > deadline:
            raise AssertionError("page still busy")
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()


def page_of(window, module_id):
    window.show_page(module_id)
    return window.pages[module_id]


# --------------------------------------------------------------------------- health
def test_health_page(window_for, admin_profile):
    from diamante.modules.health.checks import CheckResult, Status
    from diamante.modules.health.qt import HealthPage

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["health"]}))
    page = page_of(window, "health")
    assert isinstance(page, HealthPage)
    section = page.sections["health"]
    assert section.hint.isVisibleTo(page) and not section.is_shown()
    assert page.status.kind == "info"  # "press Refresh" until the first read
    results = {
        "health": CheckResult("health", Status.OK, "ok", details={"healthy": True}),
        "services": CheckResult(
            "services",
            Status.CRITICAL,
            "1 down",
            details={
                "total": 2,
                "services": [
                    {"server": "mta1.example.org", "service": "mta", "running": False, "t": 0},
                    {"server": "mta1.example.org", "service": "proxy", "running": True, "t": 0},
                ],
            },
        ),
        "queue": CheckResult(
            "queue",
            Status.WARNING,
            "q",
            details={
                "servers": [
                    {
                        "server": "mta1.example.org",
                        "queues": {"deferred": 150},
                        "error": None,
                        "total": 150,
                    }
                ]
            },
        ),
        "quota": CheckResult("quota", Status.UNKNOWN, "login failed"),
    }
    page.show_results(results)
    assert section.is_shown() and section.headline.isVisibleTo(page)
    assert not page.status.text()  # the hint goes once the server was read
    services = page.sections["services"].table
    assert services.rows_text()[0] == ["mta", "mta1.example.org", "✖ " + t("health.svc.down")]
    assert services.topLevelItem(0).foreground(0) != services.topLevelItem(1).foreground(0)
    assert "login failed" in page.sections["quota"].toPlainText()
    queue = page.sections["queue"].table
    assert queue.rows_text() == [["mta1.example.org", "150", "150"]]
    assert t("queue.kind.deferred") in queue.toPlainText()
    largest = [{"name": "big@example.org", "used": 12 * 1024**3}]
    unlimited = CheckResult(
        "quota",
        Status.OK,
        "u",
        details={"accounts": [], "errors": [], "unlimited": True, "largest": largest},
    )
    page.show_results({**results, "quota": unlimited})
    shown = page.sections["quota"].toPlainText()
    assert t("health.quota_unlimited") in shown and t("health.quota_largest") in shown
    assert page.sections["quota"].table.rows_text() == [["big@example.org", "12.0 GB"]]
    page.show_results(results)
    badge = page.sections["services"].badge
    assert badge is not None and badge.text().startswith("✖")  # icon + words


def test_page_errors_are_redacted(window_for, admin_profile):
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["health"]}))
    page = page_of(window, "health")

    def boom():
        raise RuntimeError("authToken=abc123 down")

    page.start(boom, lambda _r: None)
    wait_idle(page)
    assert page.status.kind == "danger" and "abc123" not in page.status.text()


# --------------------------------------------------------------------------- queue
def test_queue_page_and_actions(window_for, admin_profile, confirmations, monkeypatch):
    from diamante.modules.queue import actions
    from diamante.modules.queue.api import QueueItem, QueuePage, SummaryItem

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["queue"]}))
    page = page_of(window, "queue")
    assert page.dry_run.isChecked() and not page.dry_run.isEnabled()  # read-only profile
    assert page.action_btns["delete"].property("role") == "danger"
    item = QueueItem(
        "4F2A1B3C9D",
        None,
        "a@example.org",
        "b@example.net",
        "example.org",
        "example.net",
        10,
        "h",
        "192.0.2.1",
        "timeout",
        "",
        "",
    )
    data = QueuePage(
        "mta1.example.org",
        "deferred",
        None,
        False,
        120,
        True,
        0,
        {"reason": [SummaryItem("timeout", 1)]},
        [item],
    )
    page.loaded((["mta1.example.org"], data))
    assert page.tree.topLevelItemCount() == 1
    assert page.next_btn.isEnabled() and not page.prev_btn.isEnabled()
    group = page.summary.topLevelItem(0)
    assert group.text(0).startswith(t("queue.summary.reason"))
    assert [group.child(0).text(0), group.child(0).text(1)] == ["timeout", "1"]
    page.action("hold")  # nothing selected
    assert page.status.kind == "warning" and not confirmations

    ran = []
    monkeypatch.setattr(
        actions,
        "run_action",
        lambda client, profile, change, *, dry_run: ran.append((client, dry_run)) or "dry-run",
    )
    page.tree.topLevelItem(0).setSelected(True)
    page.action("hold")
    wait_idle(page)
    change, dry_run = confirmations[0]
    assert dry_run and "4F2A1B3C9D" in "\n".join(change.lines)
    assert ran == [(None, True)]  # dry run: no server session
    assert page.status.kind == "ok"


# --------------------------------------------------------------------------- accounts
def test_accounts_page_and_dialogs(window_for, admin_profile, confirmations, monkeypatch):
    from diamante.modules.accounts import api, plans
    from diamante.modules.accounts.qt import NewAccountDialog, OffboardingDialog, PasswordDialog

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    assert page.dry_run.isChecked()
    # empty card: the start panel, no actions, no empty results box
    assert page.card.start is page.start_panel and not page.results_group.isVisibleTo(page)
    assert not any(w.isVisibleTo(page) for w in page.card.action_widgets)
    window.remember("account", "old@example.org")
    window.toggle_favourite("account", "fav@example.org")
    page.start_panel.refresh()
    assert page.start_panel.names() == ["fav@example.org", "old@example.org"]
    opened = []
    page.start_panel.on_open = opened.append
    page.start_panel.list.itemActivated.emit(page.start_panel.list.item(1))
    assert opened == ["old@example.org"]
    assert page.write_hint is None or page.write_hint.toolTip()
    page.lock()  # nothing loaded
    assert page.status.kind == "warning"

    account = api.Account("u@example.org", "id1", {"zimbraAccountStatus": ["active"]})
    page.loaded((account, [api.Membership("l@example.org", "d1", "", False)], []))
    assert page.list_tree.topLevelItem(0).text(0) == "l@example.org"
    assert any("Attivo" in b or "Active" in b for b in page.card.badge_texts())
    assert not page.card.empty.isVisible() or not page.isVisible()
    assert window.recent_list.item(0).text().endswith("u@example.org")  # remembered
    # values in words on General and Status; the raw attribute only under All attributes
    general = [
        page.general.tree.topLevelItem(i).text(0)
        for i in range(page.general.tree.topLevelItemCount())
    ]
    raw = [
        page.all_attrs.tree.topLevelItem(i).text(0)
        for i in range(page.all_attrs.tree.topLevelItemCount())
    ]
    assert not any(n.startswith("zimbra") for n in general) and "zimbraAccountStatus" in raw
    assert not any(n.startswith("zimbra") for n, _v in page.state_rows)

    assert any(w.isVisibleTo(page) for w in page.card.action_widgets)
    page.runner.confirm_and_run(plans.Plan("nothing", "u@example.org", notes=["n"]))
    assert "nothing" in page.results.toPlainText() and not confirmations
    assert page.results_group.isVisibleTo(page)

    plan = plans.plan_status(account, "locked")
    monkeypatch.setattr(page, "client", lambda: pytest.fail("no session in a dry run"))
    page.runner.confirm_and_run(plan)
    wait_idle(page)
    assert confirmations and confirmations[0][1] is True
    assert f" - {t('plan.result.dry-run')}" in page.results.toPlainText()
    assert page.status.kind == "ok"

    off = OffboardingDialog(page, "u@example.org")
    off.forward.setText("boss@example.org")
    off.collect()
    assert off.options.forward_to == "boss@example.org" and off.options.status == "locked"
    new = NewAccountDialog(page)
    new.entries["name"].setText("not-an-address")
    new.collect()
    assert new.values is None and new.error.kind == "danger"
    new.entries["name"].setText("new@example.org")
    new.collect()
    assert new.values == ("new@example.org", {}, None)
    dialog = PasswordDialog(page, "Secret-1")
    assert dialog.field.isReadOnly() and dialog.field.text() == "Secret-1"
    for d in (off, new, dialog):
        d.deleteLater()


@pytest.mark.parametrize(
    ("module_id", "kind"), [("accounts", "account"), ("lists", "dl"), ("resources", "resource")]
)
def test_card_pages_start_panel(window_for, admin_profile, module_id, kind):
    window = window_for(admin_profile.model_copy(update={"enabled_modules": [module_id]}))
    page = page_of(window, module_id)
    window.remember(kind, "one@example.org")
    page.start_panel.refresh()
    assert page.start_panel.names() == ["one@example.org"]
    assert page.card.start is page.start_panel and not page.results_group.isVisibleTo(page)
    assert not any(w.isVisibleTo(page) for w in page.card.action_widgets)
    page.results.set_lines(["done"])
    assert page.results_group.isVisibleTo(page)
    page.results.clear()
    assert not page.results_group.isVisibleTo(page)


def test_accounts_page_mail_tabs(window_for, admin_profile, confirmations, monkeypatch):
    from diamante.modules.accounts import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    account = api.Account(
        "u@example.org",
        "id1",
        {
            "zimbraPrefOutOfOfficeReplyEnabled": ["TRUE"],
            "zimbraPrefOutOfOfficeReply": ["Away"],
            "zimbraPrefOutOfOfficeUntilDate": ["20261231230000Z"],
            "zimbraPrefMailForwardingAddress": ["a@example.org"],
            "zimbraPrefMailLocalDeliveryDisabled": ["TRUE"],
        },
    )
    held = api.SendGrant("boss@example.org", "usr", "sendAs")
    page.loaded((account, [], [], [held], ""))
    assert page.ooo.enabled.isChecked() and page.ooo.reply.toPlainText() == "Away"
    assert page.ooo.end.use.isChecked() and not page.ooo.start.use.isChecked()
    assert page.forwarding.forward.text() == "a@example.org"
    assert not page.forwarding.keep.isChecked()
    assert page.rights.tree.topLevelItem(0).text(0) == "boss@example.org"
    assert page.card.tabs.tabText(page.rights_index).endswith("(1)")

    monkeypatch.setattr(page, "client", lambda: None)
    monkeypatch.setattr(api, "send_grants", lambda _c, _name: [held])
    page.ooo.enabled.setChecked(False)
    page.save_out_of_office()
    wait_idle(page)
    change, dry_run = confirmations[-1]
    ooo = t("account.attr.zimbraPrefOutOfOfficeReplyEnabled")
    assert dry_run and f"{ooo}: {t('report.yes')} → {t('report.no')}" in "\n".join(change.lines)

    page.forwarding.keep.setChecked(True)
    page.save_forwarding()
    wait_idle(page)
    copy = t("account.attr.zimbraPrefMailLocalDeliveryDisabled")
    assert copy in "\n".join(confirmations[-1][0].lines)

    page.grant_rights()  # no delegate written
    assert page.status.kind == "warning"
    page.rights.grantee.setText("helper@example.org")
    page.grant_rights()
    wait_idle(page)
    right = t("account.rights.sendOnBehalfOf")
    given = t("plan.right.grant", grantee="helper@example.org", right=right)
    assert given in "\n".join(confirmations[-1][0].lines)

    page.rights.tree.topLevelItem(0).setSelected(True)
    assert page.rights._menu()[0][2] is True  # removing changes Carbonio
    page.revoke_selected()
    wait_idle(page)
    taken = t("plan.right.revoke", grantee="boss@example.org", right=t("account.rights.sendAs"))
    assert taken in "\n".join(confirmations[-1][0].lines)

    page.loaded((account, [], [], None, "permission denied"))
    assert page.rights.error.isVisibleTo(page.rights)
    assert "(" not in page.card.tabs.tabText(page.rights_index)  # count unknown


# --------------------------------------------------------------------------- bulk
def test_profile_choosers_only_with_more_than_one_profile(window_for, admin_profile):
    one = admin_profile.model_copy(update={"enabled_modules": ["bulk", "compare"]})
    window = window_for(one)
    bulk, cmp = page_of(window, "bulk"), page_of(window, "compare")
    assert bulk.src_profile.isHidden() and bulk.csv_profile.isHidden()
    assert all(c.isHidden() for c in cmp.slot_profiles)
    cmp.slot_names[0].setText("a@example.org")
    assert [x.profile.id for x in cmp.targets()] == [one.id]  # the hidden choice still counts
    other = one.model_copy(update={"id": "00000000-0000-0000-0000-0000000000bb", "name": "lab-2"})
    window = window_for(other)
    bulk, cmp = page_of(window, "bulk"), page_of(window, "compare")
    assert not bulk.src_profile.isHidden() and not bulk.csv_profile.isHidden()
    assert not any(c.isHidden() for c in cmp.slot_profiles)


def test_page_review_first_block_layout(window_for, admin_profile):
    """M19 page review: hints are placeholders, no cut date or column, card hint at top."""
    profile = admin_profile.model_copy(
        update={"enabled_modules": ["watcher", "calendar", "compare", "domains"]}
    )
    window = window_for(profile)
    watcher = page_of(window, "watcher")
    assert watcher.log_view.toPlainText() == ""  # the hint is no fake event
    assert watcher.log_view.placeholderText() == t("watch.hint")
    calendar = page_of(window, "calendar")
    assert t("cal.hint") in calendar.people.placeholderText()
    header = calendar.free.header()
    assert all(calendar.free.columnWidth(c) >= header.sectionSizeHint(c) for c in range(3))
    cmp = page_of(window, "compare")
    assert cmp.range_row.isHidden()  # the period only for the events
    cmp.kind.setCurrentIndex(cmp.kind.findData("events"))
    assert not cmp.range_row.isHidden()
    edit = cmp.range_from
    assert edit.minimumWidth() > edit.fontMetrics().horizontalAdvance("0000-00-00")
    domains = page_of(window, "domains")
    header = domains.domain_tree.header()
    assert all(domains.domain_tree.columnWidth(c) >= header.sectionSizeHint(c) for c in range(4))
    assert domains.domain_card.start is domains.domain_start
    assert domains.cos_card.start is domains.cos_start


def test_page_review_second_block_layout(window_for, admin_profile):
    """M19 page review: the filter shares a line with the search or its options."""
    profile = admin_profile.model_copy(update={"enabled_modules": ["whohas", "reverse", "finder"]})
    window = window_for(profile)
    who, rev, find = (page_of(window, m) for m in ("whohas", "reverse", "finder"))
    for page_filter, neighbour in (
        (who.filter, who.expand),
        (rev.view.filter, rev.shares),
        (find.filter, find.run_btn),
    ):
        here = page_filter.mapTo(window, page_filter.rect().center()).y()
        there = neighbour.mapTo(window, neighbour.rect().center()).y()
        assert here > 0 and abs(here - there) < 8  # same line, laid out
    who.target.setCurrentIndex(who.target.findData("folder"))
    assert not who.folder.isHidden() and who.members.isHidden()


def test_pages_with_domains_say_a_delegated_admin_sees_its_own(window_for, admin_profile):
    modules = ["domains", "doctor", "audit_reports"]  # Health, History: global only
    delegated = admin_profile.model_copy(update={"enabled_modules": modules}).with_role(
        "delegated", ["example.org"]
    )
    window = window_for(delegated)
    for module in modules:
        note = page_of(window, module).scope_note
        assert note is not None and note.kind == "info" and "example.org" in note.text()


def test_pages_with_domains_no_scope_line_for_a_global_admin(window_for, admin_profile):
    modules = ["domains", "doctor", "audit_reports"]
    plain = admin_profile.model_copy(update={"enabled_modules": modules}).with_role("global")
    window = window_for(plain)
    assert all(page_of(window, m).scope_note is None for m in modules)


def test_bulk_page_picks_and_plans(window_for, admin_profile):
    from diamante.modules.accounts.plans import Plan, Step
    from diamante.modules.bulk.align import ALL, Pick, Snapshot
    from diamante.modules.bulk.qt import combined_change

    profile = admin_profile.model_copy(update={"enabled_modules": ["bulk"]})
    window = window_for(profile)
    page = page_of(window, "bulk")
    page.read_align()  # nothing entered
    assert page.align_status.kind == "warning" and not page.busy
    page.plan_align()
    assert page.align_status.kind == "warning"

    def snap(name, attrs, aliases):
        return Snapshot(
            "account",
            name,
            profile,
            "id-" + name,
            {"attrs": attrs, "aliases": {a: [] for a in aliases}, "memberships": {}},
        )

    page.source = snap(
        "a@example.org", {"zimbraZimletAvailableZimlets": ["z1", "z2"]}, ["x@example.org"]
    )
    page.receivers = [snap("b@example.org", {"zimbraZimletAvailableZimlets": ["z1"]}, [])]
    page.render_align()
    assert page.tree.topLevelItemCount() == 2
    attrs, aliases = page.tree.topLevelItem(0), page.tree.topLevelItem(1)
    attr_row = attrs.child(0)
    assert attr_row.childCount() == 2  # one child per value: granular choice
    assert "≠" in attr_row.text(attr_row.columnCount() - 1)  # status in words + symbol
    attr_row.child(1).setSelected(True)
    aliases.setSelected(True)
    assert set(page.selected_picks()) == {
        Pick("attrs", "zimbraZimletAvailableZimlets", "z2"),
        Pick("aliases", ALL),
    }
    plan = Plan("Align b", "b@example.org")
    plan.steps.append(
        Step(PlannedChange("x", "b@example.org", "set 1 attribute(s)", ("a: 1 -> 2",)), run=print)
    )
    empty = Plan("Align c", "c@example.org")
    assert page.align_panel.box.placeholderText()  # says what will appear there
    page.align_panel.show_plans([(profile, plan), (profile, empty)], ["d@example.org: not found"])
    assert page.align_panel.apply_btn.isEnabled()
    text = page.align_panel.box.toPlainText()
    assert "a: 1 -> 2" in text and "not found" in text
    change = combined_change(page.align_panel.pending)
    assert change.target == "b@example.org" and "a: 1 -> 2" in "\n".join(change.lines)
    page.align_panel.dry_run.setChecked(False)
    page.align_panel.apply()  # read-only profile: refused before any dialog
    assert page.align_panel.status.kind == "warning"


# --------------------------------------------------------------------------- compare
def test_compare_page_renders_filters_and_saves(window_for, admin_profile):
    from diamante.modules.compare import snapshots
    from diamante.modules.compare.diff import Entity, compare

    profile = admin_profile.model_copy(update={"enabled_modules": ["compare"]})
    window = window_for(profile)
    page = page_of(window, "compare")
    page.run()  # no objects yet
    assert page.status.kind == "warning" and not page.busy
    page.slot_names[0].setText("a@example.org")
    page.slot_names[1].setText("b@example.org")
    assert [x.name for x in page.targets()] == ["a@example.org", "b@example.org"]
    a = Entity("account", "a@example.org", "p", {"attrs": {"q": ["1"], "z": ["x"]}})
    b = Entity("account", "b@example.org", "p", {"attrs": {"q": ["2"], "z": ["x"]}})
    page.done(compare([a, b]))
    section = page.tree.topLevelItem(0)
    assert [section.child(i).text(0) for i in range(section.childCount())] == ["q"]
    assert "≠" in section.child(0).text(3)
    page.only_diff.setChecked(False)
    page.filter.setText("z")
    section = page.tree.topLevelItem(0)
    assert [section.child(i).text(0) for i in range(section.childCount())] == ["z"]
    assert page.export_btn.isEnabled()

    # words instead of attribute names and codes; the technical name stays reachable
    page.filter.setText("")
    a = Entity("account", "a@example.org", "p", {"attrs": {"zimbraHideInGal": ["TRUE"]}})
    b = Entity("account", "b@example.org", "p", {"attrs": {"zimbraHideInGal": ["FALSE"]}})
    page.done(compare([a, b]))
    row = page.tree.topLevelItem(0).child(0)
    assert row.text(0) == t("account.attr.zimbraHideInGal")
    assert (row.text(1), row.text(2)) == (t("report.yes"), t("report.no"))
    assert "zimbraHideInGal" in row.toolTip(0)
    page.filter.setText("zimbrahide")  # the filter finds the technical name too
    assert page.tree.topLevelItem(0).childCount() == 1
    page.technical.setChecked(True)
    row = page.tree.topLevelItem(0).child(0)
    assert (row.text(0), row.text(1)) == ("zimbraHideInGal", "TRUE")
    page.technical.setChecked(False)
    page.filter.setText("")

    c1 = Entity("cos", "a", profile.name, {"attrs": {"q": ["1"]}})
    c2 = Entity("cos", "b", profile.name, {"attrs": {"q": ["2"]}})
    page.done(compare([c1, c2]))
    assert page.save_btn.isEnabled()
    page.save_snapshots()
    assert len(snapshots.list_snapshots(profile, "cos")) == 2


# --------------------------------------------------------------------------- history
def test_history_page_views_and_chart(window_for, admin_profile):
    from diamante.modules.history.store import HistoryStore
    from diamante.qt.charts import nice_ticks

    assert nice_ticks(0, 87)[-1] >= 87 and nice_ticks(5, 5)[-1] >= 5
    profile = admin_profile.model_copy(update={"enabled_modules": ["history"]})
    store = HistoryStore(profile)
    now = datetime.now(UTC)
    for d in range(5):
        store.add(
            [
                ("queue", "mta.example.org", 10 + d),
                ("services_down", "", 0),
                ("services_total", "", 20),
                ("quota_used", "alice@example.org", (1 + d) * 1024**3),
                ("quota_limit", "alice@example.org", 10 * 1024**3),
            ],
            at=now - timedelta(days=4 - d),
        )
    window = window_for(profile)
    page = page_of(window, "history")
    row = page.table.topLevelItem(0)
    assert row.text(0) == "mta.example.org" and row.text(1) == "14"
    assert any("mta.example.org" in line for line in page.chart.legend())

    image = page.chart.grab().toImage()
    assert not image.isNull() and image.width() > 200  # painted without errors
    assert "mta.example.org" in page.chart.accessibleDescription()

    page.view_group.button(2).setChecked(True)
    page.render()
    row = page.table.topLevelItem(0)
    assert row.text(0) == "alice@example.org" and row.text(5) == "5"  # 5 GB of 10, +1 GB/day
    assert page.chart.limit is not None and page.chart.binary
    page.view_group.button(1).setChecked(True)
    page.render()
    assert page.table.topLevelItemCount() == 2
    page.profile = profile.model_copy(update={"use_admin": False})
    page.record_now()  # refused: needs an admin profile
    assert not page.busy and page.status.kind == "warning"


def test_ported_modules_have_qt_pages():
    from diamante.modules import load_builtin_modules

    ported = {m.id for m in load_builtin_modules() if m.qt_factory is not None}
    assert {"health", "queue", "accounts", "bulk", "compare", "history"} <= ported


@pytest.mark.parametrize("name", ["light", "dark", "high_contrast"])
def test_chart_colours_contrast(qapp, name):
    """Lines are graphics: WCAG asks for at least 3:1 against the chart background."""
    from diamante.qt import charts, theme

    theme.CURRENT["palette"] = theme.PALETTES[name]
    try:
        base = theme.PALETTES[name].base
        for colour in charts.series_colours():
            assert theme.contrast(colour, base) >= 3.0, (name, colour)
    finally:
        theme.CURRENT["palette"] = theme.PALETTES["dark"]


# --------------------------------------------------------------------------- 16c1
def test_navigation_groups_and_collapse(window_for, admin_profile):
    from diamante.core.settings import load_settings
    from diamante.qt.app import HOME
    from diamante.qt.navigation import arrange, group_of

    assert group_of("queue") == "monitoring" and group_of("unknown") == "other"
    assert arrange(["queue", "accounts", "health"], ["accounts"]) == [
        ("favourites", ["accounts"]),
        ("monitoring", ["health", "queue"]),
    ]
    profile = admin_profile.model_copy(
        update={"enabled_modules": ["queue", "health", "accounts", "bulk"]}
    )
    window = window_for(profile)
    assert window.page_ids() == [HOME, "health", "queue", "accounts", "bulk"]
    assert window.page_group("accounts") == "users" and window.page_group(HOME) is None
    head = window.sidebar.topLevelItem(1)
    head.setExpanded(False)
    assert "monitoring" in load_settings().collapsed_groups
    assert window.show_page("queue") and head.isExpanded()  # opening a page reopens it
    assert "monitoring" not in load_settings().collapsed_groups
    window._jump(3)
    assert window.current_page() == "accounts"


def test_search_hint_is_readable_in_both_states(window_for, admin_profile):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QColor, QFocusEvent

    from diamante.qt import theme

    window = window_for(admin_profile)
    window.apply_prefs("it", "light")
    muted = QColor(theme.PALETTES["light"].muted)
    box = window.search
    box.focusInEvent(QFocusEvent(QEvent.Type.FocusIn))
    assert box.palette().placeholderText().color() == muted
    box.focusOutEvent(QFocusEvent(QEvent.Type.FocusOut))
    assert box.palette().placeholderText().color() != muted
    window.apply_prefs("it", "dark")


def test_global_search_and_quick_actions(window_for, admin_profile, monkeypatch):
    import diamante.qt.app as app_module

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    opened = []
    window.register_opener("account", "accounts", opened.append)
    assert window.global_search("bob@example.org") and opened == ["bob@example.org"]
    assert window.current_page() == "accounts"
    shown = []
    monkeypatch.setattr(app_module, "open_palette", lambda _w, _c, text="": shown.append(text))
    assert not window.global_search("queue")
    assert shown == ["queue"]  # not an address: the palette, pre-filled
    labels = [label for label, _slot in window.quick_actions()]
    assert any("account" in label.lower() for label in labels)
    assert window.home.quick_labels() == labels
    groups = window.quick_groups()
    assert len(groups) == len(labels) and set(groups) <= {"users", "other"}
    names = [w.text() for w in window.home.findChildren(QLabel)]
    assert "Utenti e gruppi" in names or "Users and groups" in names
    assert any(c.label in labels for c in window.commands())


def test_home_tiles(window_for, admin_profile, user_profile):
    from diamante.modules.health.checks import CheckResult, Status

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["health"]}))
    home = window.home
    assert home.available()
    home.show_results(
        {
            "health": CheckResult("health", Status.OK, "ok", details={"healthy": True}),
            "queue": CheckResult(
                "queue",
                Status.WARNING,
                "q",
                details={"servers": [{"server": "m", "queues": {}, "error": None, "total": 7}]},
            ),
        }
    )
    assert home.tiles["health"].badge_text().startswith("✔")
    assert "7" in home.tiles["queue"].text.text()
    assert home.tiles["queue"].badge_text().startswith("⚠")
    home.tiles["queue"].open_btn.click()
    assert window.current_page() == "health"  # queue page not enabled: Health instead


def test_home_tiles_need_admin(window_for, user_profile):
    window = window_for(user_profile)
    assert not window.home.available() and not window.home.refresh_btn.isEnabled()


def test_table_context_menu_and_copy(qapp):
    from diamante.qt.page import copy_all, make_tree, set_tree_menu, tree_item, tree_menu

    tree = make_tree(["A", "B"], multi=True)
    parent = tree_item(("p", "1"))
    tree.addTopLevelItem(parent)
    parent.addChild(tree_item(("c", "2")))
    called = []
    set_tree_menu(tree, lambda: [("Do it", lambda: called.append(1), True)])
    menu = tree_menu(tree)
    texts = [a.text() for a in menu.actions() if a.text()]
    assert texts[0] == "Do it…"  # changes Carbonio: marked, runs the page's own flow
    assert len(texts) == 5 and texts[-2:] == [t("qt.export_xlsx"), t("qt.export_csv")]
    menu.actions()[0].trigger()
    assert called == [1]
    assert copy_all(tree) == "A\tB\np\t1\n  c\t2"
    assert QApplication.clipboard().text() == "A\tB\np\t1\n  c\t2"


def test_account_card_actions_confirmed(window_for, admin_profile, confirmations, monkeypatch):
    from diamante.modules.accounts import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    account = api.Account(
        "u@example.org",
        "id1",
        {
            "zimbraAccountStatus": ["locked"],
            "zimbraMailAlias": ["a1@example.org"],
            "zimbraHideInGal": ["TRUE"],
        },
    )
    page.loaded(
        (
            account,
            [
                api.Membership("direct@example.org", "d1", "", False),
                api.Membership("nested@example.org", "d2", "direct@example.org", False),
            ],
            [],
        )
    )
    badges = page.card.badge_texts()
    assert badges[0].startswith("✖") and len(badges) == 2  # locked + hidden
    assert page.alias_tree.topLevelItem(0).text(0) == "a1@example.org"
    page.list_tree.topLevelItem(1).setSelected(True)  # nested: cannot be removed here
    assert page._list_menu() == []
    page.list_tree.topLevelItem(0).setSelected(True)
    assert len(page._list_menu()) == 1
    page.alias_tree.topLevelItem(0).setSelected(True)
    monkeypatch.setattr(page, "client", lambda: None)  # planning aliases needs no call
    page.remove_selected_aliases()
    wait_idle(page)
    change, dry_run = confirmations[-1]
    assert dry_run and "a1@example.org" in "\n".join(change.lines)


# --------------------------------------------------------------------------- 16c2
def test_signatures_page(window_for, admin_profile, tmp_path):
    from diamante.modules.signatures import plans
    from diamante.modules.signatures.template import Template, render

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["signatures"]}))
    page = page_of(window, "signatures")
    assert window.page_group("signatures") == "mailboxes"
    # Read-only profile: preview only.
    assert not page.check_btn.isEnabled() and not page.apply_btn.isEnabled()
    assert page.write_hint is not None and page.status.kind == "info"  # how to start
    page.boxes["text"].setPlainText("{{unknown}}")
    assert page.current_template() is None and page.status.kind == "warning"
    page.boxes["text"].setPlainText("{{displayName}}")
    template = page.current_template()
    assert template is not None and template.text == "{{displayName}}"
    page.preview()  # no accounts or domain: nothing starts
    assert page.status.kind == "warning" and not page.busy
    page.template = Template(name="x", text="{{name}}")
    page.targets = [plans.Target("u@example.org", render(page.template, "u@example.org", {}))]
    page.update_buttons()
    assert page.save_btn.isEnabled() and not page.check_btn.isEnabled()
    page.save_to(tmp_path)
    assert page.status.kind == "ok" and any(tmp_path.iterdir())
    source = tmp_path / "sig.txt"
    source.write_text("Hello {{name}}", encoding="utf-8")
    page.load_path("text", source)
    assert page.boxes["text"].toPlainText() == "Hello {{name}}"


def test_mailbox_page(window_for, admin_profile, confirmations):
    from diamante.modules.mailbox import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["mailbox"]}))
    page = page_of(window, "mailbox")
    assert page.delegated and not page.search_btn.isEnabled()
    assert not page.query_entry.isEnabled() and page.preview.placeholderText()
    assert page.write_hint is not None  # read-only: why Open is refused, next to it
    page.account_entry.setText("u@example.org")
    page.open()  # read-only admin profile: refused before any dialog or request
    assert page.status.kind == "warning" and not confirmations and page.session is None
    page.show_folders(
        [
            api.Folder("2", "Inbox", "/Inbox", parent="1", view="message", count=3),
            api.Folder("9", "Sub", "/Inbox/Sub", parent="2", view="message", count=1, depth=1),
        ]
    )
    inbox = page.folder_tree.topLevelItem(0)
    assert inbox.text(0) == "Inbox" and inbox.child(0).text(0) == "Sub"
    page.session = object()  # pretend a mailbox is open
    page.loaded(([api.MessageSummary("257", subject="Hello", flags="a")], True))
    assert page.tree.topLevelItem(0).text(2) == "Hello"
    assert page.next_btn.isEnabled() and not page.prev_btn.isEnabled()
    assert page._message_menu() == []  # nothing selected
    page.tree.blockSignals(True)
    page.tree.topLevelItem(0).setSelected(True)
    page.tree.blockSignals(False)
    assert page._message_menu()[0][2] is False  # export: local, not a change to Carbonio


def test_watcher_page(window_for, user_profile):
    window = window_for(user_profile.model_copy(update={"enabled_modules": ["watcher"]}))
    page = page_of(window, "watcher")
    assert not page.delegated and page.account.text() == user_profile.username
    assert not page.stop_btn.isEnabled() and page.start_btn.isEnabled()
    assert page.badge is not None and page.badge.text().startswith("⚠")
    spec = page.spec()
    assert spec is not None and spec.rules == ("log",) and spec.account is None
    for box in page.rule_boxes.values():
        box.setChecked(False)
    assert page.spec() is None and page.status.kind == "warning"
    page.events.put("line from the worker")
    page.drain()
    assert "line from the worker" in page.log_view.toPlainText()
    page.shutdown()  # nothing running: no error
    assert page.stop_requested


def test_calendar_page(window_for, user_profile):
    from datetime import date, datetime, time

    from PySide6.QtCore import QDate, QTime

    from diamante.modules.calendar.api import Slot
    from diamante.modules.calendar.qt import people_from

    assert people_from("a@example.org; b@example.org\nA@example.org") == [
        "a@example.org",
        "b@example.org",
    ]
    window = window_for(user_profile.model_copy(update={"enabled_modules": ["calendar"]}))
    page = page_of(window, "calendar")
    page.run()  # nobody entered
    assert page.status.kind == "warning" and not page.busy
    page.first.setDate(QDate(2026, 12, 7))
    page.days.setValue(1)
    window_ = page.window()
    day = date(2026, 12, 7)
    busy = Slot(
        datetime.combine(day, time(9)).astimezone(),
        datetime.combine(day, time(17)).astimezone(),
        "busy",
    )
    page.show({"a@example.org": [busy]}, window_, 30)
    assert "a@example.org" in page.output.toPlainText() and "█" in page.output.toPlainText()
    grid = page.output
    assert grid.item(1, 0).text() == "a@example.org"  # row 0: the day
    tips = [grid.item(1, c).toolTip() for c in range(1, grid.columnCount())]
    assert any(tip.endswith(t("cal.state.busy")) for tip in tips)
    assert any(tip.endswith(t("cal.state.free")) for tip in tips)  # words, not colour only
    slot = page.free.topLevelItem(0)
    assert (slot.text(1), slot.text(2)) == ("17:00", "18:00")
    assert len(page.free_slots()) == 1
    assert window.recent_list.item(0).text().endswith("a@example.org")
    page.add_person("b@example.org")
    assert page.people_list() == ["b@example.org"]
    page.day_end.setTime(QTime(8, 0))  # end before start
    with pytest.raises(ValueError):
        page.window()


# --------------------------------------------------------------------------- 16c3
def test_whohas_page(window_for, admin_profile):
    from diamante.modules.whohas.api import AccessEntry

    window = window_for(
        admin_profile.model_copy(update={"enabled_modules": ["accounts", "whohas"]})
    )
    page = page_of(window, "whohas")
    page.run()  # nothing entered
    assert page.status.kind == "warning" and not page.busy
    assert page.folder.isHidden() and page.members.isHidden()  # only for their target
    entries = [
        AccessEntry("bob@example.org", "usr", "grant", "a@example.org", "sendAs"),
        AccessEntry("all", "all", "grant", "a@example.org", "sendToDistList", deny=True),
        AccessEntry("carol@example.org", "usr", "share", "/Calendar", "r", via="staff"),
    ]
    page.entries = entries
    page.render()
    assert page.tree.topLevelItemCount() == 2
    grants = page.tree.topLevelItem(0)
    rows = [grants.child(i) for i in range(grants.childCount())]
    denied = t("who.denied", right="").strip()
    assert any(r.text(2).endswith(denied) for r in rows)  # deny in words
    deny = next(r for r in rows if r.text(2).endswith(denied))
    from diamante.qt.page import text_brush

    assert deny.foreground(0).color() == text_brush("danger").color()  # and in colour
    bob = next(r for r in rows if r.text(0) == "bob@example.org")
    page.tree.clearSelection()
    bob.setSelected(True)
    labels = [label for label, _slot, changes in page._menu() if not changes]
    assert len(labels) == 2  # open the account card, who has access to bob
    page.filter.setText("carol")
    assert page.tree.topLevelItemCount() == 1


def test_finder_page(window_for, admin_profile):
    from diamante.modules.finder import api

    window = window_for(
        admin_profile.model_copy(update={"enabled_modules": ["accounts", "whohas", "finder"]})
    )
    page = page_of(window, "finder")
    page.run()  # nothing entered
    assert page.status.kind == "warning" and not page.busy
    found = [
        api.DirEntry("account", "alice@example.org", "1", "Alice", "active"),
        api.DirEntry("alias", "boss@example.org", "2", target="alice@example.org"),
    ]
    page.show(("text", found))
    assert page.tree.topLevelItemCount() == 2
    alias = page.tree.topLevelItem(1).child(0)
    page.tree.clearSelection()
    alias.setSelected(True)
    assert page._selected() == ("account", "alice@example.org")  # the alias' target
    labels = [label for label, _slot, _writes in page._menu()]
    assert len(labels) == 3 and labels[-1] == t("obj.duplicate")  # as on the card
    owners = api.Owners(
        "x@example.org", [found[0], api.DirEntry("dl", "staff@example.org", "3")], []
    )
    page.show(("owner", owners))
    assert page.status.kind == "danger" and "CONFL" in page.status.text()  # in words
    root = api.Node(
        "staff@example.org",
        "list",
        [api.Node("alice@example.org", "member"), api.Node("staff@example.org", "cycle")],
    )
    tree = api.ListTree(root, ["alice@example.org"], ["staff → staff"], 1, False)
    page.show(("tree", tree))
    assert page.tree.topLevelItemCount() == 3  # hierarchy, recipients, cycles
    assert page.tree.topLevelItem(0).childCount() == 2
    assert page.tree.topLevelItem(0).isExpanded()  # first level open
    page.filter.setText("alice")
    assert page.tree.topLevelItemCount() == 1  # filtered: recipients only
    page.filter.clear()
    page.show(("conflicts", []))
    assert page.tree.topLevelItemCount() == 0 and page.status.kind == "ok"


def test_doctor_page(window_for, admin_profile, tmp_path):
    from diamante.core.profiles import ProfileStore
    from diamante.modules.doctor.model import DoctorReport, Finding, Severity

    profile = admin_profile.model_copy(update={"enabled_modules": ["doctor"]})
    window = window_for(profile)
    page = page_of(window, "doctor")
    assert not page.export_btn.isEnabled()
    for box in page.section_boxes.values():
        box.setChecked(False)
    page.run()  # no section chosen
    assert page.status.kind == "warning" and not page.busy
    report = DoctorReport(
        findings=[
            Finding("dns_mx", Severity.CRITICAL, "example.org", "doc.f.mx_missing"),
            Finding(
                "dns_spf", Severity.OK, "example.org", "doc.f.spf_ok", {"record": "v=spf1 -all"}
            ),
        ],
        sections=("dns",),
    )
    page.show(report)
    assert page.export_btn.isEnabled() and page.status.kind == "danger"
    assert page.tree.topLevelItemCount() == 2
    first = page.tree.topLevelItem(0).child(0)
    assert first.text(0) == Severity.CRITICAL.label  # severity in words
    first.setSelected(True)
    assert "MX" in page.why.toPlainText()
    page.problems_only.setChecked(True)
    assert page.tree.topLevelItemCount() == 1
    page.selectors.setText("sel1, example.org:s2")
    page.save_selectors()
    assert ProfileStore().get(profile.name).dkim_selectors == ["sel1", "example.org:s2"]
    page.selectors.setText("bad sel,")
    page.save_selectors()  # invalid: refused with a message, profile unchanged
    assert page.status.kind == "danger"
    assert ProfileStore().get(profile.name).dkim_selectors == ["sel1", "example.org:s2"]
    assert page.dns_servers.accessibleName() and not page.dns_servers.text()
    page.dns_servers.setText("192.0.2.53, 2001:db8::53")
    page.save_dns_servers()
    assert page.status.kind == "ok"
    assert ProfileStore().get(profile.name).dns_servers == ["192.0.2.53", "2001:db8::53"]
    page.dns_servers.setText("dns.example.net")
    page.save_dns_servers()  # not an IP address: refused, profile unchanged
    assert page.status.kind == "danger"
    assert ProfileStore().get(profile.name).dns_servers == ["192.0.2.53", "2001:db8::53"]
    page.show(
        DoctorReport(
            findings=[
                Finding(
                    "dns_split",
                    Severity.WARNING,
                    "example.org",
                    "doc.f.dns_split",
                    {"mname": "dc01.corp.internal"},
                )
            ],
            sections=("dns",),
            dns_servers=("192.0.2.53",),
            dns_source="profile",
        )
    )
    assert page.status.kind == "warning" and "192.0.2.53" in page.status.text()
    assert page.tree.topLevelItemCount() == 1
    assert page.export_to(tmp_path) and any(tmp_path.iterdir())


def test_reports_page(window_for, admin_profile, tmp_path):
    from diamante.modules.audit_reports.model import Cancelled, Report

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["audit_reports"]}))
    page = page_of(window, "audit_reports")
    assert window.page_group("audit_reports") == "admin"
    for i in range(page.kind.count()):
        page.kind.setCurrentIndex(i)
        assert page.days.isHidden() == (page.report_id != "inactive")  # only where it applies
        assert page.mailboxes.isHidden() == (page.report_id != "grants")
    assert page.progress.isHidden() and page.result_box.isHidden()  # nothing generated yet
    page.xlsx.setChecked(False)
    page.pdf.setChecked(False)
    page.generate()  # no format
    assert page.status.kind == "warning" and page.control is None
    assert not page.cancel_btn.isEnabled() and not page.open_btn.isEnabled()
    page.events.put((3, 10, "a@example.org"))
    page.poll()
    assert page.progress.value() == 300
    page.finished((Report("quota", "report.quota.title", "p", "h"), [tmp_path / "r.xlsx"]), None)
    assert page.status.kind == "ok" and page.open_btn.isEnabled()
    assert page.result.topLevelItem(0).text(1).endswith("r.xlsx")
    assert not page.result_box.isHidden()
    page.finished(None, Cancelled())
    assert page.status.kind == "info"
    page.finished(None, RuntimeError("authToken=abc boom"))
    assert page.status.kind == "danger" and "abc" not in page.status.text()


# --------------------------------------------------------------------------- 17a
def test_search_targets_and_rows():
    from diamante.modules.finder.api import DirEntry
    from diamante.qt.search import Target, row_text, target_of

    alias = DirEntry(
        "alias", "boss@example.org", "1", target="a@example.org", target_type="account"
    )
    assert target_of(alias) == Target("account", "a@example.org")
    list_alias = DirEntry("alias", "all@example.org", "2", target="s@example.org", target_type="dl")
    assert target_of(list_alias) == Target("dl", "s@example.org")
    room = DirEntry("resource", "room@example.org", "3", display="Room")
    assert target_of(room) == Target("resource", "room@example.org")  # Find if no page
    assert target_of(DirEntry("domain", "example.org", "4")) == Target("domain", "example.org")
    assert row_text(room).startswith("room@example.org — ") and "Room" in row_text(room)
    assert "a@example.org" in row_text(alias)


def wait_search(search, timeout=5.0):
    deadline = time.monotonic() + timeout
    while search.running or search.timer.isActive():
        if time.monotonic() > deadline:
            raise AssertionError("search still running")
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()


def test_directory_search_as_you_type(window_for, admin_profile, monkeypatch):
    from diamante.modules.finder.api import DirEntry
    from diamante.qt import search as search_mod

    calls = []

    class FakeClient:
        def __init__(self, *_a, **_k):
            pass

        def login(self):
            pass

    def fake_quick(client, text, *, domains=True):
        calls.append((text, domains))
        if text == "boom@x":
            raise RuntimeError("authToken=abc boom")
        return [DirEntry("account", f"{text}.one@example.org", "1", display="One")], False

    monkeypatch.setattr(search_mod, "SoapClient", FakeClient)
    monkeypatch.setattr(search_mod, "quick_search", fake_quick)
    opened = []
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["finder"]}))
    window.openers["account"] = ("finder", opened.append)
    directory = window.directory
    assert directory.available

    window.search.setText("al")
    window._search_edited("al")  # too short: nothing is asked
    assert not directory.timer.isActive()
    window.search.setText("ali")
    window._search_edited("ali")
    assert directory.timer.isActive()  # waits for a pause in typing
    wait_search(directory)
    assert calls == [("ali", True)]
    assert not directory.domains_allowed  # a domain admin: domains not asked again
    row = next(iter(window.search_targets))
    assert row.startswith("ali.one@example.org")
    rows = window.completer_model.stringList()
    assert rows[0] == row and list(window.search_targets) == [row]  # objects first
    assert set(rows[1:]) == set(window.search_commands)  # then pages and actions
    assert any("alias" in r.lower() for r in rows[1:])  # "ali" also finds an action
    assert "1" in window.status.text()  # announced for screen readers

    assert window.open_search_row(row)
    assert opened == ["ali.one@example.org"]
    assert window.global_search(row)  # Enter right after: not opened twice
    assert opened == ["ali.one@example.org"]

    # Results for text no longer in the box are dropped.
    window.search.setText("alix")
    window.show_directory_results("ali", [DirEntry("account", "old@example.org", "9")])
    assert all("old@" not in r for r in window.completer_model.stringList())

    # Errors are shown redacted, and the next search logs in again.
    window.search.setText("boom@x")
    window._search_edited("boom@x")
    wait_search(directory)
    assert window.status.kind == "warning" and "abc" not in window.status.text()
    assert directory.client is None and calls[-1] == ("boom@x", False)


def test_directory_search_user_profile_and_recents(window_for, user_profile):
    window = window_for(user_profile.model_copy(update={"enabled_modules": ["calendar"]}))
    assert not window.directory.available  # SearchDirectory needs an admin profile
    window.remember("calendar", "anna@example.org")
    window.search.setText("ann")
    window._search_edited("ann")
    assert not window.directory.timer.isActive()
    (row,) = window.completer_model.stringList()
    assert row.endswith("anna@example.org")  # recent objects still offered
    from diamante.modules.finder.api import DirEntry

    window.directory_text = "ann"
    window.directory_entries = [DirEntry("calendar", "anna@example.org", "1")]
    window._fill_completer("ann")
    assert window.completer_model.stringList() == [row]  # not offered twice


def test_finder_opens_lists_domains_and_text(window_for, admin_profile, monkeypatch):
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["finder"]}))
    page = page_of(window, "finder")
    runs = []
    monkeypatch.setattr(page, "run", lambda: runs.append((page.mode_id, page.query.text())))
    assert {"dl", "domain", "find"} <= set(window.openers)
    from diamante.qt.search import Target

    window.open_target(Target("domain", "example.org"))
    assert runs[-1] == ("text", "example.org") and page.domain.text() == "example.org"
    window.open_target(Target("dl", "staff@example.org"))
    assert runs[-1] == ("tree", "staff@example.org")
    window.open_target(Target("account", "a@example.org"))  # no accounts page: Find
    assert runs[-1] == ("text", "a@example.org") and page.domain.text() == ""


# --------------------------------------------------------------------------- 17b
def test_export_table_as_shown(window_for, admin_profile, tmp_path, monkeypatch):
    from openpyxl import load_workbook

    from diamante.modules.whohas.api import AccessEntry
    from diamante.qt import page as page_mod

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["whohas"]}))
    page = page_of(window, "whohas")
    page.entries = [
        AccessEntry("bob@example.org", "usr", "grant", "a@example.org", "sendAs"),
        AccessEntry("=cmd|x", "usr", "grant", "other.test", "x"),
        AccessEntry("carol@example.org", "usr", "share", "/Calendar", "r"),
    ]
    page.render()
    page.tree.topLevelItem(0).setExpanded(False)  # collapsed groups are exported too
    page.filter.setText("example")  # ...but filtered-out rows are not
    rows = page_mod.table_rows(page.tree)
    assert [r.depth for r in rows] == [0, 1, 0, 1] and rows[0].group
    assert all("=cmd" not in c for r in rows for c in r.cells)

    xlsx = page_mod.export_tree(page.tree, tmp_path / "w.xlsx")
    ws = load_workbook(xlsx).active
    assert ws.title == t("who.title") and ws["A3"].value == "bob@example.org"
    assert page.status.kind == "ok" and "4" in page.status.text()

    # The menu entry asks where to save (suggested name in the exports folder) and
    # adds the extension when it is missing.
    asked = {}

    def fake_dialog(parent, title, suggested, filters):
        asked["suggested"] = suggested
        return str(tmp_path / "chosen"), filters

    monkeypatch.setattr(page_mod.QFileDialog, "getSaveFileName", fake_dialog)
    written = page_mod.ask_export(page.tree, "csv")
    assert written == tmp_path / "chosen.csv" and written.exists()
    assert asked["suggested"].endswith(".csv") and t("who.title") in asked["suggested"]

    # A failure is shown on the page, nothing raised from the menu.
    monkeypatch.setattr(
        page_mod.tables, "export_table", lambda *a: (_ for _ in ()).throw(OSError("disk full"))
    )
    assert page_mod.ask_export(page.tree, "xlsx") is None
    assert page.status.kind == "danger" and "disk full" in page.status.text()


def test_export_disabled_on_empty_table(qapp):
    from diamante.qt.page import make_tree, tree_menu

    menu = tree_menu(make_tree(["A"]))
    exports = [a for a in menu.actions() if a.text() in (t("qt.export_xlsx"), t("qt.export_csv"))]
    assert len(exports) == 2 and not any(a.isEnabled() for a in exports)


# --------------------------------------------------------------------------- 17c
def _a_list(**kw):
    from diamante.modules.lists.api import DistList, Owner

    return DistList(
        "staff@example.org",
        "dl-1",
        members=["a@example.org", "b@example.org"],
        owners=[Owner("boss@example.org", "o1", "usr")],
        attrs={
            "zimbraMailAlias": ["staff@example.org", "team@example.org"],
            "displayName": ["Staff"],
            "zimbraMailStatus": ["disabled"],
        },
        **kw,
    )


def test_lists_page_card_and_confirmed_plans(window_for, admin_profile, confirmations, monkeypatch):
    from diamante.modules.lists import api as dl_api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["lists"]}))
    page = page_of(window, "lists")
    dl = _a_list()
    page.loaded(dl)
    assert page.card.title.text() == "staff@example.org" and "Staff" in page.card.subtitle.text()
    assert any(b.startswith("✖") for b in page.card.badge_texts())  # delivery disabled
    assert page.card.tabs.tabText(0).endswith("(2)") and page.alias_tree.topLevelItemCount() == 1
    assert page.owner_tree.topLevelItem(0).text(0) == "boss@example.org"
    assert page.paste.isEnabled() and not page.dynamic_note.isVisibleTo(page)
    page.member_filter.setText("b@")
    assert page.member_tree.topLevelItem(0).isHidden()

    monkeypatch.setattr(page, "client", lambda: None)
    monkeypatch.setattr(dl_api, "get_list", lambda _c, _name: dl)  # read again before planning

    page.paste.setPlainText("c@example.org; not-an-address")
    page.members(add=True)
    assert page.status.kind == "warning" and "not-an-address" in page.status.text()
    assert confirmations == []

    page.paste.setPlainText("Carl <c@example.org>\nd@example.org, a@example.org")
    page.members(add=True)
    wait_idle(page)
    change, dry_run = confirmations[-1]
    assert dry_run and "c@example.org" in "\n".join(change.lines)
    assert t("dlp.already_member", address="a@example.org") in "\n".join(change.lines)
    assert page.paste.toPlainText()  # a dry run keeps the pasted text

    page.member_filter.clear()
    page.member_tree.topLevelItem(0).setSelected(True)
    entries = page._member_menu()
    assert entries[-1][2] is True  # removing changes Carbonio
    page.remove_selected_members()
    wait_idle(page)
    assert "a@example.org" in "\n".join(confirmations[-1][0].lines)

    page.props["displayName"].setText("All staff")
    assert "zimbraPrefReplyToEnabled" not in page.wanted_properties()  # default, unset
    page.save_properties()
    wait_idle(page)
    shown = f"{t('dl.prop.displayName')}: Staff → All staff"
    assert shown in "\n".join(confirmations[-1][0].lines)

    page.delete()
    wait_idle(page)
    assert t("dlp.delete", name="staff@example.org") in "\n".join(confirmations[-1][0].lines)
    assert page.dl is dl  # dry run: the card stays


def test_lists_page_dynamic_and_new_list(window_for, admin_profile):
    from diamante.modules.lists.qt import NewListDialog

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["lists"]}))
    page = page_of(window, "lists")
    page.loaded(_a_list(dynamic=True))
    assert not page.paste.isEnabled() and page.dynamic_note.isVisibleTo(page)
    page.member_tree.topLevelItem(0).setSelected(True)
    assert all(not changes for _label, _slot, changes in page._member_menu())

    dialog = NewListDialog(page)
    dialog.entries["name"].setText("bad name")
    dialog.collect()
    assert dialog.values is None and dialog.error.kind == "danger"
    dialog.entries["name"].setText("new@example.org")
    dialog.entries["displayName"].setText("New")
    dialog.collect()
    assert dialog.values == ("new@example.org", {"displayName": "New"})
    assert dialog.member_url == "" and not dialog.url.isEnabled()
    dialog.values = None
    dialog.dynamic.setChecked(True)
    dialog.collect()  # a dynamic list needs its rule
    assert dialog.values is None and dialog.error.kind == "danger"
    dialog.url.setText("??sub?(ou=Sales)")
    dialog.collect()
    assert dialog.member_url == "ldap:///??sub?(ou=Sales)" and dialog.values is not None
    assert page.rule_btn.isVisibleTo(page)


def test_lists_fall_back_to_find(window_for, admin_profile):
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["finder"]}))
    assert window.openers["dl"][0] == "finder"


def test_lists_open_in_their_card(window_for, admin_profile):
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["finder", "lists"]}))
    assert window.openers["dl"][0] == "lists"  # whatever the order the pages were built in
    from diamante.modules.finder.api import DirEntry

    finder = page_of(window, "finder")
    finder.show(("text", [DirEntry("dl", "staff@example.org", "1")]))
    item = finder.tree.topLevelItem(0)
    item = item.child(0) if item.childCount() else item
    item.setSelected(True)
    assert t("find.open_list") in [label for label, _slot, _w in finder._menu()]
    opened = []
    window.openers["dl"] = ("lists", opened.append)
    assert window.open_object("dl", "staff@example.org")
    assert window.current_page() == "lists" and opened == ["staff@example.org"]


# --------------------------------------------------------------------------- 17e
def test_account_access_tab(window_for, admin_profile, confirmations, monkeypatch):
    from diamante.modules.accounts import api
    from diamante.modules.accounts import qt as acc_qt
    from diamante.modules.audit_reports.api import Share

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    account = api.Account("office@example.org", "acc-1", {"displayName": ["Office"]})
    held = Share(
        "office@example.org", "/Inbox", "message", "rwidx", "usr", "a@example.org", "", False,
        "2", "g-1",
    )  # fmt: skip
    page.loaded((account, [], [], [], "", [held], ""))
    assert page.card.tabs.tabText(page.access_index).endswith("(1)")
    row = page.access.tree.topLevelItem(0)
    assert row.text(0) == "a@example.org" and t("account.access.level.edit") in row.text(2)

    monkeypatch.setattr(page, "client", lambda: None)
    monkeypatch.setattr(acc_qt, "shares_of", lambda _c, _name: [held])
    page.grant_access()  # no grantee written
    assert page.status.kind == "warning" and confirmations == []
    page.access.grantee.setText("b@example.org")
    page.access.folder.setCurrentIndex(0)  # whole mailbox
    page.access.level.setCurrentIndex(0)  # read
    page.grant_access()
    wait_idle(page)
    change, dry_run = confirmations[-1]
    text = "\n".join(change.lines)
    assert dry_run and t("shp.whole") in text and t("account.access.level.read") in text

    page.access.folder.setEditText("Projects/2026")
    assert page.access.chosen_folder() == "/Projects/2026"

    row.setSelected(True)
    assert page.access._menu()[0][2] is True  # removing changes Carbonio
    page.revoke_access()
    wait_idle(page)
    removed = t("shp.remove", who="a@example.org", where="/Inbox")
    assert removed in "\n".join(confirmations[-1][0].lines)

    page.loaded((account, [], [], [], "", None, "permission denied"))
    assert page.access.error.isVisibleTo(page.access)
    assert "(" not in page.card.tabs.tabText(page.access_index)


def test_resources_page_card_and_confirmed_plans(
    window_for, admin_profile, confirmations, monkeypatch
):
    from diamante.modules.resources import api as res_api
    from diamante.modules.resources.api import Resource
    from diamante.modules.resources.qt import NewResourceDialog

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["resources"]}))
    page = page_of(window, "resources")
    assert window.openers["resource"][0] == "resources"
    room = Resource(
        "room@example.org",
        "res-1",
        {
            "displayName": ["Meeting room"],
            "zimbraCalResType": ["Location"],
            "zimbraCalResAutoAcceptDecline": ["FALSE"],
            "zimbraCalResBuilding": ["B"],
            "zimbraCalResCapacity": ["10"],
        },
    )
    page.listed([room, Resource("van@example.org", "r2", {"zimbraCalResType": ["Equipment"]})])
    assert page.table.topLevelItemCount() == 2
    assert page.table.topLevelItem(1).text(1) == t("res.type.Equipment")
    page.loaded(room)
    assert page.card.title.text() == "room@example.org"
    assert "B" in page.card.subtitle.text() and "10" in page.card.subtitle.text()
    page.close_card()
    assert page.resource is None and page.card.title.text() == "" and page.name.text() == ""
    page.loaded(room)
    assert any(t("res.badge.manual") in b for b in page.card.badge_texts())
    assert not page.props["zimbraCalResAutoAcceptDecline"].isChecked()
    assert page.props["zimbraCalResAutoDeclineIfBusy"].isChecked()  # default TRUE
    assert "zimbraCalResAutoDeclineIfBusy" not in page.wanted_properties()  # unset, default

    monkeypatch.setattr(page, "client", lambda: None)
    monkeypatch.setattr(res_api, "get_resource", lambda _c, _name: room)
    page.props["zimbraCalResCapacity"].setText("many")
    page.save_properties()
    assert page.status.kind == "warning" and confirmations == []
    page.props["zimbraCalResCapacity"].setText("12")
    page.save_properties()
    wait_idle(page)
    change, dry_run = confirmations[-1]
    capacity = t("res.prop.zimbraCalResCapacity")
    assert dry_run and f"{capacity}: 10 → 12" in "\n".join(change.lines)

    page.delete()
    wait_idle(page)
    assert t("rsp.delete", name="room@example.org") in "\n".join(confirmations[-1][0].lines)
    assert page.resource is room  # dry run: the card stays

    dialog = NewResourceDialog(page)
    dialog.name.setText("new@example.org")
    dialog.collect()
    assert dialog.values is None and dialog.error.kind == "danger"  # no display name
    dialog.display.setText("New room")
    dialog.entries["zimbraCalResCapacity"].setText("6")
    dialog.collect()
    assert dialog.values == (
        "new@example.org",
        "Location",
        "New room",
        {"zimbraCalResCapacity": "6"},
    )


def test_resources_open_from_find(window_for, admin_profile):
    from diamante.modules.finder.api import DirEntry

    window = window_for(
        admin_profile.model_copy(update={"enabled_modules": ["finder", "resources"]})
    )
    finder = page_of(window, "finder")
    finder.show(("text", [DirEntry("resource", "room@example.org", "1")]))
    item = finder.tree.topLevelItem(0)
    item = item.child(0) if item.childCount() else item
    item.setSelected(True)
    assert t("find.open_resource") in [label for label, _slot, _w in finder._menu()]
    opened = []
    window.openers["resource"] = ("resources", opened.append)
    assert window.open_object("resource", "room@example.org")
    assert window.current_page() == "resources" and opened == ["room@example.org"]


def test_onboarding_page(window_for, admin_profile, confirmations, monkeypatch, tmp_path):
    from diamante.modules.accounts import plans as account_plans
    from diamante.modules.onboarding import plans, qt, templates

    profile = admin_profile.model_copy(
        update={"enabled_modules": ["onboarding"], "write_mode_enabled": True}
    )
    window = window_for(profile)
    page = page_of(window, "onboarding")
    assert page.table.topLevelItemCount() == 0
    assert not page.results_group.isVisibleTo(page)  # Results appear on demand
    assert page.dry_run.isVisibleTo(page) and page.write_hint is None  # bar at the bottom
    page.onboard()  # no template yet
    assert page.status.kind == "warning"

    page.new_template()
    page.t_name.setText("Office staff")
    page.t_domain.setText("example.org")
    page.t_attrs.setPlainText("userPassword=x")
    page.save_template()
    assert page.status.kind == "warning" and page.table.topLevelItemCount() == 0
    page.t_attrs.setPlainText("company=Example")
    page.t_aliases.setPlainText("{g}.{surname}")
    page.t_shares.setPlainText("office@example.org /Inbox edit")
    page.save_template()
    assert page.status.kind == "ok" and page.table.topLevelItemCount() == 1
    saved = templates.TemplateStore(profile.id).get("office staff")
    assert saved.attrs == {"company": "Example"} and saved.shares[0].level == "edit"

    out = tmp_path / "shared"
    page.export_to(templates.TemplateStore(profile.id), out)
    assert (tmp_path / "shared.json").exists() and page.status.kind == "ok"
    page.duplicate()
    page.t_name.setText("Teachers")
    page.save_template()
    assert page.table.topLevelItemCount() == 2
    page.import_from(templates.TemplateStore(profile.id), tmp_path / "shared.json")
    assert page.table.topLevelItemCount() == 2  # same name: replaced

    page.refresh(select="Office staff")
    page.given.setText("Nicolò")
    page.surname.setText("D'Angelo")
    assert page.address.placeholderText() == "nicolo.dangelo@example.org"
    assert page.aliases.text() == "n.dangelo@example.org"

    shown: list[str] = []
    monkeypatch.setattr(qt, "show_password", lambda _parent, password: shown.append(password))
    monkeypatch.setattr(page, "client", lambda: object())

    def fake_plan(_client, tpl, person, *, password):
        change = PlannedChange("account.create", person.address or "x@example.org", "create")
        step = account_plans.Step(change, lambda c: None)
        return account_plans.Plan("p", "x@example.org", [step])

    monkeypatch.setattr(plans, "plan_onboard", fake_plan)
    page.dry_run.setChecked(True)
    page.onboard()
    wait_idle(page)
    assert confirmations[-1][1] is True and not shown  # dry run: no password
    assert page.given.text() == "Nicolò"

    page.dry_run.setChecked(False)
    page.onboard()
    wait_idle(page)
    assert confirmations[-1][1] is False
    assert len(shown) == 1 and len(shown[0]) >= 12
    assert page.given.text() == ""  # cleared after success
    assert page.results_group.isVisibleTo(page)


def test_logins_page(window_for, admin_profile, confirmations, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from diamante.modules.accounts import api as acc_api
    from diamante.modules.logins import api

    now = datetime.now(UTC)
    profile = admin_profile.model_copy(
        update={"enabled_modules": ["logins", "accounts"], "write_mode_enabled": True}
    )
    window = window_for(profile)
    page = page_of(window, "logins")
    assert page.quick_actions()
    page.report = api.LoginReport(
        [
            api.LoginInfo(
                "locked@example.org",
                status="lockout",
                locked_at=now - timedelta(minutes=5),
                lockout_duration=timedelta(hours=1),
            ),
            api.LoginInfo(
                "over@example.org",
                status="lockout",
                locked_at=now - timedelta(days=1),
                lockout_duration=timedelta(hours=1),
            ),
            api.LoginInfo("fail@example.org", status="active", failures=(now,), max_failures=5),
            api.LoginInfo(
                "old@example.org",
                status="active",
                password_changed=now - timedelta(days=100),
                password_max_age=90,
                last_logon=now,
            ),
        ]
    )
    page.sessions = api.Sessions(
        [api.Session("soap", "anna@example.org", "z1", "11", now, now)], {"imap": "denied"}
    )
    page.render()
    groups = [page.tree.topLevelItem(i).text(0) for i in range(page.tree.topLevelItemCount())]
    assert len(groups) == 4  # locked, failing, expired, sessions
    locked = page.tree.topLevelItem(0)
    assert locked.childCount() == 2
    states = {locked.child(i).text(0): locked.child(i).text(1) for i in range(2)}
    assert states["locked@example.org"] != states["over@example.org"]  # in words, not colour only
    assert page.status.kind == "warning"  # one session type refused

    page.filter.setText("anna")
    assert page.tree.topLevelItemCount() == 1
    page.filter.setText("")

    page.tree.setCurrentItem(page.tree.topLevelItem(0).child(0))
    labels = [e[0] for e in page._menu()]
    assert len(labels) == 3  # open account, unlock, end sessions

    fresh = acc_api.Account(
        "locked@example.org",
        "id1",
        {
            "zimbraAccountStatus": ["lockout"],
            "zimbraPasswordLockoutLockedTime": ["20261210115100Z"],
        },
    )
    monkeypatch.setattr(page, "client", lambda: object())
    monkeypatch.setattr(acc_api, "get_account", lambda _c, _name: fresh)
    monkeypatch.setattr(page, "load", lambda: None)
    page.dry_run.setChecked(True)
    page.unlock("locked@example.org")
    wait_idle(page)
    change, dry = confirmations[-1]
    locked = t("account.attr.zimbraPasswordLockoutLockedTime")
    assert dry is True and locked in "\n".join(change.lines)

    page.end_sessions("anna@example.org")
    wait_idle(page)
    change, dry = confirmations[-1]
    soap = t("logins.session.soap")
    assert dry is True and any(f"{soap} 11" in line for line in change.lines)
    assert f" - {t('plan.result.dry-run')}" in page.results.toPlainText()


def test_account_card_login_rows():
    from datetime import UTC, datetime, timedelta

    from diamante.modules.accounts.qt import login_rows
    from diamante.modules.logins.api import LoginInfo

    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    assert len(login_rows(None)) == 1
    info = LoginInfo(
        "a@example.org",
        status="lockout",
        lockout_enabled=True,
        max_failures=5,
        lockout_duration=timedelta(hours=1),
        failures=(now, now),
        locked_at=now - timedelta(minutes=5),
        password_changed=now - timedelta(days=100),
        password_max_age=90,
    )
    rows = dict(login_rows(info, now))
    values = " ".join(rows.values())
    assert "1 h" in values and "2" in rows.values()
    assert len(rows) == 6  # last login, changed, expires, policy, failures, lockout
    assert len(login_rows(LoginInfo("b@example.org", status="active"), now)) == 5


# --------------------------------------------------------------------------- domains
def test_domains_page(window_for, admin_profile):
    from diamante.modules.domains import api
    from diamante.modules.health.api import QuotaEntry

    profile = admin_profile.model_copy(
        update={"enabled_modules": ["domains", "finder", "accounts"]}
    )
    window = window_for(profile)
    page = page_of(window, "domains")
    assert page.quick_actions()
    # domains and classes of service open here, not in Find
    assert window.openers["domain"][0] == "domains"
    assert window.openers["cos"][0] == "domains"

    std = api.Cos("standard", "c-std", attrs={"zimbraPasswordMinLength": ["10"],
                                              "zimbraMailQuota": ["0"]})  # fmt: skip
    default = api.Cos("default", "c-def", default=True)
    org = api.Domain(
        "example.org",
        "d1",
        {
            "zimbraDomainStatus": ["active"],
            "zimbraDomainDefaultCOSId": ["c-std"],
            "zimbraDomainMaxAccounts": ["100"],
            "zimbraDomainCOSMaxAccounts": ["c-def:5"],
        },
    )
    net = api.Domain("example.net", "d2", {"zimbraDomainStatus": ["suspended"]})
    counts = {
        "example.org": api.DomainCounts("example.org", [api.CosCount("c-std", "standard", 99)]),
        "example.net": api.DomainCounts("example.net", error="permission denied"),
    }
    view = api.Overview([net, org], [default, std], counts)
    page.loaded(view)
    rows = {
        page.domain_tree.topLevelItem(i).text(0): page.domain_tree.topLevelItem(i)
        for i in range(page.domain_tree.topLevelItemCount())
    }
    assert "99/100" in rows["example.org"].text(2)
    assert t("dom.limit.crit") in rows["example.org"].text(2)  # words, not colour alone
    assert rows["example.net"].text(1) == t("dom.status.suspended")
    assert rows["example.net"].text(2) == t("dom.not_counted_short")
    assert page.cos_tree.topLevelItemCount() == 2
    page.filter.setText("net")
    assert page.domain_tree.topLevelItemCount() == 1
    page.filter.setText("")

    quota = [QuotaEntry("full@example.org", 96 * 1024**3, 100 * 1024**3)]
    single = api.Overview([org], [default, std], {"example.org": counts["example.org"]})
    page.domain_loaded((org, single, quota))
    assert page.domain_card.title.text() == "example.org"
    settings = [
        page.domain_settings.tree.topLevelItem(i).text(1)
        for i in range(page.domain_settings.tree.topLevelItemCount())
    ]
    assert "standard" in settings and "default: 5" in settings
    by_cos = [page.by_cos.topLevelItem(i).text(0) for i in range(page.by_cos.topLevelItemCount())]
    assert by_cos == [t("dom.all_cos"), "standard", "default"]
    assert t("dom.limit.crit") in page.quota.topLevelItem(0).text(3)
    page.domain_loaded((org, single, "service.UNKNOWN_DOCUMENT: no quota"))
    assert "no quota" in page.quota_note.text() and page.quota.topLevelItemCount() == 0

    page.cos_loaded((std, view, {}))
    assert page.tabs.currentIndex() == 1
    usage = [page.usage.topLevelItem(i).text(0) for i in range(page.usage.topLevelItemCount())]
    assert usage == ["example.org", "example.net"]  # counted, then not counted
    policies = [
        page.policies.tree.topLevelItem(i).text(1)
        for i in range(page.policies.tree.topLevelItemCount())
    ]
    assert "10" in policies and any("26.9" in p for p in policies)
    members = [
        api.Member("anna@example.org", "example.org", "Anna", "active", False),
        api.Member("bob@example.org", "example.org", "", "locked", True),
    ]
    page.members_listed((members, True))
    page.close_cos()
    assert page.cos is None and page.cos_card.title.text() == ""
    assert page.members.topLevelItemCount() == 0 and page.usage.topLevelItemCount() == 0
    page.close_domain()
    assert page.domain is None and page.domain_card.title.text() == ""
    assert page.by_cos.topLevelItemCount() == 0 and page.domain_card.close_btn.isHidden()
    page.cos_loaded((std, view, {}))
    page.members_listed((members, True))
    assert page.members.topLevelItem(1).text(2) == t("dom.via_default")
    assert t("dom.truncated", count=2) in page.status.text()


# --------------------------------------------------------------------------- closing and clearing
def test_mailbox_close(window_for, admin_profile, monkeypatch):
    from diamante.modules.mailbox import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["mailbox"]}))
    page = page_of(window, "mailbox")
    assert not page.close_btn.isEnabled()  # nothing open
    closed = []

    class Session:
        def close(self):
            closed.append(True)

    page.account_entry.setText("u@example.org")
    page.account = "u@example.org"
    page.session = Session()
    page.show_folders([api.Folder("2", "Inbox", "/Inbox", parent="1", view="message", count=1)])
    page.loaded(([api.MessageSummary("257", subject="Hello")], False))
    assert page.close_btn.isEnabled()
    page.close_mailbox()
    assert closed == [True] and page.session is None and page.account == ""
    assert page.folder_tree.topLevelItemCount() == 0 and page.tree.topLevelItemCount() == 0
    assert page.account_entry.text() == "" and not page.search_btn.isEnabled()
    assert not page.close_btn.isEnabled() and page.status.kind == "info"
    assert "u@example.org" in window.log_box.toPlainText()  # activity log says it ended
    page.close_mailbox()  # nothing open: no error
    page.session = Session()
    page.shutdown()  # window closing: the delegated session ends too
    assert closed == [True, True] and page.session is None


def test_cards_close(window_for, admin_profile):
    from diamante.modules.accounts import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts", "lists"]}))
    page = page_of(window, "accounts")
    assert page.card.close_btn is not None and page.card.close_btn.isHidden()
    account = api.Account("u@example.org", "id1", {"zimbraAccountStatus": ["active"]})
    page.loaded((account, [api.Membership("l@example.org", "d1", "", False)], []))
    assert not page.card.close_btn.isHidden()
    page.card.close_btn.click()
    assert page.account is None and page.name.text() == "" and page.card.title.text() == ""
    assert page.card.badge_texts() == [] and page.list_tree.topLevelItemCount() == 0
    assert page.card.close_btn.isHidden() and not page.reload_btn.isEnabled()
    assert page.card.close_btn.accessibleName()

    lists = page_of(window, "lists")
    lists.loaded(_a_list())
    lists.close_card()
    assert lists.dl is None and lists.name.text() == ""
    assert lists.member_tree.topLevelItemCount() == 0


def test_home_lists_remove_and_clear(window_for, admin_profile):
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    window.remember("account", "a@example.org")
    window.remember("account", "b@example.org")
    window.toggle_favourite("account", "a@example.org")
    assert window.home.clear_recent_btn.isEnabled()
    item = next(i for i in window.recents.recent() if i.name == "b@example.org")
    window.remove_from_list(window.recent_list, item)
    assert [i.name for i in window.recents.recent()] == ["a@example.org"]
    fav = window.recents.favourites()[0]
    window.remove_from_list(window.fav_list, fav)
    assert window.recents.favourites() == [] and window.recents.recent()  # recent kept
    window.recent_list.setCurrentRow(0)
    window._remove_current(window.recent_list)  # the Delete key
    assert window.recents.recent() == [] and not window.home.clear_recent_btn.isEnabled()
    assert window.recent_list.item(0).text() == t("qt.empty_list")
    window._remove_current(window.recent_list)  # placeholder row: nothing happens
    window.log_line("something happened")
    assert "something" in window.log_box.toPlainText()
    window.home.clear_log_btn.click()
    assert window.log_box.toPlainText() == "" and window._log == []


# --------------------------------------------------------------------------- role (M19)
def test_role_badge_and_global_only_pages(window_for, admin_profile):
    from diamante.core.role import Role, RoleReport, TargetRights

    profile = admin_profile.model_copy(update={"enabled_modules": ["health", "queue", "finder"]})
    window = window_for(profile)
    assert t("role.unknown") in " ".join(window.badge_texts())  # not verified yet
    assert window.pages["health"].property("global_only") is None
    found = RoleReport(
        ok=True,
        role=Role.DELEGATED,
        account=profile.username,
        rights_known=True,
        targets=(TargetRights(type="account", domains=("sales.example.org",), rights=3),),
    )
    window.apply_role(profile.id, found)
    assert window.current.detected_role == "delegated"
    assert window.current.role_domains == ["sales.example.org"]
    assert ProfileStore().get(profile.id).detected_role == "delegated"  # saved
    assert t("role.delegated") in " ".join(window.badge_texts())
    for page_id in ("health", "queue"):  # rebuilt: the reason instead of the page
        assert window.pages[page_id].property("global_only") is True
    assert window.pages["finder"].property("global_only") is None
    assert not window.home.available()
    assert any(t("role.detected", role="").strip() in line for _when, line in window._log)

    user = RoleReport(ok=True, role=Role.USER, account=profile.username)
    window.apply_role(profile.id, user)
    assert not window.current.use_admin and "health" not in window.pages
    failed = RoleReport(ok=False, account=profile.username, message="x", error_kind="network")
    window.apply_role(profile.id, failed)  # nothing changes, a line in the activity log
    assert window.current.detected_role == "user"
    assert t("role.detect_failed", detail="").strip() in window._log[-1][1]


def test_profile_form_shows_the_detected_role(qapp, admin_profile):
    from diamante.core.role import Role, RoleReport
    from diamante.qt.profile_editor import ProfileForm

    form = ProfileForm(None, admin_profile)
    assert form.role_label.text() == t("role.unknown") and form.use_admin
    form.set_role(RoleReport(ok=True, role=Role.USER, account=admin_profile.username))
    assert form.role_label.text().startswith(t("role.user"))
    built = form.build_profile()
    assert built.detected_role == "user" and not built.use_admin and built.role_checked_at
    form.set_role(RoleReport(ok=False, account="x"))  # a failed detection changes nothing
    assert form.build_profile().detected_role == "user"


def test_role_detected_in_the_background(window_for, admin_profile, monkeypatch):
    from diamante.core import secrets
    from diamante.core.role import Role, RoleReport
    from diamante.qt import app as app_module

    window = window_for(admin_profile)
    window.detect_role()  # no password saved: nothing to try
    calls = []

    def fake(profile, provider):
        calls.append(provider())
        return RoleReport(ok=True, role=Role.GLOBAL, account=profile.username)

    monkeypatch.setattr(app_module, "detect_role", fake)
    secrets.set_password(admin_profile.id, "pw-for-test")
    window.select_profile(admin_profile.id)  # a switch detects the role again
    deadline = time.monotonic() + 5
    while window.current.detected_role is None:
        assert time.monotonic() < deadline, "role not applied"
        QApplication.processEvents()
        time.sleep(0.01)
    assert calls == ["pw-for-test"] and window.current.detected_role == "global"
    assert t("role.global") in " ".join(window.badge_texts())


# --------------------------------------------------------------------------- M19 reverse
def test_reverse_page(window_for, admin_profile, monkeypatch):
    from diamante.core import secrets
    from diamante.modules.reverse import qt as reverse_qt
    from diamante.modules.reverse.api import Link, Person, Result

    window = window_for(
        admin_profile.model_copy(update={"enabled_modules": ["accounts", "lists", "reverse"]})
    )
    page = page_of(window, "reverse")
    page.run()  # nothing entered
    assert page.status.kind == "warning" and not page.busy
    me = Person("alice@example.org", ["a@example.org"], {"staff@example.org": ""})
    links = [
        Link("access", "grant", "bob@example.org", "sendAs", obj_type="account"),
        Link("access", "share", "bob@example.org", "r", via="staff@example.org", where="/Cal"),
        Link("send", "send", "carol@example.org", "sendAs", deny=True, obj_type="account"),
        Link("forward", "forward-hidden", "room@example.org", "alice@example.org"),
        Link("appear", "member", "staff@example.org", obj_type="dl"),
    ]
    seen = []

    def fake(client, name, searches, *, all_domains, control, walk_shares):
        seen.append((name, searches, all_domains, walk_shares))
        control.step(0, 3, "bob@example.org")
        return Result(me, links, mailboxes_walked=1, stopped=True, walked=True)

    monkeypatch.setattr(reverse_qt, "reverse", fake)
    monkeypatch.setattr(reverse_qt.SoapClient, "login", lambda self: None)
    secrets.set_password(admin_profile.id, "pw-for-test")
    page.name.setText("alice@example.org")
    page.all_domains.setChecked(True)
    page.run()
    wait_idle(page)
    assert seen == [("alice@example.org", reverse_qt.SEARCHES, True, True)]
    assert not page.stop_btn.isEnabled() and not page.timer.isActive()
    assert page.status.kind == "warning"  # stopped: partial, said in words below
    assert t("rev.stopped") in page.view.note.text()
    assert page.view.tabs.tabText(0) == f"{t('rev.tab.access')} (2)"
    assert page.view.tabs.tabText(3) == f"{t('rev.tab.appear')} (1)"
    send = page.view.trees["send"].topLevelItem(0).child(0)
    assert send.text(1).endswith(t("who.denied", right="").strip())  # deny in words
    # right-click: open the card of the right kind, run again on a person
    access = page.view.trees["access"]
    grant = access.topLevelItem(0).child(0)
    access.clearSelection()
    grant.setSelected(True)
    labels = [label for label, _slot, changes in page.view.menu(access) if not changes]
    assert labels == [
        t("rev.open", kind=t("qt.kind.account")),
        t("rev.lookup_this"),
    ]
    appear = page.view.trees["appear"]
    appear.topLevelItem(0).child(0).setSelected(True)
    assert [x[0] for x in page.view.menu(appear)] == [t("rev.open", kind=t("qt.kind.dl"))]
    page.view.filter.setText("/cal")
    assert page.view.tabs.tabText(0) == f"{t('rev.tab.access')} (1)"
    page.shutdown()  # nothing running: no error


def test_account_person_card(window_for, admin_profile, monkeypatch):
    """M19 person card: the other side, shares on request, open mailbox, sessions."""
    from diamante.modules.accounts import api
    from diamante.modules.accounts import qt as accounts_qt
    from diamante.modules.logins.api import Session, Sessions
    from diamante.modules.reverse.api import Link, Person, Result

    window = window_for(
        admin_profile.model_copy(update={"enabled_modules": ["accounts", "mailbox", "reverse"]})
    )
    page = page_of(window, "accounts")
    page.find_shares()  # nothing loaded
    assert page.status.kind == "warning"
    account = api.Account("u@example.org", "id1", {"zimbraAccountStatus": ["active"]})
    me = Person("u@example.org", [], {"staff@example.org": ""})
    other = Result(
        me,
        [
            Link("access", "grant", "boss@example.org", "sendAs", obj_type="account"),
            Link("send", "send", "boss@example.org", "sendAs", obj_type="account"),
            Link("appear", "member", "staff@example.org", obj_type="dl"),
        ],
    )
    page.loaded((account, [], [], [], "", [], "", None, other, ""))
    tab = page.card.tabs.tabText(page.reverse_index)
    assert tab == f"{t('account.tab.reverse')} (3)"
    assert t("rev.not_walked") in page.reverse.note.text()

    seen = []

    def fake_shares(client, result, *, all_domains, control):
        seen.append((result is other, all_domains))
        control.step(0, 1, "boss@example.org")
        share = Link("access", "share", "boss@example.org", "r", where="/Calendar")
        return Result(me, [*result.links, share], mailboxes_walked=1, walked=True)

    monkeypatch.setattr(accounts_qt, "add_shares", fake_shares)
    monkeypatch.setattr(page, "client", lambda: None)
    page.shares_all.setChecked(True)
    page.find_shares()
    wait_idle(page)
    assert seen == [(True, True)]
    assert page.status.kind == "ok" and not page.shares_stop.isEnabled()
    assert page.reverse.tabs.tabText(0) == f"{t('rev.tab.access')} (2)"
    assert t("rev.walked", count=1, scope="example.org") in page.reverse.note.text()

    created = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    sessions = Sessions(
        [
            Session("soap", "u@example.org", "id1", "s1", created, created),
            Session("imap", "other@example.org", "id2", "s2", created, created),
        ],
        errors={"admin": "denied"},
    )
    monkeypatch.setattr(accounts_qt, "all_sessions", lambda client: sessions)
    page.load_sessions()
    wait_idle(page)
    tree = page.state.tree
    values = [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]
    assert t("logins.session.soap") in values and t("logins.session.imap") not in values
    assert page.status.kind == "ok"
    monkeypatch.setattr(window, "is_delegated", lambda: True)
    page.load_sessions()
    assert page.status.kind == "info"  # global admins only, said in words

    page.open_mailbox()
    assert window.pages["mailbox"].account_entry.text() == "u@example.org"

    page.close_card()
    assert page.reverse.result is None
    assert page.card.tabs.tabText(page.reverse_index) == t("account.tab.reverse")


def test_domains_page_seats_by_size(window_for, admin_profile):
    from tests.test_domains import seats_view

    profile = admin_profile.model_copy(update={"enabled_modules": ["domains"]})
    page = page_of(window_for(profile), "domains")
    view = seats_view()
    page.domain_loaded((view.domains[0], view, []))
    rows = {
        page.by_cos.topLevelItem(i).text(0): [page.by_cos.topLevelItem(i).text(c) for c in range(6)]
        for i in range(page.by_cos.topLevelItemCount())
    }
    assert rows["mail-25gb"][1:5] == ["25.00 GB", "3", "1", t("dom.seats.over", n=2)]
    assert t("dom.limit.over") in rows["mail-25gb"][5]  # words, not colour alone
    assert rows["mail-6gb"][1:5] == ["6.00 GB", "12", "20", "8"]
    from diamante.modules.health.api import QuotaEntry

    page.domain_loaded((view.domains[0], view, [QuotaEntry("big@example.org", 5 * 1024**3, 0)]))
    assert page.quota_note.text() == t("dom.quota_largest")  # no limit: largest by space
    assert page.quota.isColumnHidden(2) and page.quota.isColumnHidden(3)
    page.domain_loaded((view.domains[0], view, [QuotaEntry("a@example.org", 5, 10)]))
    assert not page.quota.isColumnHidden(2) and page.quota_note.text() == t("dom.quota_note")
    page.cos_loaded((view.cos_by_id("c-25"), view, {}))
    assert "25.00 GB" in page.cos_card.subtitle.text()
    usage = [page.usage.topLevelItem(0).text(c) for c in range(4)]
    assert usage == ["example.org", "3", "1", t("dom.seats.over", n=2)]


# --------------------------------------------------------------------------- shell
def test_primary_bar_sections_and_breadcrumb(window_for, admin_profile):
    from diamante.qt.app import BREADCRUMB_SEP, ROLE_GROUP

    window = window_for(
        admin_profile.model_copy(update={"enabled_modules": ["health", "accounts", "lists"]})
    )
    assert set(window.rail_buttons) == {"home", "monitoring", "users"}
    assert window.rail_buttons["home"].isChecked() and window.sidebar.isHidden()
    window.rail_buttons["users"].click()
    assert window.current_page() == "accounts" and window.rail_buttons["users"].isChecked()
    assert not window.sidebar.isHidden()
    shown = [
        window.sidebar.topLevelItem(i).data(0, ROLE_GROUP)
        for i in range(window.sidebar.topLevelItemCount())
        if not window.sidebar.topLevelItem(i).isHidden()
    ]
    assert shown == ["users"]  # the secondary bar lists only this section's pages
    assert window.breadcrumb.text() == BREADCRUMB_SEP.join(
        [t("qt.group.users"), window.page_title("accounts")]
    )
    window.show_page("lists")
    window.rail_buttons["monitoring"].click()
    window.rail_buttons["users"].click()
    assert window.current_page() == "lists"  # the page last opened in the section
    labels = [a.text() for a in window.new_menu.actions()]
    assert labels == [t("qt.new.accounts"), t("qt.new.lists")]
    assert window.rail_buttons["users"].accessibleName() == t("qt.group.users")


def test_account_general_form(window_for, admin_profile):
    from diamante.modules.accounts import api, plans

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    account = api.Account(
        "u@example.org",
        "id1",
        {"givenName": ["Ugo"], "sn": ["Bassi"], "zimbraCOSId": ["c1"], "zimbraMailHost": ["m"]},
    )
    cos = [api.Cos("c1", "default"), api.Cos("c2", "staff")]
    page.loaded((account, [], cos))
    tab = page.general_tab
    assert tab.fields["givenName"].text() == "Ugo" and tab.cos.currentText() == "default"
    assert tab.cos.itemData(0) == ""  # the domain's default comes first
    assert not tab.hidden.isChecked()
    shown = [
        tab.info.tree.topLevelItem(i).text(0) for i in range(tab.info.tree.topLevelItemCount())
    ]
    assert t("account.attr.zimbraMailHost") in shown  # read-only rows below the form
    assert t("account.attr.givenName") not in shown  # edited above, not repeated
    # nothing changed: nothing to do (no FALSE written for "hidden")
    assert plans.plan_modify(account, tab.collect()).steps == []
    tab.fields["sn"].setText("Bassini")
    tab.cos.setCurrentIndex(tab.cos.findData("c2"))
    tab.hidden.setChecked(True)
    plan = plans.plan_modify(account, tab.collect(), {c.id: c.name for c in cos})
    attrs = plan.steps[0].change.details["attrs"]
    assert attrs == {"sn": "Bassini", "zimbraCOSId": "c2", "zimbraHideInGal": "TRUE"}
    lines = "\n".join(plan.steps[0].change.lines)
    assert "default → staff" in lines and "c2" not in lines  # names, not ids


def test_account_rename_and_delete_ask_first(window_for, admin_profile, monkeypatch):
    from diamante.modules.accounts import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    built = []
    monkeypatch.setattr(page.runner, "build", lambda build, **kw: built.append(build(None)))
    page.loaded((api.Account("u@example.org", "id1", {}), [], []))
    monkeypatch.setattr(page, "ask_text", lambda *a: "someone.else@example.org")
    page.delete()  # the typed address must match
    assert not built and page.status.kind == "warning"
    monkeypatch.setattr(page, "ask_text", lambda *a: "U@example.org")
    page.delete()
    assert built[-1].steps[0].change.action == "account.delete"
    monkeypatch.setattr(page, "ask_text", lambda *a: None)  # cancelled
    page.rename()
    assert len(built) == 1
    monkeypatch.setattr(page, "ask_text", lambda *a: "v@example.org")
    page.rename()
    assert built[-1].steps[0].change.action == "account.rename"


def test_domain_and_cos_forms_send_only_changes(qapp):
    from diamante.modules.domains import api
    from diamante.modules.domains.forms import CosForm, DomainForm

    cos = [api.Cos("default", "c1"), api.Cos("staff", "c2")]
    form = DomainForm(QWidget())
    domain = api.Domain(
        "example.org",
        "d1",
        {"zimbraDomainStatus": ["active"], "zimbraDomainCOSMaxAccounts": ["c1:5"]},
    )
    form.show_domain(domain, cos)
    assert form.changed() == {}  # shown as it is: nothing to send
    form.cos_spins["c2"].setValue(3)
    form.default_cos.setCurrentIndex(form.default_cos.findData("c2"))
    assert form.changed() == {
        "zimbraDomainDefaultCOSId": ["c2"],
        "zimbraDomainCOSMaxAccounts": ["c1:5", "c2:3"],
    }
    form.show_domain(domain, cos)
    busy = form.fields["carbonioPublicFreeBusyAllowed"][0]
    assert busy.currentData() == ""  # not set: the global configuration's value
    busy.setCurrentIndex(busy.findData("FALSE"))
    assert form.changed() == {"carbonioPublicFreeBusyAllowed": ["FALSE"]}
    pol = CosForm(QWidget())
    pol.show_cos(
        api.Cos("default", "c1", attrs={"zimbraMailTrashLifetime": ["30d"]}), {"s1": "mbox1"}
    )
    assert pol.changed() == {}
    trash = pol.fields["zimbraMailTrashLifetime"][0]
    assert trash.number.value() == 30 and trash.unit.currentData() == "d"
    trash.unit.setCurrentIndex(trash.unit.findData("h"))
    pol.pool.item(0).setCheckState(Qt.CheckState.Checked)
    assert pol.changed() == {"zimbraMailTrashLifetime": ["30h"], "zimbraMailHostPool": ["s1"]}


def test_date_setting_editor(qapp):
    from diamante.core.attrcat import Attr
    from diamante.qt.attrtree import editor_for

    editor = editor_for(Attr("carbonioOtpGracePeriodEndingTime", "security", "gentime", "feat"))
    editor.put([])
    assert editor.get() == []  # no date: nothing is sent
    editor.put(["20270115120000Z"])
    assert editor.get() == ["20270115120000Z"]  # shown in local time, sent in UTC
    editor.widget.use.setChecked(False)
    assert editor.get() == []


def test_account_features_tab(window_for, admin_profile, monkeypatch):
    from diamante.modules.accounts import api, features

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    built = []
    monkeypatch.setattr(page.runner, "build", lambda build, **kw: built.append(build(None)))
    read = []
    values = features.Values(
        effective={
            "zimbraFeatureCalendarEnabled": ["TRUE"],
            "zimbraPrefLocale": ["it"],
            "zimbraPrefGroupMailBy": ["conversation"],
        },
        own={"zimbraPrefLocale": ["it"]},
    )

    def start(work, done, **_kw):
        read.append(work)
        done(values)
        return True

    monkeypatch.setattr(page, "start", start)
    page.loaded((api.Account("u@example.org", "id1", {}), [], []))
    assert not read  # read only when the tab is opened
    page.card.tabs.setCurrentIndex(page.features_index)
    assert len(read) == 1 and page.features_of == "u@example.org"
    tab = page.features
    cal = tab.items["zimbraFeatureCalendarEnabled"]
    assert cal.text(2) == t("account.features.from.cos")
    assert tab.items["zimbraPrefLocale"].text(2) == t("account.features.from.account")
    group = tab.editors["zimbraPrefGroupMailBy"].widget
    assert group.currentText() == t("feat.v.conversation")  # values in words
    assert tab.changed() == {}
    page.save_features()
    assert built[-1].steps == []  # nothing changed, nothing sent
    tab.editors["zimbraFeatureCalendarEnabled"].widget.setChecked(False)
    tab.set_inherit("zimbraPrefLocale")
    assert tab.items["zimbraPrefLocale"].text(2) == t("account.features.from.will_inherit")
    page.save_features()
    attrs = built[-1].steps[0].change.details["attrs"]
    assert attrs == {"zimbraFeatureCalendarEnabled": ["FALSE"], "zimbraPrefLocale": []}
    lines = "\n".join(built[-1].steps[0].change.lines)
    assert t("feat.zimbraFeatureCalendarEnabled") in lines
    tab.filter.setText("calendar")  # finds by attribute name too
    assert not cal.isHidden() and tab.items["zimbraPrefLocale"].isHidden()
    tab.filter.clear()
    tab.only_own.setChecked(True)
    assert cal.isHidden() and not tab.items["zimbraPrefLocale"].isHidden()


def test_unified_quota_tab(window_for, admin_profile, monkeypatch):
    from diamante.core.errors import TransportError
    from diamante.modules.accounts import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    monkeypatch.setattr(page, "client", lambda: None)
    asked = []

    def reader(_client, object_id):
        asked.append(object_id)
        if object_id == "id2":
            raise TransportError("HTTP 404")
        return [(t("uquota.limit"), "5")]

    tab = page.uquota
    tab.reader = reader
    page.loaded((api.Account("u@example.org", "id1", {}), [], []))
    QApplication.processEvents()
    assert not asked  # read only when the tab is opened
    page.card.tabs.setCurrentWidget(tab)
    wait_idle(page)
    assert asked == ["id1"] and tab.tree.topLevelItem(0).text(1) == "5"
    assert tab.problem.isHidden()
    page.loaded((api.Account("v@example.org", "id2", {}), [], []))
    QApplication.processEvents()
    wait_idle(page)
    assert asked == ["id1", "id2"] and tab.tree.topLevelItemCount() == 0
    assert "HTTP 404" in tab.problem.text() and not tab.problem.isHidden()
    page.close_card()
    assert tab.problem.isHidden() and tab.wanted == ""


def test_servers_page(window_for, admin_profile, monkeypatch):
    from diamante.core.attrcat import Values
    from diamante.modules.servers import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["servers"]}))
    page = page_of(window, "servers")
    built = []
    monkeypatch.setattr(page.runner, "build", lambda build, **kw: built.append(build(None)))
    reads = {
        "": Values({"zimbraSpamKillPercent": ["75"]}, {"zimbraSpamKillPercent": ["75"]}),
        "s1": Values(
            {"zimbraImapBindPort": ["143"], "zimbraMtaRelayHost": ["relay.example.org"]},
            {"zimbraMtaRelayHost": ["relay.example.org"]},
        ),
    }
    opened = []

    def start(work, done, **_kw):
        if not page.servers:
            done([api.Server("s1", "mail.example.org")])
        else:
            key = opened[-1] if opened else ""
            done(reads[key])
        return True

    monkeypatch.setattr(page, "start", start)
    real_open = page.open
    monkeypatch.setattr(page, "open", lambda key: (opened.append(str(key or "")), real_open(key)))
    page.load()
    assert page.list.topLevelItemCount() == 2 and page.heading.text() == t("srv.global")
    tree = page.settings
    assert tree.items["zimbraSpamKillPercent"].text(2) == t("srv.from.global.own")
    assert tree.items["zimbraServiceHostname"].isHidden()  # server only
    page.list.setCurrentItem(page.list.topLevelItem(1))
    assert page.heading.text() == "mail.example.org"
    assert not tree.items["zimbraServiceHostname"].isHidden()
    assert tree.items["zimbraImapBindPort"].text(2) == t("srv.from.server.global")
    assert tree.items["zimbraMtaRelayHost"].text(2) == t("srv.from.server.own")
    page.save()
    assert built[-1].steps == []
    tree.editors["zimbraImapBindPort"].widget.setValue(1143)
    tree.set_inherit("zimbraMtaRelayHost")
    page.save()
    attrs = built[-1].steps[0].change.details["attrs"]
    assert attrs == {"zimbraImapBindPort": ["1143"], "zimbraMtaRelayHost": []}
    assert built[-1].steps[0].change.action == "server.modify"


def test_object_browser_lists_and_opens(window_for, admin_profile, monkeypatch):
    from diamante.modules.finder.api import DirEntry

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts", "lists"]}))
    page = page_of(window, "accounts")
    found = [
        DirEntry("account", "b@example.org", "2", "Bea", "locked"),
        DirEntry("account", "a@example.org", "1", "Ada", "active"),
    ]
    monkeypatch.setattr(page, "start", lambda work, done, **kw: (done(found), True)[1])
    opened = []
    monkeypatch.setattr(page, "load", lambda name=None: opened.append(name))
    page.browser.on_open = lambda name: page.load(name)
    page.browser.list_objects()
    tree = page.browser.tree
    assert tree.topLevelItemCount() == 2
    assert tree.topLevelItem(1).text(1) == t("account.state.locked")  # status in words
    page.browser._open(tree.topLevelItem(0))
    assert opened == ["a@example.org"]  # sorted by address
    page.browser.select("B@example.org")
    assert tree.currentItem().text(0) == "b@example.org"
    lists = page_of(window, "lists")
    assert lists.browser.kind == "dl"


def test_unsaved_changes_are_not_lost_silently(window_for, admin_profile, monkeypatch):
    from diamante.core.attrcat import Values
    from diamante.modules.servers import api

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["servers"]}))
    page = page_of(window, "servers")
    reads = []

    def start(work, done, **_kw):
        if not page.servers:
            done([api.Server("s1", "mail.example.org")])
        else:
            reads.append(1)
            done(Values({}, {}))
        return True

    monkeypatch.setattr(page, "start", start)
    page.load()
    assert page.shown_key == "" and len(reads) == 1
    page.settings.editors["zimbraSpamKillPercent"].widget.setValue(80)
    asked = []
    monkeypatch.setattr(page, "ask_discard", lambda: asked.append(1) or False)
    page.list.setCurrentItem(page.list.topLevelItem(1))  # another object: asked first
    assert asked and page.shown_key == "" and len(reads) == 1
    assert page.list.currentItem() is page.list.topLevelItem(0)  # back on what is shown
    page.open("")  # the same object again (e.g. after saving): no question
    assert len(asked) == 1 and len(reads) == 2
    page.settings.editors["zimbraSpamKillPercent"].widget.setValue(70)
    monkeypatch.setattr(page, "ask_discard", lambda: True)
    page.open("s1")
    assert page.shown_key == "s1"


def test_double_click_runs_the_first_read_only_menu_entry(qapp):
    from PySide6.QtWidgets import QTreeWidgetItem

    from diamante.qt.page import make_tree, set_tree_menu

    ran = []
    tree = make_tree(["x"])
    assert tree.empty_text == t("qt.table_empty")  # an empty table says what to do
    set_tree_menu(
        tree,
        lambda: [
            ("write", lambda: ran.append("write"), True),
            ("open", lambda: ran.append("open"), False),
        ],
    )
    item = QTreeWidgetItem(["a"])
    tree.addTopLevelItem(item)
    tree.itemActivated.emit(item, 0)
    assert ran == ["open"]  # never an entry that changes something
    own = make_tree(["x"])
    set_tree_menu(own, lambda: [("open", lambda: ran.append("menu"), False)])
    own.itemActivated.connect(lambda *_a: ran.append("own"))
    other = QTreeWidgetItem(["b"])
    own.addTopLevelItem(other)
    own.itemActivated.emit(other, 0)
    assert ran == ["open", "own"]  # the page's own action wins


def test_every_control_of_every_page_has_a_name_and_takes_the_keyboard(window_for, admin_profile):
    """Screen readers and keyboard users: every control a page shows has a name (its
    own, its text or a label pointing to it) and can take the keyboard focus. Qt's
    own parts (headers, combo pop-ups, clear buttons, tab scroll arrows) are left out."""
    from PySide6.QtWidgets import (
        QAbstractButton,
        QAbstractItemView,
        QAbstractSpinBox,
        QComboBox,
        QHeaderView,
        QLabel,
        QLineEdit,
        QPlainTextEdit,
        QTabBar,
        QTextEdit,
    )

    from diamante.modules import load_builtin_modules

    controls = (
        QAbstractButton,
        QLineEdit,
        QComboBox,
        QAbstractSpinBox,
        QAbstractItemView,
        QTextEdit,
        QPlainTextEdit,
    )
    ids = [m.id for m in load_builtin_modules()]
    assert len(ids) > 15
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ids}))

    def qt_part(widget) -> bool:
        if isinstance(widget, QHeaderView) or isinstance(widget.parent(), (QTabBar, QComboBox)):
            return True
        if isinstance(widget, QAbstractButton) and isinstance(widget.parent(), QLineEdit):
            return True  # the clear button: Esc / select-all + Delete do the same
        node = widget
        while node is not None:
            if isinstance(node.parent(), (QAbstractSpinBox, QComboBox)):
                return True
            node = node.parent()
        return False

    problems = []
    for module_id in ids:
        page = page_of(window, module_id)
        buddies = {id(label.buddy()) for label in page.findChildren(QLabel) if label.buddy()}
        for widget in page.findChildren(QWidget):
            if not isinstance(widget, controls) or qt_part(widget):
                continue
            if widget.objectName().startswith("qt_"):  # Qt's own (e.g. table corner)
                continue
            named = (
                bool(widget.accessibleName())
                or (isinstance(widget, QAbstractButton) and bool(widget.text().strip()))
                or id(widget) in buddies
            )
            focus = widget.focusPolicy() != Qt.FocusPolicy.NoFocus
            if not (named and focus):
                problems.append(f"{module_id}: {type(widget).__name__} {widget.objectName()}")
    assert not problems, problems


def test_text_size_grows_and_is_kept(window_for, admin_profile, qapp):
    from diamante.core.settings import load_settings
    from diamante.qt import theme

    window = window_for(admin_profile)
    window.text_size(0)
    normal = qapp.font().pointSizeF()
    window.text_size(1)
    window.text_size(1)
    assert qapp.font().pointSizeF() == pytest.approx(normal * 1.2)
    assert load_settings().text_scale == 120
    title = next(
        w for w in qapp.allWidgets() if w.property("role") == "title" and w.window() is window
    )
    assert title.font().pointSizeF() == pytest.approx(theme.ROLE_POINTS["title"] * 1.2)
    window.settings.text_scale = 190
    window.text_size(1)
    window.text_size(1)
    assert load_settings().text_scale == 200  # at most twice the size (WCAG 1.4.4)
    window.text_size(0)
    assert qapp.font().pointSizeF() == pytest.approx(normal)
    assert theme.CURRENT["scale"] == 100


def test_failures_say_what_to_do():
    from diamante.core import errors
    from diamante.qt.page import error_hint

    assert error_hint(errors.RequestTimeout("x")) == t("qt.hint.timeout")
    assert error_hint(errors.TlsError("x")) == t("qt.hint.tls")
    assert error_hint(errors.TransportError("x")) == t("qt.hint.network")
    assert error_hint(errors.PermissionDenied("c", "r")) == t("qt.hint.rights")
    assert error_hint(ValueError("x")) == ""


def test_every_dialog_follows_the_same_hierarchy(window_for, admin_profile, monkeypatch):
    """Every dialog class derives from qt.dialogs.Dialog: it belongs to the window
    it was opened from, is modal to that window only, and question boxes speak the
    interface language with the safe answer as default and Esc."""
    import importlib
    import inspect
    import pkgutil

    from PySide6.QtWidgets import QDialog

    import diamante
    from diamante.qt import dialogs

    found = []
    for info in pkgutil.walk_packages(diamante.__path__, "diamante."):
        if not info.name.endswith(("qt", "confirm", "about", "palette", "profile_editor")):
            continue
        module = importlib.import_module(info.name)
        for _name, cls in inspect.getmembers(module, inspect.isclass):
            if issubclass(cls, QDialog) and cls.__module__ == module.__name__:
                found.append(cls)
                assert issubclass(cls, dialogs.Dialog), cls
    assert len(found) >= 10

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    dialog = dialogs.Dialog(page.name)  # opened from a control deep in the page
    assert dialog.parentWidget() is window  # belongs to the window, not to the control
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    child = dialogs.Dialog(dialog)
    assert child.parentWidget() is dialog  # a dialog opened from a dialog

    seen = {}

    def fake_run(box):
        seen["buttons"] = [b.text() for b in box.buttons()]
        seen["default"] = box.defaultButton().text()
        seen["escape"] = box.escapeButton().text()
        seen["parent"] = box.parentWidget()
        return 0

    monkeypatch.setattr(dialogs, "_run", fake_run)
    assert not dialogs.ask(page, "Titolo", "Testo", "Elimina")
    assert set(seen["buttons"]) == {"Elimina", t("dialog.cancel")}
    assert seen["default"] == seen["escape"] == t("dialog.cancel")  # the safe answer
    assert seen["parent"] is window


def test_domain_and_cos_all_settings_tabs(window_for, admin_profile, monkeypatch):
    from diamante.core.attrcat import Values
    from diamante.modules.domains import api, plans

    profile = admin_profile.model_copy(update={"enabled_modules": ["domains"]})
    page = page_of(window_for(profile), "domains")
    cos = api.Cos("standard", "c-std", attrs={"zimbraPasswordMinUpperCaseChars": ["1"]})
    org = api.Domain("example.org", "d1", {"zimbraAuthMech": ["ldap"]})
    view = api.Overview([org], [cos], {"example.org": api.DomainCounts("example.org")})
    values = Values(
        effective={"zimbraAuthMech": ["ldap"], "zimbraPublicSharingEnabled": ["TRUE"]},
        own=dict(org.attrs),
    )
    page.loaded(view)
    page.domain_loaded((org, view, [], values))
    tree = page.domain_all
    assert tree.items["zimbraAuthMech"].text(0) == t("dmn.zimbraAuthMech")
    assert tree.items["zimbraAuthMech"].text(2) == t("dom.all.domain.own")
    assert tree.items["zimbraPublicSharingEnabled"].text(2) == t("dom.all.domain.global")
    assert tree.changed() == {}
    tree.editors["zimbraPublicSharingEnabled"].put(["FALSE"])
    tree.set_inherit("zimbraAuthMech")
    built = []
    monkeypatch.setattr(page.runner, "build", lambda make, **_k: built.append(make(None)))
    page.save_domain_all()
    lines = "\n".join(built[0].steps[0].change.lines)
    assert t("dmn.zimbraPublicSharingEnabled") in lines and t("dmn.zimbraAuthMech") in lines

    page.cos_loaded((cos, view, {}))
    spin = page.cos_all.editors["zimbraPasswordMinUpperCaseChars"]
    assert spin.get() == ["1"] and page.cos_all.changed() == {}
    spin.put(["2"])
    page.save_cos_all()
    assert isinstance(built[1], plans.Plan) and len(built[1].steps) == 1
    page.close_cos()
    assert page.cos_all.changed() == {}


def test_settings_tree_many_values_and_long_text(qapp, monkeypatch):
    from diamante.core.attrcat import Attr
    from diamante.qt import attrtree

    many = attrtree.editor_for(Attr("zimbraAutoProvAttrMap", "g", "string", "dmn", multi=True))
    field = many.widget
    many.put(["sn=sn", "cn=displayName"])
    assert not field.line.isReadOnly() and many.get() == ["sn=sn", "cn=displayName"]
    field.line.setText("a=b, c=d")
    assert many.get() == ["a=b", "c=d"]
    # a value with a comma cannot be typed in the line: the window edits it
    many.put(["ou=people,dc=example,dc=org", "x"])
    assert field.line.isReadOnly() and many.get() == ["ou=people,dc=example,dc=org", "x"]
    asked = []

    def answer(_parent, title, label, value):
        asked.append(value)
        return value + "\n\n uid=%u,ou=staff \n"

    monkeypatch.setattr(attrtree, "ask_text", answer)
    field.edit()
    assert asked == ["ou=people,dc=example,dc=org\nx"]
    assert many.get() == ["ou=people,dc=example,dc=org", "x", "uid=%u,ou=staff"]
    monkeypatch.setattr(attrtree, "ask_text", lambda *_a: None)  # cancelled
    field.edit()
    assert len(many.get()) == 3

    script = Attr("zimbraAdminSieveScriptBefore", "g", "string", "dmn")
    assert attrtree.is_long(script)
    assert not attrtree.is_long(Attr("zimbraAuthMech", "g", "string", "dmn", max=512))
    long = attrtree.editor_for(script)
    long.put(['require "fileinto";\nkeep;'])
    assert long.widget.line.isReadOnly() and long.get() == ['require "fileinto";\nkeep;']
    monkeypatch.setattr(attrtree, "ask_text", lambda *_a: "keep;")
    long.widget.edit()
    assert long.get() == ["keep;"] and not long.widget.line.isReadOnly()


def test_text_dialog_belongs_to_its_window(qapp):
    from diamante.qt.dialogs import TextDialog

    owner = QWidget()
    dialog = TextDialog(owner, "Title", "One value per line", "a\nb")
    assert dialog.parentWidget() is owner.window()
    assert dialog.text.toPlainText() == "a\nb" and dialog.text.accessibleName() == "Title"


def test_domains_page_creates_and_deletes(window_for, admin_profile, monkeypatch):
    from diamante.modules.domains import api, plans
    from diamante.modules.domains import qt as domains_qt

    profile = admin_profile.model_copy(update={"enabled_modules": ["domains"]})
    window = window_for(profile)
    page = page_of(window, "domains")
    labels = [a.text() for a in window.new_menu.actions()]
    assert t("qt.new.domains") in labels and t("qt.new.domains.new_cos") in labels

    built = []
    monkeypatch.setattr(page.runner, "build", lambda make, **_k: built.append(make))
    page.new_cos()  # nothing loaded yet: names cannot be checked
    assert built == [] and t("dom.new.load_first") in page.status.text()

    spare = api.Cos("spare", "c-sp")
    old = api.Domain("old.example.org", "d9", {})
    counts = {"old.example.org": api.DomainCounts("old.example.org")}
    view = api.Overview([old], [api.Cos("default", "c-def", default=True), spare], counts)
    page.loaded(view)
    answers = iter(["mail-50gb", "spare-2", "reserve", "wrong", "spare"])
    monkeypatch.setattr(domains_qt, "ask_line", lambda *_a, **_k: next(answers))
    page.new_cos()
    assert built.pop()(None).steps[0].change.action == "cos.create"
    page.cos_loaded((spare, view, {}))
    page.copy_cos()
    assert built.pop()(None).steps[0].change.action == "cos.copy"
    page.rename_cos()
    assert built.pop()(None).steps[0].change.details["new"] == "reserve"
    page.delete_cos()  # the typed name does not match
    assert built == [] and t("dom.delete_mismatch") in page.status.text()
    page.delete_cos()
    monkeypatch.setattr(api, "overview", lambda _c: view)
    assert built.pop()(None).steps[0].change.action == "cos.delete"

    page.domain_loaded((old, view, []))
    monkeypatch.setattr(domains_qt, "ask_line", lambda *_a, **_k: "OLD.example.org")
    monkeypatch.setattr(api, "domain_counts", lambda _c, name: api.DomainCounts(name))
    page.delete_domain()
    plan = built.pop()(None)
    assert isinstance(plan, plans.Plan) and plan.steps[0].change.action == "domain.delete"

    dialog = domains_qt.NewDomainDialog(page, view.cos)
    dialog.name.setText("not a domain")
    dialog.collect()
    assert dialog.values is None and dialog.error.text()
    dialog.name.setText("New.Example.org")
    dialog.default_cos.setCurrentIndex(dialog.default_cos.findData("c-sp"))
    dialog.collect()
    assert dialog.values == ("new.example.org", {"zimbraDomainDefaultCOSId": ["c-sp"]})


def test_domain_checks_and_address_book_tab(window_for, admin_profile, monkeypatch):
    from diamante.modules.domains import api, directory, plans
    from diamante.modules.domains import qt_directory as tab_module

    profile = admin_profile.model_copy(update={"enabled_modules": ["domains"]})
    page = page_of(window_for(profile), "domains")
    org = api.Domain("example.org", "d1", {"zimbraAuthMech": ["zimbra"]})
    view = api.Overview([org], [], {"example.org": api.DomainCounts("example.org")})
    page.loaded(view)
    page.domain_loaded((org, view, []))
    tab = page.domain_directory
    tab.try_auth()  # nothing external to try: said in words, no dialog
    assert t("dir.auth.need_mech") in page.status.text()
    tab.try_gal()
    assert t("dir.gal.need_url") in page.status.text()

    tab.show_auth(directory.AuthCheck("check.AUTH_FAILED", "invalid credentials", ""))
    group = tab.result.topLevelItem(0)
    shown = {group.child(i).text(0): group.child(i).text(1) for i in range(group.childCount())}
    assert shown[t("dir.outcome")] == t("dir.failed")  # words, not colour alone
    assert shown[t("dir.message")] == "invalid credentials"
    tab.show_gal(directory.GalCheck("check.OK", "", [{"fullName": ["Jane Doe"]}]))
    assert tab.result.topLevelItem(0).child(2).text(1) == "Jane Doe"
    tab.show_cert([])
    assert tab.result.topLevelItem(0).child(0).text(1) == t("dir.cert.none")

    account = directory.GalAccount(
        "g1", "galsync@example.org", "mail.example.org",
        (directory.GalSource("zimbra", "ds1", "zimbra"),),
    )  # fmt: skip
    tab.show_accounts([account])
    assert t("dir.sync.type.zimbra") in tab.sync_tree.topLevelItem(0).text(2)
    built = []
    monkeypatch.setattr(page.runner, "build", lambda make, **_k: built.append(make(None)))
    tab.sync_account()
    assert built.pop().steps[0].change.action == "gal.sync"
    monkeypatch.setattr(tab_module, "ask_line", lambda *_a, **_k: "wrong")
    tab.delete_account()
    assert built == [] and t("dom.delete_mismatch") in page.status.text()
    monkeypatch.setattr(tab_module, "ask_line", lambda *_a, **_k: account.name)
    tab.delete_account()
    assert isinstance(built[0], plans.Plan) and built[0].steps[0].change.action == "gal.delete"

    dialog = tab_module.AuthTestDialog(tab, True)
    assert dialog.entries["password"].echoMode() == dialog.entries["bind"].echoMode()
    assert dialog.entries["bind"].placeholderText() == t("dir.bind.saved")
    dialog.collect()
    assert dialog.values is None  # user name and password are required
    new = tab_module.NewGalAccountDialog(tab, "example.org", ["mail.example.org"])
    new.entries["source"].setText("zimbra")
    new.collect()
    assert new.values and new.values["type"] == "zimbra"
    assert new.values["server"] == "mail.example.org"


def test_admins_page(window_for, admin_profile, monkeypatch):
    from diamante.modules.admins import api
    from diamante.modules.admins import qt as admins_qt

    profile = admin_profile.model_copy(update={"enabled_modules": ["admins"]})
    page = page_of(window_for(profile), "admins")
    assert page.quick_actions()
    root = api.Admin("root@example.org", "a1", "Root", is_global=True, status="active")
    second = api.Admin("second@example.org", "a2", is_global=True, status="active")
    helpdesk = api.Admin("helpdesk@example.org", "a3", is_delegated=True, status="locked")
    page.listed([root, second, helpdesk])
    rows = [page.tree.topLevelItem(i) for i in range(3)]
    assert rows[0].text(2) == t("adm.kind.global") and rows[2].text(2) == t("adm.kind.delegated")
    assert rows[2].text(3) == t("account.state.locked") and rows[0].text(4) == t("adm.never")

    built = []
    monkeypatch.setattr(page.runner, "build", lambda make, **_k: built.append(make(None)))
    page.revoke()  # nothing chosen
    assert built == [] and t("adm.choose") in page.status.text()
    monkeypatch.setattr(api, "list_admins", lambda _c: [root, second, helpdesk])
    rows[1].setSelected(True)
    page.revoke()
    assert built.pop().steps[0].change.action == "admin.revoke"
    monkeypatch.setattr(admins_qt, "ask_line", lambda *_a, **_k: "not an address")
    page.grant()
    assert built == [] and page.status.kind == "warning"


def test_servers_page_volumes_tab(window_for, admin_profile, monkeypatch):
    from diamante.modules.servers import qt_volumes, volumes

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["servers"]}))
    page = page_of(window, "servers")
    tab = page.volumes
    assert page.tabs.tabText(1) == t("vol.tab")
    current = volumes.Volume(1, "message1", "/opt/zextras/store", 1, current=True)
    old = volumes.Volume(3, "old", "/opt/zextras/store-old", 1, True, 4096)
    tab.listed([current, old])
    first = tab.tree.topLevelItem(0)
    assert first.text(1) == t("vol.type.1") and first.text(5) == t("vol.current")
    assert tab.tree.topLevelItem(1).text(3) == t("report.yes")

    built = []
    monkeypatch.setattr(page.runner, "build", lambda make, **_k: built.append(make(None)))
    tab.make_current()  # nothing chosen
    assert built == [] and t("vol.choose") in page.status.text()
    tab.tree.topLevelItem(1).setSelected(True)
    tab.make_current()
    assert built.pop().steps[0].change.action == "volume.current"
    monkeypatch.setattr(qt_volumes, "ask_line", lambda *_a, **_k: "OLD")  # not the exact name
    tab.delete()
    assert built == [] and t("dom.delete_mismatch") in page.status.text()
    monkeypatch.setattr(qt_volumes, "ask_line", lambda *_a, **_k: "old")
    tab.delete()
    assert built.pop().steps[0].change.action == "volume.delete"

    dialog = qt_volumes.VolumeDialog(tab, old)
    assert not dialog.kind.isEnabled() and dialog.threshold.value() == 4
    dialog.path.setText("store-old")
    dialog.collect()
    assert dialog.values is None and dialog.error.kind == "danger"
    dialog.path.setText("/opt/zextras/store-old")
    dialog.collect()
    assert dialog.values == ("old", "/opt/zextras/store-old", 1, True, 4096)


def test_account_mailbox_menu(window_for, admin_profile, confirmations, monkeypatch):
    """Mailbox maintenance: reads go to the status line, writes ask first."""
    from diamante.modules.accounts import api, maintenance

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts"]}))
    page = page_of(window, "accounts")
    page.account = api.Account("user@example.org", "acc-1", {})
    monkeypatch.setattr(page, "client", lambda: object())
    monkeypatch.setattr(maintenance, "mailbox_size", lambda _c, _i: (7, 2048))
    page.start = lambda work, done, **_k: done(work())
    page.mailbox_size()
    assert "user@example.org" in page.status.text() and "2 KB" in page.status.text()
    monkeypatch.setattr(
        maintenance, "reindex", lambda _c, _i, action: maintenance.IndexState("idle")
    )
    page.index_status()
    assert t("maint.index.idle") in page.status.text()
    built = []
    monkeypatch.setattr(page.runner, "build", lambda make, **_k: built.append(make(None)))
    page.maintain(maintenance.plan_reindex)
    assert built[0].steps[0].change.action == "mailbox.reindex"


def test_domain_certificate_dialog(window_for, admin_profile, monkeypatch, tmp_path):
    """The dialog reads the three files and never keeps a half-read set."""
    from diamante.modules.domains import api, plans
    from diamante.modules.domains.qt_directory import CertDialog

    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["domains"]}))
    page = page_of(window, "domains")
    tab = page.domain_directory
    word = "PRIVATE " + "KEY-----"
    (tmp_path / "c.pem").write_text("-----BEGIN CERTIFICATE-----\nAA\n-----END CERTIFICATE-----")
    (tmp_path / "k.pem").write_text(f"-----BEGIN {word}\nBB\n-----END {word}")
    dialog = CertDialog(tab, "example.org")
    dialog.paths["cert"].setText(str(tmp_path / "c.pem"))
    dialog.collect()
    assert dialog.files is None and dialog.error.kind == "danger"
    dialog.paths["key"].setText(str(tmp_path / "k.pem"))
    dialog.collect()
    assert dialog.files is not None and dialog.files.chain == ""

    built = []
    monkeypatch.setattr(page.runner, "build", lambda make, **_k: built.append(make(None)))
    tab.show_domain(api.Domain("example.org", "d1", {}))
    tab.remove_cert()
    assert built[0].steps == [] and t("certp.remove.nothing") in built[0].notes
    assert plans.plan_cert_upload(tab.domain, dialog.files).steps[1].change.action == (
        "domain.cert_save"
    )


# --------------------------------------------------------------------------- objects
def test_search_box_finds_pages_and_actions(window_for, admin_profile):
    window = window_for(admin_profile.model_copy(update={"enabled_modules": ["accounts", "queue"]}))
    window.search.setText("cod")
    window._search_edited("cod")
    rows = window.completer_model.stringList()
    assert rows and all(r in window.search_commands for r in rows)
    page_row = next(r for r in rows if r.endswith(window.page_title("queue")))
    assert window.open_search_row(page_row) and window.current_page() == "queue"
    window.show_page("home")
    window.search.setText("accou")
    window._search_edited("accou")
    assert window.global_search("accou")  # Enter: the first thing found
    assert window.current_page() == "accounts"


def test_section_tabs_wrap_and_reflow(qapp):
    from PySide6.QtWidgets import QBoxLayout, QGroupBox, QHBoxLayout, QLabel

    from diamante.qt.tabs import ReflowArea, SectionTabs

    tabs = SectionTabs()
    pages = [QLabel(f"page {i}") for i in range(12)]
    seen = []
    tabs.currentChanged.connect(seen.append)
    for i, page in enumerate(pages):
        assert tabs.addTab(page, f"Section number {i}") == i
    tabs.resize(500, 400)
    tabs.show()
    QApplication.processEvents()
    assert tabs.count() == 12 and tabs.currentIndex() == 0 and tabs.currentWidget() is pages[0]
    rows = {b.y() for b in tabs.buttons}
    assert len(rows) > 1  # wrapped onto more rows...
    assert all(b.x() + b.width() <= tabs.bar.width() for b in tabs.buttons)  # ...none cut
    tabs.setCurrentWidget(pages[3])
    assert seen == [3] and tabs.buttons[3].isChecked() and tabs.indexOf(pages[3]) == 3
    tabs.setTabText(3, "Aliases (2)")
    assert tabs.tabText(3) == "Aliases (2)" and tabs.buttons[3].accessibleName() == "Aliases (2)"
    tabs.step(1)
    assert tabs.currentIndex() == 4 and tabs.buttons[4].isChecked()
    tabs.step(-5)
    assert tabs.currentIndex() == 11  # goes round
    tabs.close()

    # two columns side by side go one under the other when the card is narrow
    form = QWidget()
    row = QHBoxLayout(form)
    for _ in range(2):
        box = QGroupBox("group")
        box.setMinimumWidth(300)
        row.addWidget(box)
    area = ReflowArea(form)
    area.resize(900, 300)
    area.show()
    QApplication.processEvents()
    assert row.direction() == QBoxLayout.Direction.LeftToRight
    area.resize(420, 300)
    QApplication.processEvents()
    assert row.direction() == QBoxLayout.Direction.TopToBottom
    area.resize(900, 300)
    QApplication.processEvents()
    assert row.direction() == QBoxLayout.Direction.LeftToRight
    area.close()

    # then the labels of a form go above their fields, and back when there is room
    # (widths are measured, not fixed: fonts differ between systems)
    from PySide6.QtWidgets import QFormLayout, QLineEdit

    page = QWidget()
    form_layout = QFormLayout(page)
    entry = QLineEdit()
    entry.setMinimumWidth(220)
    form_layout.addRow("A rather long label of a setting:", entry)
    beside = page.minimumSizeHint().width()
    area = ReflowArea(page)
    area.resize(beside + 300, 200)
    area.show()
    QApplication.processEvents()
    assert form_layout.rowWrapPolicy() == QFormLayout.RowWrapPolicy.DontWrapRows
    area.resize(beside - 40, 200)
    QApplication.processEvents()
    assert form_layout.rowWrapPolicy() == QFormLayout.RowWrapPolicy.WrapAllRows
    assert page.minimumSizeHint().width() < beside  # it needs less room now
    area.resize(beside + 300, 200)
    QApplication.processEvents()
    assert form_layout.rowWrapPolicy() == QFormLayout.RowWrapPolicy.DontWrapRows
    area.close()


def test_object_actions_compare_and_pick(window_for, admin_profile, monkeypatch):
    import diamante.qt.app as app_module
    from diamante.modules.finder.api import DirEntry
    from diamante.qt.objects import PickDialog, object_entries

    profile = admin_profile.model_copy(
        update={"enabled_modules": ["accounts", "lists", "compare", "whohas", "reverse"]}
    )
    window = window_for(profile)
    labels = [e[0] for e in object_entries(window, "account", "a@example.org")]
    assert labels == [
        t("obj.open"),
        t("obj.compare"),
        t("obj.duplicate"),
        t("obj.who_has"),
        t("obj.can_open"),
    ]
    assert not any(writes for _l, _s, writes in object_entries(window, "account", "a@example.org"))
    assert [e[0] for e in object_entries(window, "dl", "l@example.org", opened=True)] == [
        t("obj.compare"),
        t("obj.duplicate"),
        t("obj.who_has"),
    ]
    assert window.can_compare("domain") and not window.can_compare("server")

    # the same two buttons first on every card
    accounts = page_of(window, "accounts")
    texts = [w.text() for w in accounts.card.action_widgets if hasattr(w, "text")]
    assert texts[:2] == [t("obj.compare"), t("obj.duplicate")]

    # one name: the other is asked; then both are compared
    compare = page_of(window, "compare")
    ran = []
    monkeypatch.setattr(compare, "run", lambda: ran.append(compare.targets()))
    asked = []

    def fake_pick(_app, kind, title, *, exclude=""):
        asked.append((kind, exclude))
        return "b@example.org"

    monkeypatch.setattr(app_module, "pick_object", fake_pick)
    assert window.compare_objects("account", ["a@example.org"])
    assert asked == [("account", "a@example.org")] and window.current_page() == "compare"
    assert compare.kind_id == "account"
    assert [x.name for x in ran[0]] == ["a@example.org", "b@example.org"]
    # several rows chosen in the list: compared at once, nothing asked
    accounts.browser.show_entries(
        [DirEntry("account", f"{n}@example.org", n, n.upper(), "active") for n in "abc"]
    )
    accounts.browser.tree.selectAll()
    (entry,) = accounts.browser._menu()
    assert entry[0] == t("obj.compare_selected", n=3)
    entry[1]()
    assert len(asked) == 1 and [x.name for x in ran[1]] == [f"{n}@example.org" for n in "abc"]
    accounts.browser.tree.clearSelection()
    accounts.browser.tree.topLevelItem(0).setSelected(True)
    assert [e[0] for e in accounts.browser._menu()][:2] == [t("obj.open"), t("obj.compare")]

    # the picker: recent objects first, then what the directory finds, never itself
    window.remember("account", "recent@example.org")
    window.remember("dl", "list@example.org")
    dialog = PickDialog(window, window, "account", "Pick", exclude="a@example.org")
    assert dialog.names() == ["recent@example.org"]
    dialog.query.setText("exa")
    dialog._found(
        "exa",
        [
            DirEntry("account", "a@example.org", "1"),
            DirEntry("account", "z@example.org", "2", display="Zed"),
            DirEntry("dl", "list@example.org", "3"),
        ],
    )
    assert dialog.names() == ["z@example.org"]
    dialog.collect()
    assert dialog.chosen == "z@example.org"
    dialog.deleteLater()


def test_duplicate_account_list_and_resource(window_for, admin_profile, monkeypatch):
    from diamante.modules.accounts import qt as accounts_qt
    from diamante.modules.lists import api as lists_api
    from diamante.modules.lists import plans as list_plans
    from diamante.modules.lists import qt as lists_qt
    from diamante.modules.resources import api as res_api
    from diamante.modules.resources import plans as res_plans

    profile = admin_profile.model_copy(update={"enabled_modules": ["accounts", "lists"]})
    window = window_for(profile)
    assert window.can_duplicate("account") and window.can_duplicate("dl")
    assert not window.can_duplicate("domain")
    accounts = page_of(window, "accounts")
    built = []
    monkeypatch.setattr(accounts.runner, "build", lambda build, **kw: built.append((build, kw)))
    values = {"name": "new@example.org", "givenName": "New", "sn": "", "displayName": "New One"}
    monkeypatch.setattr(accounts_qt, "ask_duplicate", lambda dialog: {**values, "lists": False})
    assert window.duplicate_object("account", "model@example.org")
    assert window.current_page() == "accounts" and len(built) == 1
    assert built[0][1]["after_first"] is not None  # the new password is shown once
    monkeypatch.setattr(accounts_qt, "ask_duplicate", lambda dialog: None)  # cancelled
    accounts.duplicate("model@example.org")
    assert len(built) == 1

    lists = page_of(window, "lists")
    monkeypatch.setattr(lists.runner, "build", lambda build, **kw: built.append((build, kw)))
    monkeypatch.setattr(lists_qt, "ask_duplicate", lambda dialog: {"name": "new.l@example.org"})
    assert window.duplicate_object("dl", "staff@example.org") and len(built) == 2

    # the plans: properties and members of the model, aliases and owners left out
    model = lists_api.DistList(
        "staff@example.org",
        "dl-1",
        members=[f"m{i}@example.org" for i in range(150)],
        attrs={"displayName": ["Staff"], "zimbraMailAlias": ["all@example.org"]},
    )
    plan = list_plans.plan_duplicate(model, "new.l@example.org")
    assert [s.change.action for s in plan.steps] == [
        "dl.create",
        "dl.members.add",
        "dl.members.add",
    ]
    assert plan.steps[0].change.details["attrs"] == {"displayName": "Staff"}
    assert len(plan.steps[1].change.details["members"]) == 100
    assert all(s.change.target == "new.l@example.org" for s in plan.steps)
    assert plan.notes == [t("dlp.duplicate.note")]
    with pytest.raises(ValueError):
        list_plans.plan_duplicate(model, "not an address")

    room = res_api.Resource(
        "room@example.org",
        "r-1",
        {
            "zimbraCalResType": ["Location"],
            "displayName": ["Room 1"],
            "zimbraCalResCapacity": ["12"],
            "zimbraCalResSite": ["HQ"],
            "zimbraMailAlias": ["sala@example.org"],
        },
    )
    plan = res_plans.plan_duplicate(room, "room2@example.org", "Room 2")
    (step,) = plan.steps
    assert step.change.action == "resource.create" and step.change.target == "room2@example.org"
    assert step.change.details["attrs"] == {
        "zimbraCalResType": "Location",
        "displayName": "Room 2",
        "zimbraCalResCapacity": "12",
        "zimbraCalResSite": "HQ",
    }


def test_duplicate_dialog_checks_before_accepting(qapp):
    from diamante.modules.accounts import api
    from diamante.qt.objects import DuplicateDialog

    dialog = DuplicateDialog(
        None,
        "Duplicate",
        "model@example.org",
        [("name", "Address", "", "new@example.org")],
        [("lists", "Same lists", True)],
        check=lambda v: api.validate_email(v["name"], "account") and None,
    )
    dialog.entries["name"].setText("nope")
    dialog.collect()
    assert dialog.values is None and dialog.error.kind == "danger"
    dialog.entries["name"].setText("new@example.org")
    dialog.boxes["lists"].setChecked(False)
    dialog.collect()
    assert dialog.values == {"name": "new@example.org", "lists": False}
    dialog.deleteLater()


def test_overview_start_cards_follow_the_profile(window_for, admin_profile):
    window = window_for(
        admin_profile.model_copy(update={"enabled_modules": ["accounts", "compare", "logins"]})
    )
    assert window.home.task_titles() == [
        t("qt.home.task.find"),
        t("qt.home.task.compare"),
        t("qt.home.task.duplicate"),
        t("qt.home.task.logins"),
    ]
    window.home.task_cards[1].click()
    assert window.current_page() == "compare"
    assert window.page_group("compare") == "search" and "search" in window.rail_buttons
    assert all(c.accessibleName() and c.accessibleDescription() for c in window.home.task_cards)


def test_section_tabs_side_list_with_groups(qapp, window_for, admin_profile):
    from PySide6.QtWidgets import QLabel

    from diamante.qt.tabs import SectionTabs

    tabs = SectionTabs()
    tabs.set_side()
    pages = [QLabel(f"page {i}") for i in range(6)]
    for i, page in enumerate(pages):
        if i % 3 == 0:
            tabs.add_group(f"Group {i}")
        assert tabs.addTab(page, f"Section number {i}") == i
    tabs.resize(700, 400)
    tabs.show()
    QApplication.processEvents()
    assert tabs.bar.isHidden() and tabs.side is not None
    assert len({b.x() for b in tabs.buttons}) == 1  # one under the other
    assert [b.y() for b in tabs.buttons] == sorted(b.y() for b in tabs.buttons)
    assert all(b.width() <= tabs.side.width() for b in tabs.buttons)  # none cut
    width = tabs.side.width()
    tabs.step(1)
    QApplication.processEvents()
    assert tabs.currentIndex() == 1 and tabs.buttons[1].isChecked()
    assert tabs.side.width() == width  # bold on the chosen one moves nothing
    tabs.setTabText(1, "Aliases (2)")
    assert tabs.tabText(1) == "Aliases (2)"
    tabs.close()

    # the account card lists its many sections this way: none on a second or third row
    profile = admin_profile.model_copy(
        update={"enabled_modules": ["accounts", "domains", "lists", "resources"]}
    )
    window = window_for(profile)
    accounts = page_of(window, "accounts")
    card_tabs = accounts.card.tabs
    assert card_tabs.side is not None and card_tabs.count() >= 10
    assert card_tabs.tabText(0) == t("account.tab.general")
    # every object card works the same way
    domains = page_of(window, "domains")
    cards = (domains.domain_card, domains.cos_card, page_of(window, "lists").card)
    assert all(c.tabs.side is not None and c.tabs.bar.isHidden() for c in cards)
    assert page_of(window, "resources").card.tabs.side is not None


def test_duplicate_domain_from_card_menu_and_plan(window_for, admin_profile, monkeypatch):
    from diamante.modules.domains import api as dom_api
    from diamante.modules.domains import plans as dom_plans
    from diamante.modules.domains import qt as dom_qt

    profile = admin_profile.model_copy(update={"enabled_modules": ["domains", "compare"]})
    window = window_for(profile)
    assert window.can_duplicate("domain") and window.can_duplicate("cos")
    page = page_of(window, "domains")
    source = dom_api.Domain(
        "example.org",
        "d1",
        {
            "zimbraDomainDefaultCOSId": ["c-std"],
            "zimbraDomainMaxAccounts": ["50"],
            "zimbraDomainStatus": ["suspended"],
            "zimbraVirtualHostname": ["mail.example.org"],
            "zimbraPublicServiceHostname": ["mail.example.org"],
            "zimbraExternalSharingEnabled": ["FALSE"],
            "zimbraAuthMech": ["ldap"],
            "zimbraAuthLdapURL": ["ldaps://dc.example.org"],
            "zimbraAuthLdapSearchBindPassword": ["secret"],
            "zimbraSSLPrivateKey": ["key"],
            "zimbraSSLCertificate": ["cert"],
            "zimbraWebClientLoginURL": ["https://sso.example.org"],
            "zimbraId": ["d1"],
            "description": ["Main"],
        },
    )
    page.view = dom_api.Overview(
        domains=[source], cos=[dom_api.Cos("standard", "c-std", {})], counts={}
    )
    built = []
    monkeypatch.setattr(page.runner, "build", lambda build, **kw: built.append(build))
    seen = {}

    def answer(dialog):
        seen["dialog"] = dialog
        return {"name": "new.example.org", "description": "Branch", "directory": False}

    monkeypatch.setattr(dom_qt, "ask_duplicate", answer)
    assert window.duplicate_object("domain", "example.org") and len(built) == 1
    # the form refuses a name in use or badly written before any plan
    check = seen["dialog"].check
    assert check({"name": "Example.org"}) == t("dnew.err.exists", name="example.org")
    with pytest.raises(ValueError):
        check({"name": "not a domain"})
    assert check({"name": "new.example.org"}) is None
    page.duplicate_domain("missing.example.org")
    assert page.status.kind == "warning" and len(built) == 1

    names = {"c-std": "standard"}
    plan = dom_plans.plan_duplicate_domain(
        source, "New.Example.org", ["example.org"], names, description="Branch"
    )
    (step,) = plan.steps
    attrs = step.change.details["attrs"]
    assert step.change.action == "domain.duplicate" and step.change.target == "new.example.org"
    assert attrs == {
        "description": ["Branch"],
        "zimbraDomainDefaultCOSId": ["c-std"],
        "zimbraDomainMaxAccounts": ["50"],
        "zimbraExternalSharingEnabled": ["FALSE"],
    }
    text = "\n".join(step.change.lines)
    assert "standard" in text and "c-std" not in text  # names, not ids
    assert t("report.no") in text and "secret" not in text and "key" not in str(attrs)
    left = step.change.details["not_copied"]
    assert {"zimbraDomainStatus", "zimbraVirtualHostname", "zimbraAuthMech"} <= set(left)
    assert "zimbraSSLPrivateKey" not in left  # not even named: Diamante never reads it here
    assert len(plan.notes) == len(left) + 2 and t("ddup.never") in plan.notes
    status = t("ddup.left", name=t("dom.set.zimbraDomainStatus"))
    assert status in plan.notes  # what stays behind is said one by one, in words
    # outside directory only when asked, and never its password
    plan = dom_plans.plan_duplicate_domain(
        source, "new.example.org", ["example.org"], names, directory=True
    )
    attrs = plan.steps[0].change.details["attrs"]
    assert attrs["zimbraAuthMech"] == ["ldap"] and "zimbraAuthLdapURL" in attrs
    assert not any("password" in a.lower() for a in attrs)
    assert t("ddup.directory_note") in plan.notes
    with pytest.raises(ValueError):
        dom_plans.plan_duplicate_domain(source, "example.org", ["example.org"], names)
    alias = dom_api.Domain(
        "alias.example.org",
        "d2",
        {"zimbraDomainType": ["alias"], "zimbraDomainAliasTargetId": ["d1"]},
    )
    refused = dom_plans.plan_duplicate_domain(alias, "x.example.org", [], names)
    assert refused.steps == [] and refused.notes == [t("ddup.alias", name="alias.example.org")]


def test_list_beside_a_card_never_scrolls_sideways(qapp, window_for, admin_profile):
    from diamante.qt.page import fit_columns, keep_in_width, make_tree, tree_item

    tree = make_tree(["Name", "Status", "A rather long heading", "Place"])
    keep_in_width(tree)
    tree.resize(480, 300)
    tree.show()
    QApplication.processEvents()
    long_text = "a.very.long.address.of.someone@branch.example.org"
    tree.addTopLevelItem(tree_item((long_text, "Active", "x", "Head office, second floor"), 1))
    tree.addTopLevelItem(tree_item(("b@example.org", "Locked", "y", ""), 2))
    # a little less room than the columns want (measured: fonts differ between systems)
    wanted = sum(
        max(tree.sizeHintForColumn(c), tree.header().sectionSizeHint(c))
        for c in range(tree.columnCount())
    )
    tree.resize(wanted - 40, 300)
    QApplication.processEvents()
    fit_columns(tree)  # after a fill: fitted again, not sized to the contents
    QApplication.processEvents()

    def total() -> int:
        return sum(tree.columnWidth(c) for c in range(tree.columnCount()))

    assert tree.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert total() <= tree.viewport().width()
    # short columns stay whole; a cut text can still be read in its tooltip
    assert tree.columnWidth(1) >= tree.sizeHintForColumn(1)
    assert tree.topLevelItem(0).toolTip(0) == long_text
    tree.resize(wanted + 300, 300)
    QApplication.processEvents()
    assert total() == tree.viewport().width()  # the name takes what is left
    assert tree.columnWidth(0) >= tree.sizeHintForColumn(0)
    tree.resize(wanted // 2, 300)
    QApplication.processEvents()
    assert total() <= tree.viewport().width()
    tree.close()

    profile = admin_profile.model_copy(
        update={"enabled_modules": ["accounts", "domains", "lists", "resources"]}
    )
    window = window_for(profile)
    domains = page_of(window, "domains")
    trees = (
        domains.domain_tree,
        domains.cos_tree,
        page_of(window, "resources").table,
        page_of(window, "accounts").browser.tree,
        page_of(window, "lists").browser.tree,
    )
    off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert all(x.horizontalScrollBarPolicy() == off for x in trees)
