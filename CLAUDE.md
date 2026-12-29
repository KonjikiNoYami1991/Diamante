# CLAUDE.md — Diamante

Diamante is an open-source desktop + CLI suite to **manage and check Carbonio mail servers**
(Zextras Carbonio, Zimbra-derived) through their official SOAP API (later REST/GraphQL).
It is published on GitHub, so everything must be generic, configurable and safe to share.

## Name, tagline and trademarks

- Project name: **Diamante** (package `diamante`, CLI command `diamante`, exe `Diamante.exe`).
- Tagline (README, GitHub description, About dialog): *"Management & health-check suite for Carbonio"*.
- "Carbonio" and "Zextras" must never be part of the project name, package name, exe name,
  icon or logo: they are trademarks of Zextras s.r.l. They may appear only descriptively
  ("works with Carbonio", "for Carbonio").
- Never use Zextras/Carbonio logos, colors or screenshots of their UI as branding.
- README footer and About dialog must include:
  *"Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of Zextras s.r.l."*
- Suggested GitHub topics: `carbonio`, `zimbra`, `mail-server`, `monitoring`, `sysadmin`, `python`.

## What Diamante is (and is not)

Diamante is a **console for administrators**, not a Carbonio client for end users. Its
users are the administrators of the Carbonio admin console, who already see everything:
Diamante aims to replace the admin web console and to add the smart, often-requested
functions the console lacks (who has access, comparisons, bulk changes from a model,
Doctor, history and forecasts, exports). Consequences:

- Features are administration tasks on directory objects (accounts, lists, resources,
  domains, COS, servers, queues), not reading or writing mail and calendars as a user.
- Delegated access to a mailbox is used only for an administration task the admin
  console would do on the user's behalf (e.g. shares, signatures, an export asked for by
  the organisation), always inside a confirmed, audited step; never to browse a mailbox
  "as the user" beyond that task.
- When a feature request sounds like a mail/calendar client feature, ask the maintainer
  how it serves administrators before building it.

## Golden rules (never break these)

1. **Nothing environment-specific is hardcoded.** No hostnames, domains, ports, paths, usernames,
   org names. Every value comes from a saved profile or from the UI/CLI.
   - Defaults allowed only as *suggestions* in the "new profile" form (e.g. user port 443,
     admin port 6071 / 7071) and must be editable.
