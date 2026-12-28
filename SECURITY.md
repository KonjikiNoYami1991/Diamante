<p align="center"><img src="diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Security policy</h1>

<p align="center"><em>How your data is protected, and how to report a problem</em></p>

<p align="center"><b>English</b> · <a href="SECURITY.it.md">Italiano</a></p>

<p align="center">
  <a href="README.md">Home</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="docs/REAL_SERVER_CHECKS.md">Real server checks</a> ·
  <a href="docs/SOURCES.md">Official sources</a> ·
  <b>Security</b> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

---

## Reporting a vulnerability

> [!IMPORTANT]
> **Do not open a public issue** for a security problem.

Use GitHub's
"Report a vulnerability" button (private security advisory) on this repository.
Include the affected version, steps to reproduce and the impact. We aim to acknowledge
reports within 7 days.

Never include real hostnames, credentials, tokens or mailbox content in a report:
reproduce with `example.org` placeholders.

## Supported versions

Only the latest release receives security fixes.

## Security model

### Passwords, tokens and keys

- **Keyring only.** Passwords are stored only in the OS keyring; profile files and exports never contain
  secrets, and importing a file that contains secret fields is refused.
- **Password not saved.** A profile may not save its password at all: it is then asked once (GUI dialog or
  terminal prompt, on stderr) and kept in process memory only, never in the keyring or
  on disk; the GUI forgets it when another profile becomes active, and it is gone when
  Diamante closes. Without a terminal it cannot be asked: the command fails (`check`
  commands report UNKNOWN).
- **Tokens in memory.** Auth tokens live in memory only and are redacted (together with passwords, CSRF tokens,
  cookies and `Authorization` headers) from logs and debug output.
- **Secrets of the directory.** Secrets kept in the Carbonio directory (the bind password of an external LDAP,
  pre-authentication keys) are never editable, are masked in *All attributes* and in logs,
  and a password typed to try a domain's external authentication or address book is used
  for that one request and then forgotten.
- **Certificate keys.** A domain certificate is uploaded from PEM files on your computer: the private key is read
  into memory, sent to the server only after you confirm, and never shown, logged, written
  to the audit log or saved by Diamante. A key protected by a password is refused.
- **Account passwords.** Passwords set or generated for accounts are sent only in the request body (redacted
  from logs), never stored, and a generated one is shown once to the operator.

### Connection and program

- **TLS verified.** TLS certificate validation is on by default. "Insecure" mode exists for labs only and is
  always flagged with a red warning.
- **Role detection.** Role detection signs in with the profile's own password, first on the admin port
  (admin `AuthRequest`) and, if refused, on the user port: a user account's password is
  therefore also sent to the admin port of the same host (TLS as configured in the
  profile). It reads only the account itself and its own effective rights, changes
  nothing, keeps the tokens in memory and drops them at once; `diamante whoami` prints
  no token or password. The role decides which pages are offered, never what the server
  allows: the server still checks every request. Likewise, limiting a delegated admin's
  domain lists to its own domains is a view in Diamante, not a protection.
- **No generated code.** No code is generated or compiled at runtime; no shell or PowerShell is invoked.

### Changes to the server

- **Read-only by default.** The application is read-only by default. Write actions require an explicit per-profile
  write mode, a confirmation listing the exact changes, a dry-run option, and are recorded
  in a local append-only audit log.
- **Creation and deletion.** Creating, renaming and deleting domains and classes of service, storage volumes, mailbox
  maintenance and giving or taking away global administration are confirmed, audited steps
  too. A deletion asks to type the name and is refused while the object is in use; global
  administration is never taken from the account Diamante is signed in with, nor from the
  last global administrator.
- **Settings.** Domains and classes of service, and Servers and configuration, change only the settings
  edited in a form (`ModifyDomain`, `ModifyCos`, `ModifyServer`, `ModifyConfig`), inside a
  confirmed, audited step; the rest is only read. Secrets, keys and certificates of servers
  and global configuration are left out. Nothing is stored on disk except the audit log and
  what the operator exports.
- **Bulk changes.** The Bulk module writes only after write mode, a confirmation listing every step of
  every plan, and records each step in the audit log (dry runs too). It never writes
  identity, system or secret attributes (deny-list, checked again when each request is
  built) and never copies secrets: they are not even read into an alignment. Aligning
  calendar shares opens the receiver's mailbox through delegated access, inside the
  audited step. Passwords of cloned accounts are typed or generated, never stored, and a
  generated one is shown once.
- **Deleted lists.** Deleting a distribution list cannot be undone by Diamante: the audit log entry keeps the
  list's members, aliases and owners (personal data, same policy as reports) so it can be
  recreated by hand.
- **Send rights.** "Send as" / "send on behalf of" rights let another person send mail with the account's
  address: they are granted only by name to a single user, after the usual confirmation,
  and every grant and removal is in the audit log. Hidden forwarding
  (`zimbraMailForwardingAddress`) is not shown to the user: the account card shows it.
- **Logins and lockouts.** Logins and lockouts reads login data (last login, failed logins, lockout time,
  password change date, open sessions) only to show it; nothing is stored on disk except
  what the operator exports. Unlocking an account changes only its status and empties
  the two lockout attributes, inside a confirmed, audited step. Ending a user's web
  sessions opens delegated access to that mailbox only to send `EndSession`, inside the
  confirmed, audited step.
