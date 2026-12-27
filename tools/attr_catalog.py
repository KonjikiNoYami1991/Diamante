"""Build the attribute catalogues of Diamante (and the locale keys of their labels)
from attrs.js, the data behind the official table of Carbonio directory attributes
(https://docs.zextras.com/attr/index.html, version in version.js next to it):

    https://docs.zextras.com/attr/attrs.js

Usage: python tools/attr_catalog.py PATH/TO/attrs.js

- diamante/modules/accounts/features.json: every setting an administrator can give an
  account or a class of service (``scope``: account, cos): features and preferences
  (tools/feature_labels.py) and profile data, delivery, password, session, retention,
  mobile and other policies (tools/policy_labels.py) in words (locale keys ``feat.*``),
  the others in the "advanced" group under their own name. What another form of the
  card already edits is left out of that scope.
- diamante/modules/domains/domain.json: every setting an administrator can give a
  domain (``dmn.*``): tools/domain_labels.py, the labels tools/config_labels.py has
  for the same attribute, the others in "advanced".
- diamante/modules/servers/config.json: every setting an administrator can give the
  global configuration or a server, except secrets, keys, certificates and values the
  server keeps for itself; those in tools/config_labels.py in words (``cfg.*``), the
  others in the "advanced" group under their own name.

Kept facts: type, single or many values, allowed values, limits, default value, where
the attribute may be set, which services need a restart. No descriptions. Run it again
when a newer table is published; the application reads the JSON files only.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config_labels  # noqa: E402
import domain_labels  # noqa: E402
import feature_labels  # noqa: E402
import policy_labels  # noqa: E402

LOCALES = ROOT / "diamante" / "locales"
TYPES = {
    "boolean",
    "string",
    "astring",
    "cstring",
    "enum",
    "integer",
    "long",
    "port",
    "duration",
    "gentime",
    "email",
    "cs_emailp",
}
# also shown as plain text in the account, class of service and domain catalogues
WIDE = TYPES | {"regex", "phone", "id"}
NO_LIMIT = {"duration": ("0", "9223372036854775807")}
# never shown: secrets, keys, certificates, licences, access lists and internal values
SECRET = {
    "zimbraAuthTokenKey", "zimbraSslCaKey", "zimbraSslCaCert", "zimbraSSLPrivateKey",
    "zimbraSSLCertificate", "zimbraCertAuthorityKeySelfSigned",
    "zimbraCertAuthorityCertSelfSigned", "zimbraNetworkLicense", "zimbraNetworkActivation",
    "zimbraFreebusyExchangeAuthPassword", "zimbraShareNotificationMtaAuthPassword",
    "zimbraMyoneloginSamlSigningCert", "zimbraCsrfTokenKey", "zimbraExternalAccountProvisioningKey",
    "zimbraGCMAuthorizationKey", "zimbraTwoFactorAuthTrustedDeviceTokenKey",
    "zimbraAPNSCertificate", "zimbraAPNSCertificatePassword", "carbonioMeshCredentials",
}  # fmt: skip
INTERNAL = {
    "zimbraACE",
    "zimbraConstraint",
    "zimbraServiceInstalled",
    "zimbraComponentAvailable",
    "zimbraSshPublicKey",
    "zimbraMailPurgeSystemPolicy",
    "zimbraProduct",
}


def _secret_like(name: str) -> bool:
    """A newer table may add secrets: leave out anything named like one."""
    return bool(re.search(r"(Password|Secret|PrivateKey|TokenKey|Credentials)$", name))


def read_table(path: Path) -> dict[str, dict[str, Any]]:
    """``window.ATTRS_DATA = {...};`` -> the attributes by name."""
    text = path.read_text(encoding="utf-8")
    data = json.loads(text[text.index("{") : text.rindex("}") + 1])
    return {str(a["name"]): a for a in data["attrs"]}


def _entry(node: dict[str, Any], group: str, default_key: str) -> dict[str, object]:
    kind = node["type"]
    entry: dict[str, object] = {
        "name": node["name"],
        "group": group,
        "type": kind,
        "multi": node["cardinality"] == "multi",
        "default": list(node[default_key]),
    }
    if kind == "enum":
        entry["values"] = list(node["enumValues"])
    for limit in ("min", "max"):
        # the table gives every duration the limits of a Java long: no real limit
        if node[limit] is not None and node[limit] not in NO_LIMIT.get(kind, ()):
            entry[limit] = node[limit]
    return entry


def config(defs: dict[str, dict[str, Any]]) -> list[dict[str, object]]:
    labelled = config_labels.LABELS
    for name in labelled:
        if name not in defs:
            raise SystemExit(f"{name}: not in the table")
    out = []
    for name, node in defs.items():
        scope = [s for s in ("globalConfig", "server") if s in node["optionalIn"]]
        if not scope or node["deprecated"] or node["immutable"]:
            continue
        if node["type"] not in TYPES:
            continue
        if (
            name in SECRET
            or name in INTERNAL
            or _secret_like(name)
            or name.endswith("ExtraObjectClass")
        ):
            if name in labelled:
                raise SystemExit(f"{name}: labelled but excluded")
            continue
        group = labelled[name][0] if name in labelled else "advanced"
        entry = _entry(node, group, "globalConfigValues")
        entry["scope"] = ["global" if s == "globalConfig" else "server" for s in scope]
        if node["requiresRestart"]:
            entry["restart"] = list(node["requiresRestart"])
        out.append(entry)
    order = list(config_labels.GROUPS)
    labels = list(labelled)
    out.sort(
        key=lambda e: (
            order.index(str(e["group"])),
            labels.index(str(e["name"])) if e["name"] in labelled else 0,
            str(e["name"]).lower(),
        )
    )
    return out


def _hidden(name: str, vetted: bool = False) -> bool:
    """``vetted``: labelled by hand, so a name that only looks like a secret is fine."""
    return (
        name in SECRET
        or name in INTERNAL
        or (_secret_like(name) and not vetted)
        or name.endswith("ExtraObjectClass")
        or name == "zimbraPreAuthKey"
    )


def _merged(*modules: ModuleType) -> SimpleNamespace:
    """Label sets as one (groups in order, "advanced" last)."""
    groups: dict[str, tuple[str, str]] = {}
    labels: dict[str, tuple[str, str, str]] = {}
    values: dict[str, tuple[str, str]] = {}
    for module in modules:
        for key, words in module.GROUPS.items():
            groups.setdefault(key, words)
        for name, words in module.LABELS.items():
            if name in labels:
                raise SystemExit(f"{name}: labelled twice")
            labels[name] = words
        for value, words in module.VALUES.items():
            values.setdefault(value, words)
    if "advanced" in groups:
        groups["advanced"] = groups.pop("advanced")
    return SimpleNamespace(GROUPS=groups, LABELS=labels, VALUES=values)


ACCOUNT_LABELS = _merged(feature_labels, policy_labels)


def _sorted(entries: list[dict[str, object]], labels: Any) -> list[dict[str, object]]:
    order = list(labels.GROUPS)
    names = list(labels.LABELS)
    entries.sort(
        key=lambda e: (
            order.index(str(e["group"])),
            names.index(str(e["name"])) if e["name"] in labels.LABELS else 0,
            str(e["name"]).lower(),
        )
    )
    return entries


def _check_values(entries: list[dict[str, object]], labels: Any) -> None:
    for e in entries:
        if e["name"] in labels.LABELS:
            for value in e.get("values", []):  # type: ignore[attr-defined]
                if value not in labels.VALUES:
                    raise SystemExit(f"{e['name']}: no words for the value {value}")


def accounts(defs: dict[str, dict[str, Any]]) -> list[dict[str, object]]:
    """Accounts and classes of service: one catalogue, ``scope`` says where."""
    labelled = ACCOUNT_LABELS.LABELS
    for name in labelled:
        node = defs.get(name)
        if node is None:
            raise SystemExit(f"{name}: not in the table")
        if node["deprecated"]:
            raise SystemExit(f"{name}: deprecated since {node['deprecatedSince']}")
        if node["type"] not in WIDE:
            raise SystemExit(f"{name}: type {node['type']} not handled")
    out = []
    for name, node in defs.items():
        classes = set(node["optionalIn"]) | set(node["requiredIn"])
        scope = []
        if classes & {"account", "mailRecipient"} and name not in policy_labels.ACCOUNT_ELSEWHERE:
            scope.append("account")
        if "cos" in classes and name not in policy_labels.COS_ELSEWHERE:
            scope.append("cos")
        hidden = (
            node["deprecated"]
            or node["immutable"]
            or node["type"] not in WIDE
            or _hidden(name, name in labelled)
            or name in policy_labels.ACCOUNT_INTERNAL
            or "ephemeral" in node["flags"]
        )
        if not scope or hidden:
            if name in labelled and (hidden or not classes & {"account", "mailRecipient", "cos"}):
                raise SystemExit(f"{name}: labelled but excluded")
            continue
        entry = _entry(
            node, labelled[name][0] if name in labelled else "advanced", "defaultCosValues"
        )
        entry["scope"] = scope
        out.append(entry)
    _check_values(out, ACCOUNT_LABELS)
    return _sorted(out, ACCOUNT_LABELS)


def _domain_labels(defs: dict[str, dict[str, Any]]) -> SimpleNamespace:
    """tools/domain_labels.py plus the labels of the global configuration for the
    attributes a domain may set too."""
    labels = dict(domain_labels.LABELS)
    for name, (group, it, en) in config_labels.LABELS.items():
        if name not in labels and "domain" in defs[name]["optionalIn"]:
            labels[name] = (domain_labels.CONFIG_GROUP.get(group, "advanced"), it, en)
    values = dict(config_labels.VALUES) | dict(feature_labels.VALUES) | dict(domain_labels.VALUES)
    return SimpleNamespace(GROUPS=domain_labels.GROUPS, LABELS=labels, VALUES=values)


def domain(defs: dict[str, dict[str, Any]]) -> list[dict[str, object]]:
    labels = _domain_labels(defs)
    for name in domain_labels.LABELS:
        if name not in defs or "domain" not in defs[name]["optionalIn"]:
            raise SystemExit(f"{name}: not a domain attribute")
    out = []
    for name, node in defs.items():
        if "domain" not in set(node["optionalIn"]) | set(node["requiredIn"]):
            continue
        hidden = (
            node["deprecated"]
            or node["immutable"]
            or node["type"] not in WIDE
            or _hidden(name, name in domain_labels.LABELS)
            or name in domain_labels.ELSEWHERE
            or name in domain_labels.INTERNAL
        )
        if hidden:
            if name in domain_labels.LABELS:
                raise SystemExit(f"{name}: labelled but excluded")
            continue
        group = labels.LABELS[name][0] if name in labels.LABELS else "advanced"
        out.append(_entry(node, group, "globalConfigValues"))
    labels.LABELS = {n: w for n, w in labels.LABELS.items() if any(e["name"] == n for e in out)}
    return _sorted(out, labels)


def write_locales(prefix: str, labels: Any, entries: list[dict[str, object]]) -> None:
    used = {v for e in entries for v in e.get("values", []) if e["name"] in labels.LABELS}  # type: ignore[union-attr]
    for lang, i in (("it", 0), ("en", 1)):
        path = LOCALES / f"{lang}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data = {k: v for k, v in data.items() if not k.startswith(f"{prefix}.")}
        for group, words in labels.GROUPS.items():
            data[f"{prefix}.group.{group}"] = words[i]
        for name, (_g, it, en) in labels.LABELS.items():
            data[f"{prefix}.{name}"] = (it, en)[i]
        for value, words in labels.VALUES.items():
            if value in used:
                data[f"{prefix}.v.{value}"] = words[i]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    defs = read_table(Path(sys.argv[1]))
    for prefix, labels, build, out in (
        ("feat", ACCOUNT_LABELS, accounts, ROOT / "diamante/modules/accounts/features.json"),
        ("cfg", config_labels, config, ROOT / "diamante/modules/servers/config.json"),
        ("dmn", _domain_labels(defs), domain, ROOT / "diamante/modules/domains/domain.json"),
    ):
        entries = build(defs)
        if prefix == "dmn":
            labels.LABELS = {
                n: w for n, w in labels.LABELS.items() if any(e["name"] == n for e in entries)
            }
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(entries, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        write_locales(prefix, labels, entries)
        print(f"{len(entries)} attributes -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