2. **No secrets on disk in clear text.** Passwords and tokens live only in the OS keyring
   (`keyring` lib → Windows Credential Manager / macOS Keychain / Secret Service).
   Config files never contain them. Auth tokens stay in memory only.
   A profile may also **not save** its password (like FileZilla's "Ask for password",
   maintainer's choice 2026-12-11): it is asked once and kept in memory for the session
   only (`secrets.require_password` → keyring, then the session, then the installed
   asker: `diamante/qt/password.py` in the GUI, a terminal prompt in the CLI).
3. **No personal names** of the maintainer anywhere: code, comments, metadata, exe version info,
   README, LICENSE copyright line → use the placeholder `Diamante contributors`.
4. **Read-only by default.** Every write/destructive action (delete, lock, password reset,
   queue purge, delegated access…) requires: an explicit "write mode" toggle in the profile,
   a confirmation dialog showing exactly what will change, and a dry-run option.
   Every write action is recorded in a local audit log (who/when/what/target/result).
5. **Logs never contain secrets.** Redact `authToken`, `password`, `csrfToken`, cookies and
   `Authorization` headers before anything is logged or shown in debug views.
6. **TLS validation on by default.** Per-profile options: verify (default), custom CA bundle path,
   or insecure (shows a permanent red warning badge; intended for labs only).
7. **No PowerShell, no code generated or compiled at runtime, no `-ExecutionPolicy Bypass`.**
   The target environment runs an EDR/MDR: avoid anything that looks like a dropper.
8. Never break what already works: small, reviewable changes; run tests before each commit.

## Tech stack

- Python 3.12+, `requests`, `PySide6-Essentials` (Qt GUI; no QtCharts/WebEngine), `keyring`, `platformdirs`, `pydantic` (config
  models), `typer` (CLI), `openpyxl` + `reportlab` (reports), `dnspython` (Doctor DNS checks,
  system resolver), `sqlite3` from the standard library (local history), `pytest` + `responses`
  (tests). Charts are drawn with QPainter (`diamante/qt/charts.py`); no plotting
  library.
- Packaging: PyInstaller `--onefile --noconsole` (GUI) + a console build for the CLI,
  with icon and Windows version info generated from `diamante/__init__.py::__version__`;
  Linux AppImage and macOS app bundle from the onedir build (M18).
- Cross-platform where cheap (Windows is the primary target, Linux/macOS must at least run from source).
- Code, identifiers, comments, docstrings, commit messages: **English**.
  UI strings via i18n files (`locales/it.json`, `locales/en.json`); default language Italian,
  selectable in settings.

## Architecture

```
diamante/
  core/
    soap.py          # SoapClient: JSON SOAP (_jsns), auth, token refresh, csrf, retries, timeouts
    auth.py          # user AuthRequest (urn:zimbraAccount) + admin AuthRequest (urn:zimbraAdmin)
    errors.py        # parse SOAP faults (Fault.Detail.Error.Code) into typed exceptions
    profiles.py      # profile CRUD, pydantic models, import/export (without secrets)
    secrets.py       # keyring wrapper + passwords typed this session (memory only)
    audit.py         # append-only JSONL audit log of write actions
    role.py          # who is signed in: global / delegated admin / user, effective rights
    i18n.py          # t(key) for the interface, tr("English text") for errors, checks, CLI help
    attrcat.py       # attribute catalogues (features.json, domain.json, config.json): labels, values
    tables.py        # export a table as shown to XLSX/CSV (cells always text, never formulas)
  modules/           # one package per feature, each exposes: info, required rights, GUI tab, CLI cmds
    health/          # CheckHealth, GetServiceStatus, GetServerStats, GetMailQueueInfo, GetQuotaUsage
    audit_reports/   # inactive accounts, delegations/grants, shares, DL membership → XLSX/PDF
    accounts/        # lifecycle: create, modify, aliases, COS, DLs, lock, offboarding wizard,
                     # automatic reply, forwarding, send rights, mailbox access
                     # (shares.py; qt_mail.py: card tabs; features.py + features.json
                     # from tools/attr_catalog.py: settings and policies tab, scope
                     # account / cos; tools/policy_labels.py);
                     # also the person card
                     # (other side via reverse/, open mailbox, sessions on request)
    onboarding/      # new employee from a template (per-profile JSON store, one plan)
    logins/          # logins and lockouts: locked/expiring/inactive, sessions, unlock,
                     # end web sessions, `check lockouts`
    domains/         # domains and classes of service (settings / policies forms: forms.py,
                     # plans.py; ModifyDomain / ModifyCos): accounts by COS
                     # (CountAccount), account limits, who uses a COS, `check domain-limits`;
                     # "All settings" tabs (domain.json, tools/domain_labels.py);
                     # create / delete; directory.py + qt_directory.py: checks of
                     # external authentication and GAL, certificate, GAL sync accounts
    servers/         # global configuration and servers: settings tree from config.json
                     # (tools/attr_catalog.py), ModifyConfig / ModifyServer plans;
                     # volumes.py + qt_volumes.py: storage volumes of the connected server
    admins/          # administrators: GetAllAdminAccounts, give / take away global
                     # administration (the only place that sends zimbraIsAdminAccount)
    reverse/         # reverse searches from a person: can open (grants, shares received by
                     # walking GetShareInfo per mailbox), can send for, forwarded by, appears in
    lists/           # distribution list card: create/delete, members, aliases, properties
    resources/       # calendar resources (rooms, equipment): card, create/modify/delete
    signatures/      # templated institutional signatures pushed to many accounts
    queue/           # GetMailQueue / MailQueueAction / MailQueueFlush
    mailbox/         # browse/search/export a mailbox (Search, GetMsg, GetFolder)
    watcher/         # WaitSet-based real-time processing of a mailbox (e.g. certified mail)
  qt/                # PySide6 app shell: sidebar, themes (WCAG AA tested), palette, dialogs,
                     # page.py (module page base, tables + right-click menu), plans.py,
                     # charts.py (QPainter), navigation.py (sidebar groups), home.py
                     # (Overview), attrtree.py (settings tree of a catalogue),
                     # browser.py (list beside an object card), dialogs.py (base and
                     # helpers of every dialog: owner window, modality, Esc, focus),
                     # card.py (object card, CardStart), search.py (search
                     # as you type in the top box), password.py (asks a password
                     # that is not saved, from any thread), objects.py (the same
                     # actions for every object: Compare…, Duplicate…, PickDialog),
                     # tabs.py (SectionTabs: the sections of a card, a list on its
                     # left, grouped where many; ReflowArea fits a section to the
                     # card: columns stacked, then form labels above the fields)
  cli/               # `diamante` CLI; check commands return monitoring exit codes
tests/
docs/
```

- Modules are discovered from a registry; the GUI shows a tab only if the module is enabled
  in the profile and the logged-in account has the needed rights.
- All SOAP calls go through `SoapClient`; no module builds HTTP requests by itself.
- Qt interface design (maintainer): professional but simple — functions easy to reach,
  well divided and nested where useful (grouped sidebar, object cards with sub-tabs,
  action bars, right-click menus, global search, command palette). Window shell
  (maintainer 2026-12-19, "like a real desktop program", inspired by the layout of
  admin consoles, never by Zextras branding): coloured top bar with search and "New",
  primary bar of sections (icons from `qt/icons.py` + words), secondary bar with the
  section's pages, breadcrumb above the page. **Every action that
  changes Carbonio shows the confirmation dialog**, whatever started it (button,
  context menu, shortcut, palette), with dry run, write mode and audit log. Status is
  always icon + words; contrast WCAG AA (tested); every control keyboard-reachable
  with an accessible name.
- GUI of a module: `qt.py` is its page (`qt_factory`), a subclass of
  `diamante.qt.page.ModulePage`
  (background work via `start`, one reused login via `client()`, `make_dry_run()`,
  `confirm_and_run()`; account plans via `diamante.qt.plans.PlanRunner`). Pages call
  `app.remember(kind, name)` / `app.register_opener(...)` for "recently used". Use
  an object card where an object is shown, right-click menus via `set_tree_menu`,
  `quick_actions()`, grouped results via `add_group` with problems marked by `mark`
  (always words too, never colour alone), and write a headless test in
  `tests/test_qt_modules.py`; examples: `health`, `queue`, `accounts`, `bulk`,
  `mailbox`. A page with long-running work (e.g. `watcher`) stops it in `shutdown()`,
  called when the window closes or is rebuilt.
- Page layout agreed in the M19 page review (keep new pages the same):
  - an object card starts its action bar with `card.add_object_actions(app, kind, name)`
    (Compare…, Duplicate…); a page that can copy its objects calls
    `app.register_duplicator(kind, MODULE_ID, self.duplicate)`; lists of objects give
    `diamante.qt.objects.object_entries` as their right-click menu (maintainer
    2026-12-29: search, compare and copy must be reachable from wherever an object is);
  - a page that writes puts Dry run and the short read-only warning in
    `ModulePage.write_bar(hint_key)` at the bottom (full text in the tooltip);
  - plan results go in `ModulePage.results_box()`, hidden while empty, with Clear;
  - every object card lists its sections down its left side (`card.add_tab`, headings
    with `card.add_tab_group` where there are many); a section must fit beside that
    list at 1280 px: forms as `QFormLayout` (they reflow), short rows of buttons;
  - a list beside a card calls `keep_in_width(tree)` (`qt/page.py`): it never scrolls
    sideways, `fit_columns` fits it again after a fill;
  - an empty object card uses `CardStart` (hint + recently opened, favourites first);
  - "how to start" hints are placeholders or the status line, never fake content in a
    text box; sentences use `ReadOnlyText(prose=True)`, data stays monospaced;
  - values in words (maintainer 2026-12-15): in the GUI and in the CLI text output show
    labels instead of attribute names, names instead of ids, Yes/No, sizes, durations
    and the meaning of codes (e.g. `domains/text.py`, `compare/words.py`); raw values only in "all
    attributes" views, `--json` and exports meant for machines;
  - the active profile is changed only from Menu → Profiles (no profile drop-down in
    the top bar); profile choosers inside a page (Bulk, Compare) only when more than
    one profile is saved.

## Carbonio SOAP facts (verify details against the official docs before relying on them)

- Docs: https://docs.zextras.com/carbonio/html/develop/toc.html
  and https://docs.zextras.com/apidoc/api-reference/index.html (frames; service summaries at
  `.../zimbraAccount|zimbraMail|zimbraAdmin/service-summary.html`).