- **Resources.** Resources (rooms, equipment) are created without a password: Diamante never sends
  one. Deleting a resource keeps its type, properties and aliases in the audit log
  (never its password hash).

### Functions that only read

- **Reverse searches.** Reverse searches are read-only. Finding the folders shared with a person asks every
  mailbox of the person's domain (every domain only when chosen) for its shares with the
  admin `GetShareInfo` request, one request per mailbox, without delegated access and
  without opening any mailbox; the results (who can open what) are shown, not stored.
  On the account card this walk runs only when asked. "Open mailbox" on the card only
  goes to the Mailbox page, whose delegated access keeps its write mode, confirmation
  and audit entry; open sessions are read (`GetSessions`) only when asked.
- **Comparisons.** Comparisons read directory objects with read-only calls. Values of secret attributes
  (password hashes, keys, two-factor secrets) are replaced by a keyed digest as soon as
  they are read: they are never shown, logged or exported, only reported as "same" /
  "different". The digest key is random and kept in the OS keyring, never on disk.
- **Find.** The Find module only reads the directory. Text typed by the user is escaped before it is
  placed in an LDAP filter, so it cannot change the filter (no wildcard or filter
  injection).
- **Doctor.** The Doctor only reads. Its certificate check opens a TLS connection to the profile's
  host and ports without validation only to read the certificate, sends nothing on it, and
  checks trust separately with the profile's TLS settings. Its DNS checks send the names
  of your domains (and DKIM selectors) to the DNS resolver configured on this computer,
  or to the DNS servers set in the profile or with `--dns-server`; no public resolver is
  built in. A public resolver chosen there learns which domains and selectors are asked.
- **Calendar events.** Comparing calendar events reads other people's calendars: like the mailbox module it
  needs an admin profile in write mode, a confirmation listing every calendar and the
  date range, and leaves one audit entry per calendar. Free/busy uses no delegated access.

### Data kept on your computer

- **Audit reports.** Audit reports (XLSX/PDF) contain personal data and are written only to the folder the user
  chooses. Values read from the server are stored as plain text cells (never as formulas).
- **Table exports.** Table exports (right-click → Excel / CSV) follow the same rules: written only where the
  user chooses, every cell plain text (CSV cells that could start a formula are prefixed
  with `'`); they hold whatever the table shows, so treat them like reports.
- **Snapshots.** Snapshots are written to the local config folder. They contain directory data
  (attributes, members, shares) but no secret values and no mailbox content: keep them
  under the same policy as reports.
- **Recent objects.** The Qt interface keeps, per profile, the names of recently used objects and of
  favourites in `<config>/recents/<profile id>.json` (e.g. account addresses): no
  attribute, secret or mail content; the list can be cleared from the command palette.
- **History.** The History module stores, in `<config>/history/<profile id>.sqlite3`, queue sizes,
  service counts and the used / quota bytes of each mailbox (account names included): no
  secret and no mail content, but personal data, kept under the same policy as reports
  and pruned after the profile's retention.
- **Onboarding templates.** Onboarding templates are stored per profile in `<config>/onboarding/<profile id>.json`
  and in the JSON files the user exports: domain, patterns, class of service, lists,
  attributes, signature and shared mailboxes, never a password or a secret attribute
  (refused when a template is saved or imported). The new employee's password is
  generated, sent only in `CreateAccount`, shown once and never stored or logged (the
  audit log records only that one was set). The signature is written and shared
  mailboxes are opened through delegated access inside the confirmed, audited steps.

## Release integrity

Release files (Windows, Linux AppImage, macOS app bundle) are built by the public GitHub
Actions workflow from the tagged commit, each smoke-tested on its system; one
`SHA256SUMS.txt` covering all of them is published with them. They are not code-signed
(maintainer's decision): check the checksums, and only download them from the project's
GitHub Releases page. The AppImage tools the workflow downloads are pinned to fixed
releases and checked against SHA-256 digests written in the workflow before they run.

## Scope of delegated access

Some features (signatures, mailbox browser and export, watcher, alignment of calendar
shares, the Access tab of the account card, the signature and shared mailboxes of
onboarding, ending a user's web sessions) use administrator delegated
access to user mailboxes. This is a powerful capability:

- it is only available with an admin profile **and** write mode enabled;
- every delegated session is recorded in the audit log (who, when, which mailbox, why),
  also when it only reads (e.g. reading signatures before a push);
- delegated sessions never use the user's password and their token is kept in memory only;
- mailbox exports copy personal data to disk: each export is recorded in the audit log
  (account, folder, message IDs) and written only inside the folder the operator chooses;
- a watcher keeps its delegated session open while it runs (re-delegated when the token
  expires); the audit entry is written when it starts. Its rules never change the mailbox
  and write only inside the chosen output folder; CSV cells are protected against formula
  injection and XML with a DTD is not parsed;
- the Access tab reads folder shares without delegated access (`GetShareInfo`); giving or
  removing access opens the owner's mailbox only inside the confirmed, audited step that
  changes the share (`FolderAction` grant / !grant), never just to read;
- authenticated downloads (`ZM_AUTH_TOKEN` cookie) go only to the profile's own host over
  https, without following redirects;
- use it only where your organisation's policies and applicable law (e.g. GDPR and
  workplace privacy rules) allow it. Diamante does not grant rights the account does not
  already have on the server.

Issues in Carbonio itself should be reported to Zextras, not here.
