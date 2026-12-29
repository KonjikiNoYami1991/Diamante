"""Render the README screenshots from invented example data: docs/screenshots/*.png in
English, docs/screenshots/it/*.png in Italian.

Development-time tool: it opens the real window without a display, feeds the pages
example.org objects and saves what they show. No server is contacted, the real
configuration and keyring are never read.

    python tools/screenshots.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "screenshots"
SIZE = (1280, 800)
GB = 1024**3

sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def opened(window: Any, page_id: str) -> Any:
    window.show_page(page_id)  # pages are built when first shown
    return window.pages[page_id]


def overview(window: Any) -> None:
    from diamante.modules.health.checks import CheckResult, Status

    mta = {"server": "mta1.example.org", "queues": {"deferred": 7}, "error": None, "total": 7}
    services = [
        {"server": "mail.example.org", "service": s, "running": True, "t": 0}
        for s in ("mailbox", "mta", "proxy", "ldap")
    ]
    full = {"name": "sales@example.org", "used": 23 * GB, "limit": 25 * GB, "percent": 92.0}
    window.home.show_results(
        {
            "health": CheckResult("health", Status.OK, "", details={"healthy": True}),
            "services": CheckResult("services", Status.OK, "", details={"services": services}),
            "queue": CheckResult("queue", Status.OK, "", details={"servers": [mta]}),
            "quota": CheckResult("quota", Status.WARNING, "", details={"accounts": [full]}),
        }
    )
    for kind, name in (("account", "jane.doe@example.org"), ("dl", "staff@example.org")):
        window.remember(kind, name)
    window.show_page("home")


def account(window: Any) -> None:
    from diamante.modules.accounts import api
    from diamante.modules.finder.api import DirEntry

    page = opened(window, "accounts")
    people = [("amir.khan", "Amir Khan", "active"), ("jane.doe", "Jane Doe", "active"),
              ("old.user", "Old User", "closed"), ("sales", "Sales", "active"),
              ("sam.lee", "Sam Lee", "locked")]  # fmt: skip
    page.browser.show_entries(
        [DirEntry("account", f"{n}@example.org", n, d, s) for n, d, s in people]
    )
    attrs = {
        "givenName": ["Jane"], "sn": ["Doe"], "displayName": ["Jane Doe"],
        "description": ["Head of sales"], "zimbraCOSId": ["c2"],
        "zimbraMailHost": ["mail.example.org"], "zimbraAccountStatus": ["active"],
        "zimbraMailAlias": ["jane@example.org"],
    }  # fmt: skip
    found = api.Account("jane.doe@example.org", "id1", attrs)
    page.loaded((found, [], [api.Cos("c1", "default"), api.Cos("c2", "staff")]))


def domain(window: Any) -> None:
    from diamante.modules.domains import api
    from diamante.modules.health.api import QuotaEntry

    small = api.Cos("mail-6gb", "c-6", attrs={"zimbraMailQuota": [str(6 * GB)]})
    large = api.Cos("mail-25gb", "c-25", attrs={"zimbraMailQuota": [str(25 * GB)]})
    org = api.Domain(
        "example.org",
        "d1",
        {
            "zimbraDomainStatus": ["active"],
            "zimbraDomainDefaultCOSId": ["c-6"],
            "zimbraDomainMaxAccounts": ["50"],
            "zimbraDomainCOSMaxAccounts": ["c-6:40", "c-25:5"],
            "zimbraVirtualHostname": ["mail.example.org"],
        },
    )
    counts = [api.CosCount("c-6", "mail-6gb", 31), api.CosCount("c-25", "mail-25gb", 5)]
    view = api.Overview(
        [org], [small, large], {"example.org": api.DomainCounts("example.org", counts)}
    )
    page = opened(window, "domains")
    page.loaded(view)
    page.domain_loaded((org, view, [QuotaEntry("sales@example.org", 23 * GB, 25 * GB)]))


def domain_settings(window: Any) -> None:
    """The "All settings" tab of the domain opened by ``domain``."""
    from diamante.core.attrcat import Values

    own = {"zimbraAuthMech": ["ldap"], "zimbraAuthLdapURL": ["ldaps://ldap.example.org:636"]}
    page = opened(window, "domains")
    page.domain_all.show_values(Values({**own, "zimbraPublicSharingEnabled": ["TRUE"]}, own))
    page.domain_card.tabs.setCurrentWidget(page.domain_all)


def administrators(window: Any) -> None:
    from diamante.modules.admins.api import Admin

    page = opened(window, "admins")
    seen = datetime(2026, 12, 23, 9, 30).astimezone()
    page.listed(
        [
            Admin("admin@example.org", "a1", "Administrator", True, False, "active", seen),
            Admin("jane.doe@example.org", "a2", "Jane Doe", False, True, "active", seen),
            Admin("old.admin@example.org", "a3", "Old Admin", False, True, "locked", None),
        ]
    )


def doctor(window: Any) -> None:
    from diamante.modules.doctor.model import DoctorReport, Finding, Severity

    page = opened(window, "doctor")
    name = "example.org"
    findings = [
        Finding("dns_dmarc", Severity.CRITICAL, name, "doc.f.dmarc_missing"),
        Finding("dns_mx", Severity.OK, name, "doc.f.mx_ok", {"mx": "mail.example.org"}),
        Finding("dns_spf", Severity.OK, name, "doc.f.spf_ok", {"record": "v=spf1 mx -all"}),
        Finding(
            "cert_expiry",
            Severity.WARNING,
            "mail.example.org:443",
            "doc.f.cert_expiring",
            {"date": "2027-01-10", "days": 19},
        ),
        Finding(
            "admin_inactive",
            Severity.WARNING,
            "old.admin@example.org",
            "doc.f.admin_inactive",
            {"last": "2026-03-02", "days": 295},
        ),
    ]
    page.show(DoctorReport(findings=findings, sections=("directory", "cert", "dns")))
    page.tree.topLevelItem(0).child(0).setSelected(True)


def calendar(window: Any) -> None:
    from PySide6.QtCore import QDate

    from diamante.modules.calendar.api import Slot

    page = opened(window, "calendar")
    day = date(2026, 12, 7)

    def slot(start: int, hours: int, state: str = "busy") -> Slot:
        begin = datetime.combine(day, time(start)).astimezone()
        return Slot(begin, begin + timedelta(hours=hours), state)

    people = {
        "amir.khan@example.org": [slot(9, 2), slot(14, 1, "tentative")],
        "jane.doe@example.org": [slot(10, 2), slot(16, 1)],
        "sam.lee@example.org": [slot(13, 1)],
    }
    page.first.setDate(QDate(day.year, day.month, day.day))
    page.days.setValue(1)
    for person in people:
        page.add_person(person)
    page.show(people, page.window(), 30)


def servers(window: Any) -> None:
    from diamante.core.attrcat import Values
    from diamante.modules.servers import api

    own = {"zimbraMtaRelayHost": ["relay.example.org"], "zimbraSpamKillPercent": ["75"]}
    page = opened(window, "servers")

    def start(_work: Any, done: Any, **_kw: Any) -> bool:
        if not page.servers:
            done([api.Server("s1", "mail.example.org"), api.Server("s2", "mta1.example.org")])
        else:
            done(Values(own, own))
        return True

    page.start = start
    page.load()


def compare(window: Any) -> None:
    from diamante.modules.compare.diff import Entity
    from diamante.modules.compare.diff import compare as compare_entities

    def person(name: str, attrs: dict[str, str], lists: list[str]) -> Entity:
        return Entity(
            "account",
            f"{name}@example.org",
            "example",
            {
                "attrs": {key: [value] for key, value in attrs.items()},
                "memberships": {f"{item}@example.org": [] for item in lists},
            },
        )

    same = {"zimbraAccountStatus": "active", "zimbraFeatureCalendarEnabled": "TRUE"}
    jane = {
        "zimbraMailQuota": str(25 * GB), "zimbraHideInGal": "FALSE",
        "zimbraFeatureMobileSyncEnabled": "TRUE", "zimbraPasswordMaxAge": "90",
        "zimbraPrefMailForwardingAddress": "sales@example.org", "title": "Head of sales",
    }  # fmt: skip
    sam = {
        "zimbraMailQuota": str(6 * GB), "zimbraHideInGal": "TRUE",
        "zimbraFeatureMobileSyncEnabled": "FALSE", "zimbraPasswordMaxAge": "0",
        "title": "Sales assistant",
    }  # fmt: skip
    page = opened(window, "compare")
    page.slot_names[0].setText("jane.doe@example.org")
    page.slot_names[1].setText("sam.lee@example.org")
    page.done(
        compare_entities(
            [
                person("jane.doe", {**same, **jane}, ["staff", "sales-team", "managers"]),
                person("sam.lee", {**same, **sam}, ["staff", "sales-team"]),
            ]
        )
    )


SHOTS = {
    "overview": overview,
    "account": account,
    "compare": compare,
    "domain": domain,
    "domain-settings": domain_settings,
    "administrators": administrators,
    "servers": servers,
    "doctor": doctor,
    "calendar": calendar,
}


def shoot(app: Any, language: str, out: Path) -> None:
    from diamante.core.i18n import set_language
    from diamante.core.profiles import ProfileStore
    from diamante.core.settings import AppSettings, save_settings
    from diamante.qt.app import MainWindow

    save_settings(AppSettings(language=language, theme="light"))
    set_language(language)
    store = ProfileStore()
    store.update(store.get("example").model_copy(update={"language": language}))
    out.mkdir(parents=True, exist_ok=True)
    window = MainWindow(open_wizard=False)
    window.resize(*SIZE)
    window.show()
    for name, fill in SHOTS.items():
        fill(window)
        for _ in range(5):
            app.processEvents()
        window.grab().save(str(out / f"{name}.png"))
        print(f"{language} {name}.png")
    window.close()


def main() -> int:
    with tempfile.TemporaryDirectory() as config:
        os.environ["DIAMANTE_CONFIG_DIR"] = config

        from diamante.core import secrets
        from diamante.core.i18n import set_language
        from diamante.core.profiles import Profile, ProfileStore
        from diamante.core.settings import AppSettings, save_settings
        from diamante.modules import load_builtin_modules
        from diamante.qt.app import create_app

        secrets.has_password = lambda *_a, **_k: False  # type: ignore[assignment]
        save_settings(AppSettings(language="en", theme="light"))
        set_language("en")
        app = create_app([])
        ProfileStore().add(
            Profile(
                name="example",
                host="mail.example.org",
                user_port=443,
                admin_port=6071,
                use_admin=True,
                username="admin@example.org",
                detected_role="global",
                role_checked_at="2026-12-07T08:00:00+00:00",
                language="en",
                theme="light",
                enabled_modules=[m.id for m in load_builtin_modules()],
            )
        )
        shoot(app, "en", OUT_DIR)
        shoot(app, "it", OUT_DIR / "it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
