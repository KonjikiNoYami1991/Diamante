# TODO

**English** · [Italiano](TODO.it.md)

Short checklist of what is left to do, in order. Details, decisions and open questions
are in [docs/ROADMAP.md](docs/ROADMAP.md); what is done but not released is in
[CHANGELOG.md](CHANGELOG.md) (`[Unreleased]`). Tick an item in the same commit as the
work.

## Done: M19 (v1.2.0)

- [x] Close M19: version 1.2.0 (CHANGELOG, ROADMAP, README; no tag unless asked)

### Password not saved (like FileZilla's "Ask for password")

Decided 2026-12-11: asked once, kept in memory for the session only.

- [x] Core: `secrets.require_password` → keyring, then this session, then the asker;
      `secrets.remember_session` / `forget_session`; GUI asker callable from any thread
      (`diamante/qt/password.py`); tests (`tests/test_secrets_session.py`).
- [x] GUI: install the asker in the main window; forget the typed passwords when the
      active profile changes; role detection once the password is typed (nothing is
      asked at start: the Overview says to press Refresh).
- [x] Profile form: "Save the password in the system keyring" check box (on for new
      profiles); unticked → the keyring entry is deleted, the typed password kept for
      the session; Test connection works with it.
- [x] CLI: ask in the terminal; without a terminal, `check` commands exit UNKNOWN (3)
      saying the password must be saved; `diamante profile forget-password NAME`.
- [x] README (EN + IT), SECURITY.md, CHANGELOG, ROADMAP.

### Profile choosers

Decided 2026-12-11: the active profile is changed from Menu → Profiles only.

- [x] Top bar: the profile drop-down becomes a label with the active profile's name.
- [x] Menu → Profiles: "Use this profile" button; the active profile marked in the list.
- [x] Bulk operations and Compare: profile menus shown only when more than one profile
      is saved.

### Page review (19e), page by page with before/after screenshots

- [x] Overview, Account, Lists, Resources, Mail queues, Logins and lockouts
- [x] Health, History, Doctor, Onboarding, Bulk operations, Signatures, Mailbox
- [x] Watcher (Sorveglianza)
- [x] Calendars (Agende)
- [x] Compare (Confronta): the From/To dates are cut ("-12-11")
- [x] Domains and classes of service: columns cut, empty space on the right
- [x] Who has access
- [x] Reverse searches
- [x] Find
- [x] Reports
- [x] Limit a delegated admin's domain lists to its domains (ROADMAP open point 5)

## Done: v1.3.0

- [x] Desktop console window, forms for accounts, domains, classes of service, servers and
      global configuration, unified quota read only, sources page (see CHANGELOG)
- [x] Packages with Python 3.14, tests on 3.12 to 3.15, GitHub Actions updated

## Done: v1.4.0, everything the admin console does

Maintainer 2026-12-27: "carry on, complete the project". Gap list from the official admin
panel guide in docs/ROADMAP.md ("After 1.3.0 — console parity").

- [x] Every setting of domains (All settings tab, `domains/domain.json`), classes of service
      and accounts (wider `accounts/features.json`); window for many values and long texts
- [x] Create, copy, rename, delete domains and classes of service
- [x] Domain: test LDAP/AD authentication (CheckAuthConfig), CheckGalConfig, GAL sync
      accounts, certificate read (GetDomainCert)
- [x] Domain certificate: upload (VerifyCertKey, then ModifyDomain of
      zimbraSSLCertificate / zimbraSSLPrivateKey) and removal (maintainer 2026-12-28)
- [x] Servers: storage volumes (of the server the profile connects to)
- [x] Administrators page (list; give / take away global administration). Delegated
      roles: no documented API (CLI only)
- [x] Rename of lists and resources
- [x] Mailbox maintenance on the account card (GetMailbox, RecalculateMailboxCounts,
      ReIndex)
- [x] Dynamic lists: create with the members rule, change the rule

Left open, each needs the maintainer or a documented API:

- [ ] System retention policies (the admin guide names them only for classes of
      service and Backup; `lifetime` format not stated: ask before building), FlushCache
- [ ] SAML configuration: left out (maintainer 2026-12-28) until its official page says how to
      authenticate the calls
- [ ] Bind passwords of external LDAP (write-only field, never shown)

## Done: v1.4.1, Italian and English everywhere

- [x] Changelog, ROADMAP and TODO in both languages; command line, errors and check results
      in the language of the settings

## Done: v1.5.0, find, compare, copy from anywhere; a more polished look

Maintainer 2026-12-29: "it works and is full of functions, but searching, comparing or copying a
user or any object is hard to reach; smart and convenient functions; a more modern look".

- [x] Compare… and Duplicate… on every card and right-click menu; resources and domains compared
- [x] Duplicate an account, a list, a resource (class of service: already there)
- [x] One search box for objects, pages and actions; "Search and compare" section
- [x] Overview with start cards; new look; card sections that wrap; forms that reflow
- [x] Duplicate a domain (settings only; never status, host names, certificate, keys, passwords;
      outside directory on request: the maintainer may change this choice)
- [x] Values in words in the Compare table, CLI text and report (technical names on request)
- [x] Lists beside a card: columns kept inside the width, no sideways scroll bar
- [x] Every object card: sections as a list on the left (grouped where many); forms that put
      labels above the fields when the card is narrow

## Later

- [ ] Verify the "→ verify on a real server" open points of the ROADMAP on a real
      Carbonio server (only a few reads have been tried so far): read-only checks in
      [docs/REAL_SERVER_CHECKS.md](docs/REAL_SERVER_CHECKS.md).
- [ ] 2FA / TOTP sign-in (ROADMAP open point 2): needs a documented flow and the
      maintainer's decision.
- [ ] Unified quota (Carbonio 26.06+): read only in the cards (ROADMAP open point 30);
      confirm port, path and unit on a real server, then ask the maintainer about writing.