- User/mail endpoint: `https://<host>[:<user_port>]/service/soap/`
- Admin endpoint: `https://<host>:<admin_port>/service/admin/soap` (admin port is per-profile).
- JSON body: `{"Header": {"context": {"_jsns": "urn:zimbra", "authToken": "..."}}, "Body": {"XxxRequest": {"_jsns": "urn:zimbraMail", ...}}}`
- `AuthRequest` returns `authToken` + `lifetime`; handle expiry by re-authenticating once
  (credentials re-read from keyring) and retrying the original call.
- Before implementing any request, read its page in the API reference and write a test
  with a recorded/mocked response. Do not invent attributes.

## Documentation sources (re-check them at every update)

Official sources Diamante relies on. **At every milestone / release, before changing code,
re-read the pages of the requests and attributes the change touches, and check the API
reference version shown in the page title (last checked: Carbonio SOAP API Reference
4.36.3) for changes**: renamed or removed requests/attributes, new required fields, changed
rights, changed authentication. Record what changed in CHANGELOG and ROADMAP (open points);
if a change breaks an existing feature, stop and ask before adapting it.

- Developer guide (overview, endpoints, JSON SOAP):
  https://docs.zextras.com/carbonio/html/develop/toc.html
- Authentication (SOAP, REST, GraphQL):
  https://docs.zextras.com/carbonio/html/develop/api-authentication/toc.html
  - https://docs.zextras.com/carbonio/html/develop/api-authentication/soap-api-auth.html
  - https://docs.zextras.com/carbonio/html/develop/api-authentication/rest-api-auth.html
  - https://docs.zextras.com/carbonio/html/develop/api-authentication/graphql-api-auth.html
