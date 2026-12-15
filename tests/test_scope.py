"""Domain scope of a profile (core.scope): a delegated admin's lists keep to its domains.
Not yet verified on a real server."""

from __future__ import annotations

from diamante.core.i18n import t
from diamante.core.role import RoleReport, TargetRights, role_summary
from diamante.core.scope import DomainScope, scope_of


def test_scope_of_each_role(admin_profile):
    assert not scope_of(admin_profile).limited  # role not detected yet
    assert scope_of(admin_profile).note() is None
    assert not scope_of(admin_profile.with_role("global")).limited
    assert not scope_of(admin_profile.with_role("user")).limited
    delegated = scope_of(admin_profile.with_role("delegated", ["B.example.org", "a.example.org"]))
    assert delegated.domains == ("a.example.org", "b.example.org")
    assert delegated.allows("A.Example.org ") and not delegated.allows("c.example.org")
    assert delegated.keep(["c.example.org", "b.example.org"]) == ["b.example.org"]
    assert "a.example.org, b.example.org" in delegated.note()
    every = scope_of(admin_profile.with_role("delegated", ["a.example.org"], all_domains=True))
    assert not every.limited and every.note() is None
    unknown = scope_of(admin_profile.with_role("delegated"))
    assert not unknown.limited and unknown.unknown and unknown.note() == t("scope.unknown")
    assert DomainScope().keep([1, 2]) == [1, 2]
    assert scope_of(None) == DomainScope()


def test_role_all_domains_and_summary(admin_profile):
    some = RoleReport(ok=True, targets=(TargetRights("account", domains=("a.example.org",)),))
    assert not some.all_domains and some.to_dict()["all_domains"] is False
    every = RoleReport(ok=True, targets=(TargetRights("account", on_all=3),))
    assert every.all_domains
    servers_only = RoleReport(ok=True, targets=(TargetRights("server", on_all=1),))
    assert not servers_only.all_domains  # servers are not in domains
    p = admin_profile.with_role("delegated", [], all_domains=True)
    assert p.role_all_domains and p.use_admin
    assert not admin_profile.with_role("global", [], all_domains=True).role_all_domains
    text = role_summary("delegated", None, [], all_domains=True)
    assert t("role.all_domains") in text and t("role.no_domains") not in text