- SOAP API reference (frames): https://docs.zextras.com/apidoc/api-reference/index.html
  - Service summaries: `https://docs.zextras.com/apidoc/api-reference/<service>/service-summary.html`
    with `<service>` = `zimbraAdmin`, `zimbraAccount`, `zimbraMail`.
  - One page per request: `https://docs.zextras.com/apidoc/api-reference/<service>/<Command>.html`
    (e.g. `zimbraAdmin/SearchDirectory.html`).
- Directory attributes (names, types, defaults):
  https://docs.zextras.com/carbonio/html/attrs/toc.html and https://docs.zextras.com/attr/index.html
  (data: https://docs.zextras.com/attr/attrs.js, input of `tools/attr_catalog.py`; last
  checked: 5.5.0)
- All API references (REST included, e.g. the Storage Quota API):
  https://docs.zextras.com/carbonio/html/develop/api-reference.html
- Admin guide (account status, quota and other concepts shown in the UI):
  https://docs.zextras.com/carbonio/html/ (e.g. `adminpanel/domains/account_status.html`,
  `adminpanel/domains/account_quota.html`)
- CLI reference (only to understand behaviour; Diamante never runs these commands):
  https://docs.zextras.com/carbonio/html/cli_commands/toc.html
- Mail DNS standards used by the Doctor: SPF RFC 7208 (https://www.rfc-editor.org/rfc/rfc7208),
  DMARC RFC 7489 (https://www.rfc-editor.org/rfc/rfc7489), DKIM RFC 6376
  (https://www.rfc-editor.org/rfc/rfc6376), null MX RFC 7505
  (https://www.rfc-editor.org/rfc/rfc7505).
- `dnspython` documentation (when upgrading it): https://dnspython.readthedocs.io/

Requests currently used (re-check each page when it changes or before touching its code):

- `urn:zimbraAdmin`: AddAccountAlias, AddDistributionListAlias,
  AddDistributionListMember, Auth, CheckAuthConfig, CheckGalConfig, CheckHealth,
  CopyCos, CountAccount, CreateAccount, CreateCalendarResource, CreateCos,
  CreateDistributionList, CreateDomain, CreateGalSyncAccount, CreateVolume,
  DelegateAuth, DeleteAccount, DeleteCalendarResource, DeleteCos,
  DeleteDistributionList, DeleteDomain, DeleteGalSyncAccount, DeleteVolume, GetAccount,
  GetAccountMembership, GetAllAdminAccounts, GetAllCalendarResources, GetAllConfig,
  GetAllCos, GetAllDistributionLists, GetAllDomains, GetAllEffectiveRights,
  GetAllServers, GetAllVolumes, GetCalendarResource, GetCos, GetDataSources,
  GetDistributionList, GetDomain, GetDomainCert, GetGrants, GetMailQueue,
  GetMailQueueInfo, GetMailbox, GetQuotaUsage, GetServer, GetServerStats,
  GetServiceStatus, GetSessions, GetShareInfo, GetVersionInfo, GrantRight,
  MailQueueAction, MailQueueFlush, ModifyAccount, ModifyCalendarResource, ModifyConfig,
  ModifyCos, ModifyDistributionList, ModifyDomain, ModifyServer, ModifyVolume, ReIndex,
  RecalculateMailboxCounts, RemoveAccountAlias, RemoveDistributionListAlias,
  RemoveDistributionListMember, RenameAccount, RenameCalendarResource, RenameCos,
  RenameDistributionList, RevokeRight, SearchDirectory, SetCurrentVolume, SetPassword,
  SyncGalAccount, VerifyCertKey.
- `urn:zimbraAccount`: Auth, CreateSignature, EndSession, GetInfo, GetPrefs,
  GetSignatures, GetVersionInfo, ModifyPrefs, ModifySignature.
- `urn:zimbraMail`: CreateWaitSet, DestroyWaitSet, FolderAction (grant / !grant only),
  GetFolder, GetFreeBusy, GetMsg, Search, WaitSet.

- REST (`SoapClient.get_json`, `ZM_ADMIN_AUTH_TOKEN` cookie), Storage Quota API
  1.0.0-BETA, GET only: `/admin/quota/accounts/{id}`, `/admin/quota/cos/{id}`,
  `/admin/quota/config/domains/{id}`
  (https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html).

When a request is added or removed, update this list and `docs/SOURCES.md` (public page
with a link per request, checked by `tests/test_sources.py`) in the same commit.

## Settings / profiles

- Stored in `platformdirs.user_config_dir("Diamante")/profiles.json`
  (portable mode: `./diamante-data/` next to the exe if a `portable.flag` file exists).
- Profile fields: name, host, user_port, admin_port, use_admin (follows the detected
  role: detected_role, role_checked_at, role_domains, role_all_domains; a delegated
  admin's domain lists are filtered by `core/scope.py`), username, tls_mode,
  ca_bundle_path, timeout, write_mode_enabled, enabled_modules, language, theme,
  thresholds (quota %, queue length, Doctor and forecast days…), report output folder, DKIM
  selectors, DNS servers for the Doctor (IP addresses; empty = this computer's DNS),
  quota_api_url (Storage Quota API; empty = admin port), history retention (days).
- Import/export profiles as JSON **without** secrets, so they can be shared.
- First run: wizard → create profile → "Test connection" (auth + GetVersionInfo) → save.

## Monitoring CLI contract

`diamante check <health|queue|quota|services|doctor|cert|dns|forecast|lockouts|domain-limits> --profile NAME [--warn N --crit N] [--json]`
Exit codes: 0 OK, 1 WARNING, 2 CRITICAL, 3 UNKNOWN; one-line summary on stdout
(Nagios-style, works with RMM/monitoring tools). No GUI imports in the CLI path.

## Repo hygiene

- `.gitignore`: venvs, build/, dist/, *.spec outputs, `diamante-data/`, any `profiles*.json`,
  logs, reports, `.env`.
- Never commit real hostnames, mailbox content, exports, screenshots with real data.
  Test fixtures use `example.org` / `mail.example.org`.
- README.md + README.it.md, LICENSE (ask the maintainer which one before adding),
  CHANGELOG, CONTRIBUTING, SECURITY.md (how to report vulns, scope of delegated access).
- GitHub Actions: lint (ruff), tests (pytest) on push/PR; on tags, builds for Windows
  (exe + onedir zip), Linux (x86_64 AppImage) and macOS (arm64 app bundle zip), not
  code-signed, attached to the Release with one `SHA256SUMS.txt` (manual "Run workflow":
  trial build, nothing published).

## Workflow for Claude

- Work milestone by milestone (see `docs/ROADMAP.md`). Plan first, then implement.
- At every update, consult the "Documentation sources" above for changes affecting the
  requests and attributes involved, before writing code.
- After each milestone: tests green, ruff clean, update CHANGELOG + README, propose a commit.
- When the docs are unclear about a request/attribute: stop and ask, don't guess.

## Working agreements (every session, local or cloud)

This repository is the only shared state: a new session (on another PC or in the cloud)
must be able to continue from it alone. Keep it that way.

- **What is left to do**: `TODO.md` (short checklist, the first thing to read; tick
  items in the same commit as the work). Details stay in `docs/ROADMAP.md`.
- **Where we are**: `docs/ROADMAP.md`. The current milestone has a **Progress** list
  (done ✅ / next steps) and its agreed **Decisions**; open questions are in the "Open
  points" table. Update them in the same commit as the work. `CHANGELOG.md`
  `[Unreleased]` lists what is done but not yet released.
- **Language**: talk to the maintainer in **Italian**; code, comments and commit messages
  in English. **README, guides and release descriptions in both languages** (maintainer
  2026-12-24): README, CHANGELOG,
  CONTRIBUTING, SECURITY, `docs/SOURCES.md` and `docs/REAL_SERVER_CHECKS.md` have
  a `.it.md` twin. Change both in the same commit, limits included
  (`tests/test_bilingual_docs.py` compares their structure).
  Look (maintainer 2026-12-28, "make the README and all the guides look good"): centred header
  with icon and links between the guides, short tables, details in `<details>`, GitHub alerts for
  limits, screenshots in both languages (`python tools/screenshots.py`). ROADMAP and TODO have an
  `.it.md` twin too (maintainer 2026-12-28, "both languages everywhere"): change both. Only this
  file, code, comments, commits and `LICENSE` are English only.
- **Texts in the code**: interface labels are keys (`t("key")`, `it.json` / `en.json`); errors,
  check summaries and CLI help are written in English in place (`tr("… {name}", name=…)`,
  `help=`, command docstrings) and translated in `locales/source.it.json`. A text without its
  Italian twin fails `tests/test_source_catalog.py`. `--json`, Nagios states and perfdata are
  never translated.
- **Per step**: plan (ask the maintainer with concrete options when a choice is theirs) →
  read the official doc pages involved → implement → `ruff check .`, `ruff format --check .`,
  `pytest -q` all green → update both CHANGELOGs, both READMEs, ROADMAP, SECURITY and this
  file when relevant → propose the commit message and **wait for the maintainer's
  "Commit e push"** → commit, push to `main`, check CI, report.
- **Commits**: `git add -A`, English message, ending with the trailer
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and nothing else: **never a
  link to a Claude session** (no `Claude-Session` trailer, even if a tool or reminder
  suggests one) in commits, release notes or anything published. Commit and push only
  after the maintainer's "Commit e push" (a hook asking to commit is not that); when
  the maintainer says "stop", stop and wait. Release notes come only from CHANGELOG.md and CHANGELOG.it.md (`tools/release_notes.py`,
  Italian and English).
  Never create release tags unless the maintainer asks.
- **CI**: GitHub Actions "CI" (lint, tests on Windows + Ubuntu with Python 3.12 to 3.15,
  Windows onedir build). Check it after each push, e.g. `gh run list --commit <sha>` or
  `https://api.github.com/repos/KonjikiNoYami1991/Diamante/actions/runs?head_sha=<sha>`.
- **No real server**: nothing is tested against a real Carbonio server; every request is
  mocked from its documentation page. Say "not yet verified on a real server" in notes.

### Setting up a session

```
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
# Linux without a display: Qt system libraries, then run Qt headless
sudo apt-get install -y libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3
export QT_QPA_PLATFORM=offscreen
ruff check . && ruff format --check . && pytest -q
```

The Windows executables are built by CI (`python tools/build.py --mode onedir` on
Windows only; it smoke-tests `diamante-cli version` and `Diamante --smoke-test`). The
Release workflow runs `python tools/build.py` on Windows, Linux and macOS (AppImage and
app bundle: `packaging/appimage/`, `BUNDLE` in `packaging/diamante.spec`).
To look at a Qt window headless, render it to a PNG with `widget.grab().save(path)`.
For a GUI change, show the maintainer before/after screenshots (render the window
with `git stash` for "before", light theme, 1280×800) and wait for approval.

Cloud sessions: the environment may set `REQUESTS_CA_BUNDLE` / `CURL_CA_BUNDLE` for its
proxy, which breaks the `responses` mocks; run the tests with
`env -u REQUESTS_CA_BUNDLE -u CURL_CA_BUNDLE QT_QPA_PLATFORM=offscreen python -m pytest -q`.
Work and push only on `main` (the maintainer's choice), also when the session has its
own branch.
