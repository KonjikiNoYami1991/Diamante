# Diamante roadmap

**English** · [Italiano](ROADMAP.it.md)

Each milestone lists scope, the SOAP requests involved (checked against the official
Carbonio SOAP API reference before implementation), required rights, acceptance criteria
and tests. A milestone is done when tests are green, ruff is clean, README and CHANGELOG
are updated and the commit is approved.

References:
- Developer guide / authentication: https://docs.zextras.com/carbonio/html/develop/toc.html
- SOAP API reference (checked: v4.36.3): https://docs.zextras.com/apidoc/api-reference/index.html

## Notes from the documentation (verified for M0–M1)

- Endpoints: user/mail `https://<host>[:<user_port>]/service/soap`, admin
  `https://<host>:<admin_port>/service/admin/soap`. The docs do not state default ports;
  the profile form only *suggests* 443 / 6071 (7071 as alternative).
- The token travels in `Header.context.authToken` (`_jsns: urn:zimbra`). The `context`
  header has no reference page: Diamante sends only `authToken` (plus `targetServer` where a
  request page requires it).
- `AuthResponse.lifetime` is in milliseconds (stated on the `GetInfo` page).
- Per-request rights are not documented beyond "admin auth token required" (only a few pages
  say "domain admin sufficient"). Diamante therefore checks rights at runtime: a
  `service.PERM_DENIED` fault hides/disables the feature with a clear message.
- Not documented: two-factor authentication flow, CSRF use for non-browser clients, API logout.

## Open points

The points to verify on a real server by reading are checked with the commands in
[REAL_SERVER_CHECKS.md](REAL_SERVER_CHECKS.md).

| # | Topic | Decision / status |
|---|-------|-------------------|
| 1 | Admin `AuthRequest` accepts `name` or `account by=…` | Uses `account by="name"` |
| 2 | 2FA / TOTP | Deferred; fault mapped to a clear "not supported yet" error (code mapping best-effort). Carbonio 26.06 (CO-3809): `AuthRequest` can no longer skip the second factor, so an account with 2FA on cannot sign in to Diamante. The reference 4.36.3 documents no 2FA field in either `AuthRequest` → support needs the maintainer's decision and a documented flow |
| 3 | CSRF | `csrfTokenSecured` not requested; header token only |
| 4 | `targetServer` in the JSON header (GetQuotaUsage) | Avoided: quota is read per domain with `allServers=1` (documented) |
| 5 | Exact delegated-admin rights per request | Undocumented → runtime detection. M19: `GetAllEffectiveRights` (grantee = the account itself) gives the domains and objects with rights; the admin `AuthResponse` carries no role, a non-admin gets `service.PERM_DENIED`; a delegated admin that cannot `GetAccount` itself is taken as delegated. Domain lists (Domains, Doctor, Reports, `check quota\|doctor\|dns\|domain-limits\|forecast`) are filtered by Diamante to the domains found, with a visible line; not filtered with rights on every domain or when the rights could not be read (then a line says so); whether the server already filters `GetAllDomains` is not documented. Verified on a real server (SOAP 4.36.6, 2026-12-15): detection works (`whoami`), and `GetAllDomains` / `GetAllCos` already return only the delegated admin's domains and classes of service; Diamante's filter stays as a safety net |
| 6 | Meaning of `GetServiceStatus` status text ("0 \| 1") | Assumed 1 = running (Zimbra convention, maintainer-approved) → verify on a real server |
| 7 | `zimbraLastLogonTimestamp` accuracy | Documented as a rough estimate (updated at most every `zimbraLastLogonTimestampFrequency`); the report says so |
| 8 | `MailQueueAction by="id"`: JSON form of the ID list undocumented | Comma separated IDs as the text of `action` (`_content`), maintainer-approved → verify on a real server |
| 9 | Queue query `field@name` values undocumented | The `qs` summary types / `qi` attributes (from, to, fromdomain, todomain, reason, host, addr), maintainer-approved → verify |
| 10 | Unit of `qi@time` / `queue@time` undocumented | Read as epoch seconds or milliseconds (auto-detected) → verify |
| 11 | Offboarding forwarding: interplay of `zimbraPrefMailForwardingAddress` and `zimbraPrefMailLocalDeliveryDisabled` is not described | Uses the user-level pair (as the web client does) → verify delivery on a real server |
| 12 | Unit of the `DelegateAuthResponse` `lifetime` is not documented | The requested `duration` (seconds) is used as the token lifetime → verify |
| 13 | Format of `GetMsg` raw `content@url` (large / non-ASCII messages) is not documented | Downloaded with the `ZM_AUTH_TOKEN` cookie, relative to the user endpoint, same host only, maintainer-approved → verify |
| 14 | `/m@d` documented as epoch seconds; Zimbra-derived servers send milliseconds | Both accepted (auto-detected) → verify |
| 15 | Unit of `WaitSetRequest@timeout` is not documented | Seconds (60), HTTP timeout 30 s longer; an expired long-poll counts as "nothing new", maintainer-approved → verify |
| 16 | PEC headers / `daticert.xml` layout come from the PEC technical rules, not from Carbonio | Implemented as specified there → verify with real messages of several providers |
| 17 | Free/busy with an admin profile | `GetFreeBusy` is a mail request: Diamante logs in as the admin's own account on the user endpoint (same keyring password) instead of using delegated access; needs an admin account with a mailbox → verify |
| 18 | `zimbraPrefMailForwardingAddress` with several addresses | Split on commas as well as multiple values → verify |
| 19 | Changing list owners as an administrator | Not documented (no admin request, no right name in the reference; `DistributionListAction` is for owners themselves) → owners are shown (list card, 17c), not changed; ask before adding |
| 21 | `zimbraHideInGal` / `zimbraMailStatus` on distribution lists | The attribute reference lists them for `mailRecipient` and `group`, not for class `distributionList` → the list card shows them when the server returns them, does not change them; ask before adding |
| 22 | Names of the "send as" / "send on behalf of" rights | `GrantRight` / `RevokeRight` take "a system defined right name" but the reference lists none; `sendAs` / `SendOnBehalfOf` appear only in release notes (23.4.0) → `sendAs` / `sendOnBehalfOf` as in Zimbra on target `account`, grantee `usr` (maintainer decision, 17d) → verify |
| 20 | `FolderAction op="grant"` on a grantee that already has a grant | Not documented whether it replaces the right → a different right is revoked (`!grant`) and given again → verify |
| 23 | Who may book a resource | No attribute or request in the reference describes it for calendar resources (booking rules are `zimbraCalResAutoAccept*` / `AutoDecline*`) → the resource card shows the attributes the server returns, Diamante does not change who may book; ask before adding |
| 24 | Do subfolders follow a folder grant (`FolderAction op="grant"`), also on the root folder (id 1) for "whole mailbox" access? | Not documented → the Access tab grants on the chosen folder only and says so → verify on a real server |
| 25 | Delegated access to a mailbox right after `CreateAccount` (onboarding signature) | Not documented whether the new mailbox can be opened through `DelegateAuth` at once → the signature is the step after the account, aliases and lists; a failure leaves the account created and is reported → verify on a real server |
| 26 | How to unlock an account locked out by failed logins | The admin guide says the "lockout" status "can not be set" and no unlock request is documented → `ModifyAccount` with `zimbraAccountStatus=active` and the two lockout attributes (`…FailureTime`, `…LockedTime`, both `domainAdminModifiable`) emptied, as in Zimbra (maintainer decision, 17g) → verify on a real server |
| 27 | Ending another user's sessions | No admin request in the reference; `EndSession` (`all=1`, "clear all web sessions of the user") is sent through delegated access, but it "has no effect if called in a <nosession> context" and Diamante's SOAP context has no session element; IMAP/POP probably untouched → shown as not verified; verify on a real server |
| 28 | `GetSessions`: units of `cd` / `ld`, and which server answers | Not documented → read as epoch milliseconds; the sessions are those of the server that answers the admin request (one server of a multi-server install) → verify |
| 29 | `zimbraLastLogonTimestamp` is ephemeral | The attribute reference flags it "ephemeral": with a non-LDAP ephemeral backend it may be missing from `SearchDirectory` → "never logged in" can be wrong there; the page says it is a rough estimate → verify |
| 30 | Unified quota (Carbonio 26.06) and `GetQuotaUsage` | Quota attributes (`zimbraMailQuota`, domain aggregate quota…) deprecated since 26.9.0; 26.09 "removed the legacy V1 quota APIs" without naming them, and `GetQuotaUsage` is still in reference 4.36.3. Health, `check quota`, History/forecast and the domain card still use it, unchanged; the domain card shows its error if it fails → verify on 26.09+, then ask the maintainer before adapting (the new quota's attribute/API is not documented yet). Re-checked 2026-12-10: the 26.09.0 changelog says integrations using V1 APIs or aggregate quota attributes "must be migrated to V2"; 26.06.0 removes the class of service quota settings (CO-3478) and aligns the quota API responses (CO-3179); the reference 4.36.3 (generated 2026-09-17) still lists `GetQuotaUsage` unchanged, not deprecated, with no V2 request → nothing to migrate to yet; a failure already shows as UNKNOWN / an error, never as "no problem"; real server 2026-12-15 (Carbonio 26.9, SOAP 4.36.6, a hosted service): `GetQuotaUsage` still answers but returns `limit` 0 for every account, while a class of service still has `zimbraMailQuota` (25 GB) and the provider says each account keeps its contracted space as one unified quota → the unified quota is not visible through `GetQuotaUsage`; `check quota` and Health say "unlimited, or the unified quota" and point to the cards that show it. Waiting for a documented V2 quota request; ask the maintainer before adapting. **Set aside 2026-12-15** (maintainer): Diamante shows the space used (largest mailboxes) when no limit is given; the unified quota is read only once Zextras documents a request for it. **Documented since (found 2026-12-22)**: not SOAP but REST, the "Storage Quota API" (https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html, version 1.0.0-BETA): `GET /admin/quota/accounts/{accountId}` (used, computed limit and its source, status, use by mailbox / files / wsc), `GET /admin/quota/cos/{cosId}`, `GET /admin/quota/config/domains/{domainId}`, `GET /admin/quota/domain/report/{domainName}`, and `PUT` / `DELETE /admin/quota/config/{accounts,cos,domains}/{id}`, with the `ZM_ADMIN_AUTH_TOKEN` cookie. Not documented: the public port and path prefix, the unit of the limits and the format of the report → **read only since 2026-12-22**: "Unified quota" tab of the account, domain and class of service cards (`accounts/quota.py`), address per profile (`quota_api_url`, default: admin port + documented path). To confirm on a real server: port, path, unit, and whether 404 means "no cap". Health, `check quota` and History still use `GetQuotaUsage` (no documented JSON list of accounts). Writing the quota: ask the maintainer first |
| 31 | Account limits: meaning of 0 and of accounts naming a deleted class of service | `zimbraDomainMaxAccounts` / `zimbraDomainCOSMaxAccounts` say nothing about 0 → only positive limits are counted ("no limit" otherwise). `CountAccount` decides itself where an account with a stale `zimbraCOSId` is counted; "who uses it" lists only accounts naming an existing class of service or none → verify on a real server |

---

## M0 — Scaffold, core, branding ✅ (v0.1.0)

**Scope**: repo structure, `pyproject.toml`, ruff, pytest, `.gitignore`, i18n (it/en),
3 themes, profiles + keyring + first-run wizard + "Test connection", `SoapClient` with auth,
token refresh, fault parsing, secret redaction, TLS modes, GitHub Actions (lint + test).
**Branding**: README with tagline and trademark disclaimer, About dialog, original
diamond icon (no third-party logos).

**SOAP**: `AuthRequest` (urn:zimbraAccount, urn:zimbraAdmin), `GetVersionInfoRequest`
(urn:zimbraAdmin; urn:zimbraAccount), `GetInfoRequest` (`sections="mbox"`, fallback when the
version is not exposed).

**Rights**: any account (user profile) or any admin account (admin profile).

**Acceptance**
- A profile can be created from GUI wizard and CLI; password lands in the keyring only.
- "Test connection" reports version or a precise error (auth, TLS, network, rights, 2FA, config).
- Expired token → one silent re-authentication and retry.
- No secret in profile files, exports or logs; imports with secrets are refused.
- Insecure TLS shows a permanent red badge.
- CLI path imports no GUI module.

**Tests**: mocked SOAP (responses) for request shape, header token, proactive/reactive
refresh, fault mapping, transport/TLS errors, retries; redaction; profiles CRUD and
import/export; keyring wrapper; audit log; i18n parity; CLI; GUI smoke; repo hygiene.

## M1 — Health & monitoring (read-only) ✅ (v0.2.0)

**Scope**: GUI dashboard (servers, services, queues, quota top-N) and
`diamante check health|queue|quota|services --profile NAME [--warn N --crit N] [--json]`,
Nagios-style one-line output, exit 0/1/2/3. Per-profile thresholds editable in the GUI
(defaults: quota 85/95 %, queue 100/500 messages). Timeouts/unreachable → UNKNOWN (3).

**SOAP** (urn:zimbraAdmin): `CheckHealthRequest` (`healthy`), `GetServiceStatusRequest`
(`status{server,service,t}` text 0/1, `carbonioServicesOnly`), `GetServerStatsRequest`,
`GetAllServersRequest` (`service="mta"` to find MTAs), `GetMailQueueInfoRequest`
(`server{name}` → `queue{name,n}`; servers queried in parallel as the docs advise),
`GetAllDomainsRequest` + `GetQuotaUsageRequest` (`domain`, `allServers=1`, `limit`,
`offset`, `sortBy=percentUsed`; paged, stops below the warning threshold).

**Implemented semantics**
- health: CRITICAL if `healthy` is 0.
- services: number of stopped services vs thresholds (default warn 1 / crit 1);
  no status returned → UNKNOWN.
- queue: total messages of each MTA vs profile thresholds; worst server wins; an MTA that
  cannot be read makes an otherwise OK result UNKNOWN.
- quota: accounts with a finite quota at or above warn/crit %; unlimited mailboxes ignored;
  perfdata `max_pct` always reports the fullest mailbox.

**Rights**: global admin. Delegated admins: features failing with `PERM_DENIED` are disabled.

**Acceptance**: each check gives the right exit code on mocked OK/WARN/CRIT/UNKNOWN replies;
`--json` is machine-readable; dashboard refreshes in a worker thread without freezing.

**Tests**: recorded responses for every request; threshold edge cases; exit codes;
parallel queue polling with one server failing.

## M2 — Audit reports (read-only) ✅ (v0.3.0)

**Scope**: inactive accounts (last logon older than N days), grants/delegations, shares,
distribution-list membership, quota usage → XLSX (openpyxl) and PDF (reportlab), saved to the
profile's report folder. Long runs show progress and can be cancelled.

**SOAP**: `SearchDirectoryRequest` / `GetAllAccountsRequest` (account attributes such as
last logon — exact attribute names verified on the reference), `GetGrantsRequest`,
`GetShareInfoRequest`, `GetAllDistributionListsRequest`, `GetDistributionListRequest`,
`GetDistributionListMembershipRequest`, `GetQuotaUsageRequest`.

**Rights**: global admin, or domain admin limited to their domains.

**Acceptance**: reports open in Excel/LibreOffice and any PDF reader; no data outside the
requested scope; works on directories with thousands of accounts (paging).

**Tests**: generators fed with fixtures; XLSX re-read and checked; PDF produced and non-empty.

**Done (notes)**: `SearchDirectory` (paged, `applyCos=0`) replaces `GetAllAccounts` (no
paging); `GetDistributionListMembership` was not needed (lists per member are derived from
the members of every list). Grants = admins + grants held by delegated admins (`all=1`) +
grants on domains, optionally on every mailbox. Per-item errors go to an "Errors" sheet.
PDF tables stop at 5000 rows (the XLSX has everything); the PDF uses the standard Helvetica
font, so names outside Latin-1 may not render: to revisit with a bundled Unicode font.
Not yet verified on a real server.

## M3 — Mail queue viewer, then actions ✅ (v0.4.0)

**Scope**: browse queues (deferred, active, hold, incoming) with filters and paging;
later, behind write mode: hold, release, requeue, delete, flush — each with confirmation,
dry run and audit log.

**SOAP**: `GetMailQueueRequest` (`server`, `queue{name,scan,wait}`, `query{offset,limit}`,
`field{match}`), `MailQueueActionRequest`, `MailQueueFlushRequest`.

**Rights**: global admin.

**Acceptance**: viewer works read-only; no action is sent without write mode + confirmation;
dry run sends nothing and lists what would change; every action is in the audit log.

**Tests**: queue parsing (`qs`, `qi`), action request shapes, write-mode guard, audit entries.

**Done (notes)**: actions go through `diamante.core.writes.execute` (reused by M4+): write
mode check, dry run without any request, one audit entry per call (dry runs and failures
included), no automatic retry of write requests. Only explicit, validated IDs are sent
(never `ALL`). After an action the GUI forces a rescan (the server's cache is stale).
Queue names offered: deferred, active, hold, incoming, corrupt. Not yet verified on a real
server (open points 8–10).

## M4 — Account lifecycle & offboarding wizard (write mode) ✅ (v0.5.0)

**Scope**: create/modify accounts, aliases, COS, distribution lists, lock/unlock, password
reset; offboarding wizard (lock, remove from DLs, forwarding/auto-reply, hide from GAL…)
that builds a plan, shows it, runs a dry run, then executes step by step with rollback notes.

**SOAP**: `CreateAccountRequest`, `ModifyAccountRequest`, `GetAccountRequest`,
`AddAccountAliasRequest`, `RemoveAccountAliasRequest`, `GetAllCosRequest`,
`AddDistributionListMemberRequest`, `RemoveDistributionListMemberRequest`,
`GetAccountMembershipRequest`, `SetPasswordRequest`.

**Rights**: global admin or domain admin with the corresponding rights.

**Acceptance**: no change without write mode, confirmation and audit entry; dry run equals
the executed plan; partial failures are reported per step.

**Tests**: plan building, request shapes, guards, audit log.

**Done (notes)**: changes are `Plan`s of `Step`s (one `PlannedChange` + rollback note
each), executed through `core.writes`; execution stops at the first failure. ModifyAccount
accepts only a documented allow-list of attributes. Quota is not editable
(`zimbraMailQuota` is deprecated since 26.9). The automatic reply sets only the internal
reply (`zimbraPrefOutOfOfficeExternalReply*` is not domain-admin modifiable). Deleting
accounts is intentionally not offered. Not yet verified on a real server (open point 11).

## M5 — Institutional signatures ✅ (v0.6.0)

**Scope**: signature templates with placeholders filled from account attributes; preview
per account; bulk push with dry-run diff first.

**SOAP**: `GetAccountRequest` / `SearchDirectoryRequest` (attributes), `DelegateAuthRequest`
(admin) then urn:zimbraAccount `GetSignaturesRequest`, `CreateSignatureRequest`,
`ModifySignatureRequest`, `ModifyPrefsRequest` (default signature).

**Rights**: global admin (delegated auth). Write mode required.

**Acceptance**: preview equals result; existing user signatures are never overwritten
without explicit choice; audit entry per account.

**Tests**: template rendering (escaping), diff, request shapes.

**Done (notes)**: placeholders limited to documented account attributes (name, display
name, title, department, company, office, phones, address…). Reading mailbox signatures
already needs a delegated session, so the "check mailboxes" step requires write mode,
confirmation and an audit entry per account; the preview itself reads the directory only.
Only the content types present in the template are compared and written. Default
signature: `zimbraPrefDefaultSignatureId` and `zimbraPrefForwardReplySignatureId`. The
delegated token lifetime is taken from the requested `duration` (open point 12). Not yet
verified on a real server.

## M6 — Mailbox browser, search, export ✅ (v0.7.0)

**Scope**: browse folders, search, read messages, export to PDF with attachments;
signed `.p7m` files kept as-is and their content extracted (pure Python, no external tools).

**SOAP**: `DelegateAuthRequest` (admin) or user login; urn:zimbraMail `GetFolderRequest`,
`SearchRequest`, `GetMsgRequest`; REST `/service/home/<account>/?id=<id>` for raw messages
and attachments (cookie `ZM_AUTH_TOKEN`, as documented in the REST auth guide).

**Rights**: the mailbox owner, or global admin via delegated auth (write mode + audit log,
see SECURITY.md).

**Acceptance**: exports reproducible; nothing written outside the chosen folder;
every delegated access audited.

**Tests**: MIME/p7m fixtures, PDF output, REST mocked.

**Done (notes)**: the original message comes from `GetMsg` with `raw=1` (documented);
when the server answers with `content@url` instead of inline content, that URL is
downloaded with the `ZM_AUTH_TOKEN` cookie, only from the profile's host (maintainer
decision, open point 13). MIME parsing uses the standard library; attachments,
attached messages and `.p7m` content (own minimal BER/DER reader, maintainer decision;
signature not verified) are exported next to the original EML and a PDF summary.
`/m@d` is read as seconds or milliseconds (open point 14). Mountpoints (shared folders
of other users) are not traversed. Not yet verified on a real server.

## M7 — Real-time mailbox watcher ✅ (v0.8.0)

**Scope**: watch one or more mailboxes and run pluggable processing rules (e.g. certified
mail receipts) with state checkpointing, reconnect and backoff.

**SOAP**: urn:zimbraMail `CreateWaitSetRequest`, `WaitSetRequest`, `DestroyWaitSetRequest`
(or admin `AdminCreateWaitSetRequest`, `AdminWaitSetRequest`, `AdminDestroyWaitSetRequest`),
then `SearchRequest`/`GetMsgRequest` for new items.

**Rights**: mailbox owner or global admin.

**Acceptance**: no message processed twice after restart; rules are plain Python classes
registered via entry points (no runtime code generation).

**Tests**: wait-set loop with mocked sequence numbers, checkpoint restore, rule isolation.

**Done (notes)**: rules are a built-in registry of plain classes (`log`, `export`, `pec`),
not entry points: loading third-party code at runtime conflicts with the EDR rule and
does not work in the packaged exe (maintainer decision). The WaitSet is only a wake-up
signal; the source of truth is a search of the folder by descending ID compared with a
per-watch checkpoint (at most once per message). Messages moved into the folder with an
ID lower than the checkpoint are not processed. One watch = one account and one folder
(no `AdminCreateWaitSet` / all-accounts wait sets). WaitSet `timeout` sent in seconds
(open point 15). PEC headers and `daticert.xml` fields from the PEC technical rules
(open point 16). Not yet verified on a real server.

## M8 — Packaging & release ✅ (v0.9.0)

**Scope**: PyInstaller `--onefile --noconsole` GUI (`Diamante.exe`) and a console CLI build,
icon from `diamante/assets/diamante.ico`, Windows version info generated from
`diamante/__init__.py::__version__` (company/copyright: "Diamante contributors"), GitHub
release workflow on `v*` tags attaching the executables.

**Acceptance**: executables start on a clean Windows machine; version info correct;
`portable.flag` mode works next to the exe.

**Tests**: version-info generator unit test; CI build job smoke-runs `diamante.exe version`.

**Done (notes)**: the console build is `diamante-cli.exe` (on Windows `diamante.exe` would
collide with `Diamante.exe`). Besides the two single-file executables the release has an
"onedir" zip with both executables sharing one runtime folder: single-file builds unpack
Python and DLLs to `%TEMP%` at every start, which EDRs often flag (maintainer decision).
No UPX. The executables are not code-signed, so SmartScreen may warn. Checked locally:
version resources, `portable.flag`, Windows Credential Manager access from the frozen CLI,
GUI start-up of both layouts.

## M9 — Compare (read-only) ✅ (v0.10.0)

**Scope**: put two or more directory objects side by side and show what differs:
accounts (attributes, effective or set on the account, COS name, aliases, list
memberships), classes of service and distribution lists (attributes, members, owners).
Objects may come from different profiles (e.g. production vs test). Volatile and
identity attributes (IDs, timestamps, names) are hidden by default; secret-looking
attributes are compared through a digest and never shown. Every comparison can be
exported to XLSX/PDF. GUI tab + `diamante compare account|cos|dl`.

**SOAP** (urn:zimbraAdmin): `GetAccountRequest` (`applyCos` 0/1, all attributes),
`GetAccountMembershipRequest`, `GetAllCosRequest`, `GetCosRequest` (`a@pd`: value
suppressed for permission reasons), `GetDistributionListRequest` (members paged,
`owners`, `a`).

**Rights**: global admin, or domain admin (GetAccount and GetDistributionList are
"domain admin sufficient"; GetCos rights not documented → runtime detection).

**Acceptance**: N ≥ 2 objects; differences marked with text and symbols, not colour only;
"only differences" filter; no secret value in output, exports or logs.

**Tests**: diff engine (multi-value, missing, ignored, secret digests), each fetcher with
mocked responses (paging, `pd`), cross-profile comparison, CLI output and exit codes, export.

**Done (notes)**: up to four objects in the GUI, any number in the CLI. `GetAccount` and
`GetCos` are sent without `attrs` (every attribute); the COS ID is replaced by its name,
because IDs differ between servers. The `dynamic` flag of a list is shown as a
pseudo-attribute `dynamic`. Exit codes follow `diff` (0/1/2), not the monitoring contract.
Not yet verified on a real server.

## M10 — Calendars ✅ (v0.11.0)

**Scope**: compare calendars of several accounts: shares and permissions (who sees or edits
which calendar), free/busy across people on the same days (find common free slots), and
event content (duplicates, missing, changed) through delegated access like the mailbox
(write mode, confirmation, audit). Requests chosen after reading their documentation
(candidates: `GetShareInfoRequest`, `GetFolderRequest` view=appointment, `GetFreeBusyRequest`,
`SearchRequest` types=appointment with instance expansion).

**Done (notes)**: free/busy is a tab of its own (Calendars); permissions and events are
two more kinds of the Compare module, so they share its table, filter and export.
Permissions come from the admin `GetShareInfo` (no delegated access). Events: every
calendar folder of the mailbox (or one) searched with `calExpandInstStart`/`End`; an event
occurrence is identified by UID and recurrence ID, so the same meeting in two calendars is
one row. Free/busy with an admin profile uses the admin's own account on the user
endpoint (open point 17). Not yet verified on a real server.

## M11 — Who has access + snapshots ✅ (v0.12.0)

**Scope**: reverse lookup "who has access to …" for an account, a list or a folder
(grants, delegated rights, shares, list memberships); snapshots of the objects compared in
M9 saved locally (JSON, no secrets) and diffed later against the live state ("what
changed since yesterday"), from the GUI and the CLI.

**Done (notes)**: "who has access" covers grants on the object and (for accounts) on its
domain, shares, list owners and members; delegated-admin rights inherited from global or
server grants are not listed. Nested lists are recognised from `GetAllDistributionLists`
(read once). Share rights letters are shown as the server sends them. Snapshots live in
`<config>/snapshots/<profile id>/<kind>/<object>/`; calendar events are never saved.
Not yet verified on a real server.

## M12 — Search everywhere + nested lists ✅ (v0.13.0)

**Scope**: one search box over accounts, aliases, distribution lists and resources ("whose
is this address?", alias collisions); tree of nested distribution lists with cycle
detection and the effective recipients of a list. Read-only.

**Done (notes)**: `SearchDirectory` with an escaped LDAP filter over `mail`,
`zimbraMailAlias`, `zimbraMailDeliveryAddress`, `cn`, `displayName`, `uid` (the free-text
search is capped at 1000 results). "Whose is this address" also matches `uid` of the local
part and then keeps only objects really using the address. Conflicts read every account,
list, alias and resource (paged); with a domain filter an alias whose target is in another
domain is not reported as orphan. Lists are recognised from `GetAllDistributionLists`;
each list is read once, depth max 10, 5000 nodes. Dynamic lists are shown with the members
`GetDistributionList` returns. Not yet verified on a real server (open point: whether
alias entries carry `targetName` when the target was deleted).

## M13 — Doctor: consistency, expirations, DNS ✅ (v0.14.0)

**Scope**: read-only checks with an explanation per finding: forwarding to external domains
or in loops, empty lists or lists without owners, locked accounts still in lists, automatic
replies active for months, never-used accounts; expiring passwords, delegated access still
active, server TLS certificate close to expiry; domain DNS (MX, SPF, DKIM, DMARC) read and
explained (needs a DNS library: dependency to be agreed). Also as `diamante check` items.

**Done (notes)**: DNS library agreed with the maintainer: `dnspython`, system resolver.
DKIM selectors are given by the user (profile or CLI): the attribute table has no
selector attribute and selectors cannot be discovered from DNS. "Delegated access still
active" = rights held by / given on closed or locked accounts and their shares (capped at
200 accounts), plus inactive administrators and forwarding outside. Accounts are read with
`applyCos=1` so the password policy inherited from the COS is seen. Dynamic lists are not
reported as empty. The certificate is read with a TLS handshake (no request sent) and a
small DER reader; trust follows the profile TLS mode. Thresholds (days) are per profile.
Not yet verified on a real server (open point 18: `zimbraPrefMailForwardingAddress` may
hold several comma-separated addresses: both forms accepted).

## M14 — History dashboard ✅ (v0.15.0)

**Scope**: health measures (queues, quotas, services) saved locally over time, trend charts,
estimate of when a mailbox will reach its quota.

**Done (notes)**: one SQLite file per profile (standard library, no new dependency),
quota kept once per mailbox per day, retention per profile. Recording is explicit: the
CLI (`history record`, for a scheduled task), "Record now" or automatic recording while
the History tab is open; the Health dashboard does not record by itself. Charts are drawn
on the Tk canvas (no plotting library). The forecast is linear over the last 30 days by
default and says so; a migration or a cleanup breaks it. Not yet verified on a real
server.

## M15 — Bulk operations (write mode) ✅ (v0.16.0)

**Scope**: clone an account (COS, lists, chosen attributes) with the comparison as preview;
bulk changes from CSV (attributes, lists, aliases) with a row-by-row preview; alignment
after a comparison of two or more objects, granular (maintainer request): pick single
attributes, single values of multi-value attributes, single aliases, list memberships or
members, and per row which compared object is the source and which ones (one, some or all
of the others) receive it; nothing is aligned wholesale by default. Every change is a plan
with write mode, confirmation, dry run and audit log.

**Done (notes)**: decisions agreed with the maintainer: any attribute except a deny-list
(identity, system, secrets; personal identity never copied), accounts aligned with their
own values only (`applyCos=0`), CSV with one row per account, scope accounts + lists +
COS + calendar shares. One source per alignment, receivers on one profile (CLI
`--to-profile`, GUI receiver profile). Aliases are moved on the same server, added on
another. Calendar shares need an admin profile (delegated access, audited per step).
List owners are not changed (open point 19). Not yet verified on a real server.

## M16 — Modern, accessible GUI (PySide6) ✅ (v0.17.0)

**Scope**: replace CustomTkinter with PySide6 (Qt, LGPL, dynamically linked): sidebar
navigation, profile selector with TLS and write-mode badges, light/dark/high-contrast
themes with WCAG AA contrast checked by a test, follows Windows high contrast and DPI,
full keyboard use with visible focus, accessible names for screen readers, status shown
with icon + text. Every module, dialog and safety flow (write mode, confirmation, dry run,
audit) ported; command palette (Ctrl+K), favourites and history; CLI unchanged and still GUI-free. Packaging spec and docs updated.

**Decisions** (maintainer): several commits, CustomTkinter removed only at the end so the
app works at every step; `PySide6-Essentials` only (charts drawn with QPainter, no
QtCharts); command palette, recently used objects and favourites (per profile, names
only); GUI tests headless on Qt's `offscreen` platform, no new test dependency.

**Progress**:
- 16a ✅ Qt shell (`diamante/qt/`, preview command `diamante-qt`): sidebar, profile
  selector, badges with icon + words, themes light / dark / high contrast / follow the
  system (the system's high-contrast request always wins; WCAG AA checked by a test on
  every text pair), visible focus, accessible names, worker threads, confirmation dialog,
  profile form / wizard / manager, settings, about, command palette (Ctrl+K), Ctrl+1…9,
  recently used objects and favourites. Modules not yet ported show a notice.
- 16b ✅ Modules, first group ported to Qt pages (`diamante/modules/<id>/qt.py`, each
  registered as `ModuleInfo.qt_factory`): health, mail queue, accounts (offboarding /
  new account / one-time password dialogs), bulk (align, clone, CSV), compare (with
  snapshots and export), history with a QPainter line chart (`diamante/qt/charts.py`:
  colour + dash pattern + legend, theme colours with ≥ 3:1 contrast checked by a test,
  values also in the table and in the chart's accessible description). Shared page base
  (`diamante/qt/page.py`: background work, redacted errors, one reused login, dry-run
  switch forced on for read-only profiles, confirm-and-run) and plan runner
  (`diamante/qt/plans.py`). Opened accounts and compared objects go to "recently used".
- 16c Professional structure and the rest of the modules (maintainer, 2026-12-09: "not
  a spartan interface: a PRO one, simple to use, easy access to functions, well divided,
  well structured, nested where needed"). One commit per sub-step:
  - 16c1 ✅ navigation and frame. Sidebar as a tree of collapsible groups —
    Overview (home dashboard: server state, queues, quotas in alarm, shortcuts);
    Monitoring (health, history, mail queues, doctor); Users and groups (accounts,
    find, who has access); Mailboxes and calendars (mailbox, calendars, signatures,
    watcher); Administration (bulk, compare, reports). Group and page state remembered;
    favourites still first; Ctrl+K and Ctrl+1…9 kept. Global search box in the top bar
    (opens the object's card); object card framework: one card per object with
    sub-tabs and an action bar, used first by accounts (General, Aliases, Lists, Quota
    and status). Right-click menus on every list (copy, open card, actions). Every
    action that changes Carbonio goes through the confirmation dialog — including
    context menus, shortcuts and the command palette.
    Done: `diamante/qt/navigation.py` (groups), `home.py` (Overview: status tiles,
    quick actions from every page, favourites, recent, activity), `card.py` (object card
    + filterable attribute table), right-click menu and Ctrl+C on every table
    (`page.make_tree` / `set_tree_menu`: entries that change Carbonio are marked "…"
    and run the page's confirmed flow), global search (Ctrl+F: recent objects,
    addresses open the account card, anything else pre-fills the palette; directory
    search as you type comes in 17a), account card (status badges, Status menu, reset
    password, offboarding; tabs General / Aliases / Lists / Status and access, with
    remove-selected from the right-click menu), collapsed groups remembered in the
    settings.
  - 16c2 ✅ signatures, mailbox, watcher and calendar ported. Signatures: editors in
    tabs (HTML / text), the three steps on one bar (preview → check mailboxes → apply,
    each change confirmed, dry run), results per account in a table plus the details.
    Mailbox: folders | messages | preview in splitters, folder tree, right-click export;
    delegated opening still confirmed and audited, delegated mailboxes in "recently
    used". Watcher: settings form, state badge (icon + words), event log capped at
    2000 lines; the watch is stopped when the window closes or another profile is
    chosen (`ModulePage.shutdown`). Calendar: date/time pickers, text grid (screen
    readers) next to a table of common free slots (copyable), people in "recently
    used". Not yet verified on a real server.
  - 16c3 ✅ who has access, find, Doctor and reports ported: every module now has a Qt
    page. Results grouped in expandable rows (`page.add_group`), problems in words and
    in the theme's tested danger/warning text colours (`page.mark`). Right-click links
    the pages: a person opens their account card or "who has access" to them, a list
    shows its tree, a Doctor finding about an account opens it. Find shows the list
    tree with the first level open; Doctor explains the selected finding under the
    table; reports show progress, cancel, the tables and files written and an "Open
    folder" button. Not yet verified on a real server.
  - 16c4 ✅ Qt is `diamante-gui` (the `diamante-qt` preview command is gone);
    CustomTkinter, `diamante/gui/`, the modules' `gui.py` and `ModuleInfo.gui_factory`
    removed. Packaging: the GUI build ships PySide6 (Tk excluded), the CLI build
    excludes PySide6 and every module page; `tools/build.py` also runs
    `Diamante --smoke-test` (offscreen, empty configuration). README screenshots
    (example data only) in `docs/screenshots/`; they showed the Overview's quick
    actions cut off with every module on, now a 4-column grid. Version 0.17.0 (no tag).

**M16 done.** Next: M17.

## M17 — Everyday tools for the IT service ✅ (v1.0.0)

**Goal** (maintainer, 2026-12-09): make Diamante the office's main tool after the web
admin console. Features chosen by the maintainer, each its own sub-step and commit,
in the new Qt structure (object cards, context menus), each change confirmed, dry run,
write mode and audit log as always. Before each sub-step: read the reference page of
every request listed (they are **candidates, not yet verified**), update "Requests
currently used" in CLAUDE.md, and stop and ask where the docs are unclear. Version
1.0.0 when M17 is complete (no tag unless asked).

- 17a ✅ Global search: the top box searches the directory as you type (admin profiles):
  accounts, lists, aliases, resources and domains, after 3 characters and a 350 ms
  pause, one `SearchDirectory` request (`types`, `limit` 25, no paging; verified on
  the reference 4.36.3), best matches first, next to the matching recent objects
  (no duplicates). A domain admin may not search domains: on a permission fault the
  search is repeated without them and they are not asked again. One search at a time;
  results for text no longer in the box are dropped; the count is announced in the
  status bar. Choosing a row opens the account card; an alias opens its target;
  lists, domains and resources open in Find until they have their own pages (17c,
  17h, 17e; lists, resources and domains now open in their cards). Not yet verified on a real server.
- 17b ✅ Export of every table: right-click → "Export to Excel…" / "Export to CSV…" on
  every table (`page.make_tree`), exactly as shown: filtered-out rows left out, groups
  kept (XLSX: bold groups, children as a collapsible outline level, header frozen,
  autofilter; CSV: children indented, `;`, UTF-8 with BOM like the watcher's CSV).
  Every cell is text, never a formula (`core/tables.py`, `csv_safe` shared with the
  watcher). Suggested name "<table> <date time>" in Documents/Diamante exports
  (`paths.exports_dir`); the result or error is shown on the page. Local only.
- 17c ✅ Distribution lists: a new **Lists** page (group "Users and groups") with a list
  card. Header with badges (dynamic, delivery disabled, hidden from the GAL, no owner);
  tabs Members (filter; paste addresses in any common form, "Name <address>" too, one
  `AddDistributionListMember` / `RemoveDistributionListMember` per 100 addresses; invalid
  addresses stop the plan; dynamic lists are not edited), Aliases
  (`Add`/`RemoveDistributionListAlias`), Properties (`ModifyDistributionList`, only the
  attributes the reference lists for class `distributionList`, only those that change),
  Owners (shown only, open point 19) and General (every attribute). "New list…"
  (`CreateDistributionList`, static, name + display name + description) and "Delete
  list…" (`DeleteDistributionList`, no `cascadeDelete`; members, aliases and owners kept
  in the audit log to recreate it by hand). Every change is a plan built from the list
  as it is on the server, confirmed step by step, dry run, write mode, audit log. Lists
  opened from the search box, recents or Find open in the card; Find stays the fallback
  when the page is not enabled. Requests checked on the reference 4.36.3 ("domain admin
  sufficient"); not yet verified on a real server.
- 17d ✅ Out of office, forwarding and send rights, in three new tabs of the account card
  (without opening the user's webmail). **Automatic reply**: on/off, optional start and
  end (local time, saved as UTC generalized time in `zimbraPrefOutOfOfficeFromDate` /
  `UntilDate`), reply text, a different reply for external senders
  (`zimbraPrefOutOfOfficeExternalReply*`, not flagged `domainAdminModifiable`: a domain
  admin may be refused); a badge shows when it is on. **Forwarding**: the user's
  forwarding (`zimbraPrefMailForwardingAddress`, comma-separated, open point 18), keep a
  local copy (`zimbraPrefMailLocalDeliveryDisabled`; turning it off without a forwarding
  address is refused) and hidden forwarding set by administrators
  (`zimbraMailForwardingAddress`); forwarding to the account's own addresses is refused.
  Both through `ModifyAccount`, only the attributes that change (an unset boolean counts
  as FALSE). **Send rights**: who may send as / on behalf of the account (`GetGrants` on
  the account target; a failure, e.g. missing rights, is shown in the tab, the rest of
  the card still loads); grant to a user (`GrantRight`, grantee `usr` by name) and
  remove selected grants (`RevokeRight`, deny grants with `deny=1`), compared with the
  grants read again just before planning; an account cannot be its own delegate. Right
  names `sendAs` / `sendOnBehalfOf` as in Zimbra (maintainer decision, open point 22).
  Every change is a plan with confirmation, dry run, write mode and audit log. Requests
  checked on the reference 4.36.3; not yet verified on a real server.
- 17e ✅ Resources and mailbox access. **Resources**: a new **Resources** page (group
  "Users and groups") with a resource card for rooms and equipment: list by domain
  (`GetAllCalendarResources`), open by name (`GetCalendarResource`), badges (type,
  invitations not answered automatically, declines recurring meetings, status), tabs
  Booking (display name, automatic accept/decline, decline if busy, decline recurring,
  allowed conflicts in number and percent, locale), Place (capacity, site, building,
  floor, room, location name), Contact (name, email, phone) and General (every
  attribute). Properties change through `ModifyCalendarResource`, only the values that
  change ("" removes; the display name cannot be emptied). "New resource…"
  (`CreateCalendarResource` with name, type, display name and optional place/contact;
  no password is ever sent) and "Delete resource…" (`DeleteCalendarResource`; type,
  properties and aliases kept in the audit log). Who may book a resource is shown only
  (open point 23). Resources opened from the search box, recents or Find open in the
  card. **Access** (new tab of the account card, e.g. for a shared mailbox like
  office@): who may open the mailbox or one of its folders (`GetShareInfo`), with the
  level in words (read `r`, edit `rwidx`, manage `rwidxa`); give access to a user or a
  group on the whole mailbox (root folder, id 1) or a folder, and remove selected
  shares, through `FolderAction` `grant` / `!grant` inside audited delegated access
  (`DelegateAuth`); a different level revokes and grants again (open point 20); a
  mailbox cannot be shared with itself; shares are read again just before planning.
  Every change is a plan with confirmation, dry run, write mode and audit log.
  Requests checked on the reference 4.36.3 ("domain admin sufficient" for the
  resource requests); not yet verified on a real server.
- 17f ✅ Onboarding templates. A new **Onboarding** page (group "Users and groups":
  templates on the left; "New employee" and "Template" tabs on the right) and the CLI
  `diamante onboard example|list|show|import|export|remove|run`. A template (pydantic,
  unknown fields refused) holds: domain; address pattern with `{given}`, `{surname}`,
  `{g}`, `{s}` (NFKD, lowercase, only `a-z0-9`; separators collapsed); up to ten alias
  patterns; class of service by name; lists; fixed attributes (Bulk rules with
  `copying=True`: never secret, system or personal identity attributes; the COS and
  "must change password" are template fields); `zimbraPasswordMustChange`; an optional
  signature (same placeholders as Signatures); access to shared mailboxes (mailbox,
  folder, read/edit/manage). The plan (`onboarding/plans.py`) reads only while planning
  (`SearchDirectory` to check the address and aliases are free, `GetAllCos`,
  `GetDistributionList`, `GetAccount` + `GetShareInfo` of each shared mailbox) and then
  runs `CreateAccount` (given name, surname, display name, job title, phones, template
  attributes, COS id; the generated password only in the request, never in the plan or
  audit log), `AddAccountAlias`, `AddDistributionListMember`, `CreateSignature` +
  `ModifyPrefs` through delegated access to the new mailbox, and `FolderAction grant`
  through delegated access to each shared mailbox. The password is generated, shown
  once (as soon as the account exists, also if a later step fails) and never stored.
  Templates in `<config>/onboarding/<profile id>.json` (`{"version": 1, "templates":
  [...]}`, written atomically), export/import JSON (same name replaced). Not yet
  verified on a real server (open point 25).
- 17g ✅ Logins and lockouts. Decisions (maintainer): a page plus the account card;
  unlock = status active + clear the lockout attributes; sessions shown and the user's
  web sessions ended; CLI commands plus a monitoring check. A new **Logins and
  lockouts** page (group "Users and groups", module `logins`): groups "locked out by
  failed logins" (still running / over, in words), "failed logins recorded",
  "password expired", "password expiring" (`expiry_warn_days`), "never logged in"
  (`never_used_days`), "no login for N days" (new threshold `inactive_days`, 90) and
  "open sessions". Reads: `SearchDirectory` with `applyCos=1` (lockout policy and
  password maximum age from the class of service; `(zimbraAccountStatus=lockout)` for
  the locked ones, filtered again locally), `GetAccount` `applyCos=1` for the account
  card, `GetSessions` per type (soap, imap, admin; `sortBy=accessedDesc`, paged, the
  first page with `refresh=1`; a refused type is reported and the others shown).
  Durations (`zimbraPasswordLockoutDuration`) parsed as `<n>[d|h|m|s|ms]`, 0 = until
  an administrator unlocks it. Writes: `plan_unlock` (accounts module; also used by the
  account card and `diamante account unlock`): `ModifyAccount` with status `active`
  and empty `zimbraPasswordLockoutFailureTime` / `zimbraPasswordLockoutLockedTime`
  (now in the editable attributes, never set to a value), read again before planning;
  `plan_end_sessions`: `DelegateAuth` + `EndSession all=1` (audited delegated access).
  The account card's "Status and access" tab starts with the logins in words. CLI
  `diamante logins locked|expiring|inactive|sessions|end-sessions` (`--json`) and
  `diamante check lockouts` (thresholds `lockout_warn` 1 / `lockout_crit` 10, perfdata
  `locked`, `lockout_over`). Requests checked on the reference 4.36.3 and the attribute
  reference 5.5.0; not yet verified on a real server (open points 26–29).
- 17h ✅ Domains and classes of service. Decisions (maintainer): one page with two tabs
  (domains, classes of service) in the "Administration" group, domains and classes of
  service from search, recents and Find open there; read-only (classes of service are
  changed with Bulk, domain changes later); "who uses it" as counts per domain plus the
  accounts on request; CLI commands plus a monitoring check. Module `domains`: reads
  `GetAllDomains` (`applyConfig=0`), `GetDomain` (`applyConfig=0`, by name), `GetAllCos`
  and `GetCos` (all attributes; `isDefaultCos`), one `CountAccount` per non-alias domain
  (accounts by class of service; system and calendar resources not counted; a domain
  that cannot be counted is reported and the others shown), `SearchDirectory` for the
  members of a class of service (`(&(zimbraCOSId=<id>)(!(zimbraIsSystemResource=TRUE)))`
  over all domains, plus `(&(!(zimbraCOSId=*))(!(zimbraIsSystemResource=TRUE)))` in each
  domain whose effective default it is: the domain's `zimbraDomainDefaultCOSId`, else
  the server default; at most 5000 accounts), `GetQuotaUsage` (Health helper, top 20 by
  percent; errors shown). Account limits: `zimbraDomainMaxAccounts` against the total,
  `zimbraDomainCOSMaxAccounts` (`cosId:max`) against the class of service count; only
  positive limits count. CLI `diamante domains list|show`, `diamante cos
  list|show|usage [--accounts]`, `diamante check domain-limits` (thresholds
  `domain_limit_warn_pct` 85 / `domain_limit_crit_pct` 95, perfdata `fullest_pct`,
  `limits`). Requests checked on the reference 4.36.3 and the attribute reference
  5.5.0; not yet verified on a real server (open points 30–31).

**M17 progress**: 17a–17h ✅. Closed by the maintainer on 2026-12-10: version 1.0.0
(no tag).

**M17 done.** Next: M18.

Documentation check 2026-12-10 (Carbonio changelogs 26.06.0 and 26.09.0, reference
4.36.3): no code change; open points 2 (2FA) and 30 (unified quota) updated.

## M18 — Releases for every operating system, portable ✅ (v1.1.0)

**Scope** (maintainer request, after M16 and M17): release builds for Windows, Linux and macOS
from the public GitHub Actions workflow, portable where possible (Windows onedir zip and
single exe, Linux AppImage or tarball, macOS app bundle zip; `portable.flag` data mode),
checksums for every file, CLI and GUI in each. Details (signing, architectures, formats)
to be agreed before starting.

**Decisions** (maintainer, 2026-12-10):
- No code signing: executables stay unsigned (Windows SmartScreen and macOS Gatekeeper
  ask for confirmation at the first start); downloads are checked with `SHA256SUMS.txt`,
  and the README explains how to open them.

- Linux: AppImage. macOS: app bundle zip. Release builds only on tags (plus a manual
  trial run that publishes nothing).
- Architectures (not named by the maintainer; the smallest set that covers the stated
  machines): Windows x86_64, Linux x86_64, macOS arm64 (Apple Silicon). Intel Macs and
  Linux arm64 can be added later as further matrix entries.

**Progress**:
- ✅ `tools/build.py` builds what the running system builds: Windows as before;
  Linux: onedir → AppDir (`packaging/appimage/AppRun`, `diamante.desktop`, icon) →
  `Diamante-<version>-linux-x86_64.AppImage` with appimagetool 1.9.1 and the type2
  runtime 20251108, pinned and checked by SHA-256 in the workflow; macOS:
  `Diamante.app` (`BUNDLE`, `local.diamante.Diamante`, `LSBackgroundOnly` off because
  the bundle inherits the CLI's console flag) zipped with `ditto`. Every package is
  smoke-tested (`diamante-cli version`, `Diamante --smoke-test`; the AppImage also
  through `--cli` and a `diamante-cli` link; the macOS zip also after extraction).
  Checksums per system, joined in one `SHA256SUMS.txt` by the release job after
  checking them.
- ✅ The CLI in each package: Windows separate exe; AppImage: `--cli` or a link named
  `diamante-cli` (`AppRun` chooses by `ARGV0`); macOS:
  `Diamante.app/Contents/MacOS/diamante-cli`.
- ✅ Portable mode: `portable.flag` is looked for next to the `.AppImage` (only when
  `APPIMAGE`/`APPDIR` belong to the running program) and next to `Diamante.app`, never
  inside the read-only mount or the bundle.
- ✅ `diamante.icns` generated by `tools/make_icon.py` (standard library only).
- ✅ Release workflow: matrix windows-latest / ubuntu-22.04 (glibc 2.35 floor) /
  macos-latest (arm64); tests on each; `workflow_dispatch` trial run.
- Verified here: the Linux onedir build and its smoke tests, the AppDir and `AppRun`
  (GUI, `--cli`, `diamante-cli` link). Not verified yet: appimagetool itself (not run
  in the development container) and the whole macOS build → first trial run of the
  workflow.

- ✅ Release notes only from CHANGELOG (`tools/release_notes.py`), checked on the tag
  before building; text holding a Claude session link is refused. The first 1.1.0
  release and its tag were deleted by the maintainer; 1.1.0 now also holds the M19
  closing and clearing changes.

Version 1.1.0 (released 2026-12-10).

## M19 — Roles, reverse searches and a clearer interface ✅ (v1.2.0)

**Scope** (maintainer, 2026-12-10, after the first tries of 1.1.0 on a real server: it
connects and works in general):
- Closing and clearing everywhere (mailbox, cards, recent and favourite lists).
- Know who is signed in: global admin, delegated (domain) admin or user, without the
  manual "use admin" choice being the only source.
- Reverse searches, starting from a person.
- A clearer interface that stays complete.

**Decisions** (maintainer, 2026-12-10):
- Role: detected at every sign-in and by "Test connection" (admin login tried; global /
  delegated / user read from the account); for delegated admins the effective rights are
  read too, and functions they cannot use are hidden or disabled with the reason.
- Reverse searches, all four: what X can open (shares and delegations received), for whom
  X can send ("send as" / "on behalf of"), who forwards mail to X, where X appears (lists
  including nested ones, aliases, owners of lists and resources).
- Interface: a full review of every page (before/after screenshots for the maintainer to
  choose), and a single **person card** reached from the top search, with account, lists,
  access in both directions, forwarding, mailbox and recent sign-ins.

**Progress**:
- ✅ Closing and clearing: Close mailbox (delegated token forgotten, also on window
  close), ✕ Close on every object card, remove one / Clear on Recently used and
  Favourites, Clear on the activity log.
- ✅ 19b Role detection (maintainer's choices 2026-12-11: "in steps + diagnosis", the
  profile's admin choice is decided by the detection): `diamante.core.role` tries the
  admin login, reads `zimbraIsAdminAccount` / `zimbraIsDelegatedAdminAccount` on the
  account itself (`GetAccount`), reads a delegated admin's rights
  (`GetAllEffectiveRights`, grantee = itself) and falls back to the user login. Run by
  "Test connection" (GUI and `profile test`), at start and at every profile switch; the
  profile stores role, domains and check time and `use_admin` follows the role (the
  form shows it read-only). Role badge in the top bar; mail queues, health and history
  show the reason for a delegated admin (`ModuleInfo.global_only`); `diamante whoami
  --profile NAME [--json]` prints role, rights and the steps, for diagnosis on a real
  server. Not yet verified on a real server.
- ✅ 19c Reverse searches (maintainer's choices 2026-12-11: "walk the mailboxes" for
  the shares received, "a new page"): `diamante.modules.reverse`, page "Reverse
  searches" in Users and groups (one tab per search, grouped by kind, right-click to
  the cards) and `diamante reverse all|access|send|forward|appear`. Received shares:
  `GetShareInfo` per mailbox of the person's domain (every domain on request; at most
  20000 mailboxes), with progress and Stop keeping partial results; no delegated
  access. Send rights: the `sendAs` / `sendOnBehalfOf` grants (open point 22).
  Forwarding: `SearchDirectory` on `zimbraPrefMailForwardingAddress` (substring, split
  on commas: open point 18) and `zimbraMailForwardingAddress` for every address of the
  person, checked again client-side. Not yet verified on a real server.
- ✅ 19d Person card (maintainer's choices 2026-12-11: "enrich the account card",
  received shares "on request", open sessions "on request"): the account card, also
  opened by the top search, gets the tab "Seen from the other side" (the reverse
  searches without the mailbox walk, read with the card; `reverse_person` reuses the
  aliases and lists already read), the button "Find folders shared with this person"
  (`add_shares`, progress and Stop), "Open mailbox" (Mailbox page, same confirmation)
  and "Show open sessions" in Status and access (`GetSessions` of the server that
  answers, filtered; global admins only). Not yet verified on a real server.
- 19e Page review (maintainer's choices 2026-12-11: "page by page", each with
  before/after screenshots to approve; the "Dry run + read-only warning" bar at the
  bottom of every page that writes, the warning short; Overview quick actions grouped
  by section): ✅ Overview, ✅ Account (shared pieces: `ModulePage.write_bar`,
  `ModulePage.results_box`, `CardStart` on an empty card), ✅ Lists, ✅ Resources, ✅ Mail queues,
  ✅ Logins and lockouts, ✅ Health, ✅ History, ✅ Doctor, ✅ Onboarding, ✅ Bulk operations, ✅ Signatures, ✅ Mailbox,
  ✅ Watcher, ✅ Calendars, ✅ Compare, ✅ Domains and classes of service (from here in
  blocks of pages, one approval per block: maintainer's choice 2026-12-15), ✅ Who has
  access, ✅ Reverse searches, ✅ Find, ✅ Reports. The page review is complete.
- ✅ 19g Profile choosers (maintainer's choice 2026-12-11: the active profile is changed
  from Menu → Profiles only): the top bar shows the active profile's name (a label);
  Menu → Profiles marks it (✔ + "active", bold) and has "Use this profile" (the dialog
  closes); editing a profile no longer activates it, a new one still does; a profile in
  the command palette opens Menu → Profiles on it; Bulk operations and Compare hide
  their profile menus when only one profile is saved.
- 19f Password not saved (maintainer's choice 2026-12-11: like FileZilla's "Ask for
  password", asked once and kept in memory for the session only): ✅ core
  (`secrets.require_password`: keyring, then the session, then the installed asker),
  ✅ main window (`PasswordAsker` installed by `MainWindow`, callable from any page or
  worker thread; nothing asked at start, the Overview says to press Refresh; the role
  is found once the password is typed; the typed passwords are forgotten when the
  active profile changes; the new profile's own is kept), ✅ profile form ("Save the
  password in the system keyring", on for new profiles and for profiles whose password
  is in the keyring; unticked, the keyring entry is deleted and the password kept for
  the session; ticked again with nothing typed, the session password is saved; a new
  profile that does not save its password may be saved without one), ✅ CLI (asked in
  the terminal, prompt on stderr; without a terminal `check` is UNKNOWN; `profile
  forget-password`), ✅ README, SECURITY, CHANGELOG. Not yet verified on a real server.
- ✅ 19h Domain lists of a delegated admin (maintainer's choice 2026-12-15: Diamante
  filters, always saying so): `diamante.core.scope.scope_of(profile)` keeps the domains
  found by `GetAllEffectiveRights` (`role_domains`); a delegated admin with rights on
  every domain (new profile field `role_all_domains`) or whose rights could not be read
  is not filtered (then a warning line says the full list is shown). Domains and classes
  of service, Doctor and Reports show an info line; the CLI domain checks add it as a
  second output line and as `scope` in `--json`. The Doctor still uses every domain to
  tell internal from external forwarding. Not yet verified on a real server.

Version 1.2.0 (no tag unless asked).

## After 1.2.0 — first real-server checks and the desktop console ✅ (v1.3.0)

**Progress**:
- ✅ Doctor DNS servers and split DNS (maintainer's choice 2026-12-15, "all three
  points", after `check dns` on a real server reported SPF/DMARC missing that exist in
  public DNS: the computer asked an internal DNS server with its own copy of the zones):
  1. profile field `dns_servers` (IP addresses; empty = this computer's DNS), set in
     the profile form, on the Doctor page, with `doctor dns-servers`, or for one run
     with `--dns-server` (`doctor run`, `check dns`);
  2. the Doctor names the DNS servers that answered (page, export, CLI, `--json`);
  3. "Internal DNS" warning when the zone's SOA primary name server has an internal
     name or address. Not yet verified on a real server.
- ✅ `check quota` when `GetQuotaUsage` gives no limit (real server, 2026-12-15:
  every account had `limit` 0 and the line read "max 0.0%"; the server turned out to
  run Carbonio 26.9 with the unified quota): the line and the Health page say "no quota
  limit from GetQuotaUsage: unlimited, or the unified quota of 26.9+ (not read yet)";
  `--json` has `unlimited`. See open point 30.
- ✅ Values in words (maintainer 2026-12-15: "raw data is never welcome, the interface
  must always be friendly", after `domains show` on a real server printed
  `zimbraDomainCOSMaxAccounts` with class of service ids): `domains/text.py` turns
  domain settings and class of service policies into labelled values in words for the
  cards and the CLI text output; JSON and "all attributes" stay raw. Rule added to
  CLAUDE.md.
- ✅ Seats by size (maintainer 2026-12-15: the provider sells licences per mailbox size,
  one class of service per size with `zimbraDomainCOSMaxAccounts` per domain; name
  chosen: "seats by size", generic, with "often sold as licences" in the tooltip):
  domain and class of service cards, `domains show`, `check domain-limits`.
- ✅ Space used instead of the unified quota (maintainer 2026-12-15: "isn't showing the
  space of the mailboxes enough? we'd end up in a tangle"): with no quota limit from
  `GetQuotaUsage`, Health and the domain card list the largest mailboxes by space used
  (`sortBy` `totalUsed`). Reading the unified quota (open point 30) is set aside until
  Zextras documents it.
- ✅ Account card in words (the values-in-words rule of 2026-12-15 applied to the
  account card and `account show`, which still printed attribute names, TRUE/FALSE and
  generalized times): `accounts/text.py`; raw values in the new "All attributes" tab
  and in `--json`. Re-checked the SOAP API reference: still 4.36.3, no new quota or 2FA
  request (2026-12-19).
- ✅ Documentation check 2026-12-22: all the requests in use compared with their
  reference pages (4.36.3; every body the tests send, plus GetServerStats by hand): no
  unknown field, no deprecated request; the catalogues rebuilt from the attribute table
  5.5.0 (see CHANGELOG). The storage quota API is documented now (open point 30); 2FA in
  `AuthRequest` still is not (open point 2). The server seen on 2026-12-15 ran SOAP
  4.36.6, newer than the published reference.
- ✅ Confirmations and plan results in words (maintainer 2026-12-19: "what I really
  want is an understandable, user-friendly interface"; order chosen: confirmations
  first, then a page-by-page review): account plans (`accounts/plans.py`) built with
  i18n keys `plan.*`, attribute changes through `accounts/text.py`; then the plans of
  lists (`dlp.*`), resources (`rsp.*`), sessions (`lgp.*`), mailbox access (`shp.*`),
  queues (`qp.*`), delegated access (`mbp.*`), signatures (`sgp.*`), onboarding
  (`onp.*`) and bulk operations (`blk.*`, `csv.*`).
- ✅ Page-by-page review, first pass (every page rendered from the headless tests):
  queues (queue and filter names, sizes), Who has access and Reverse searches (grantee
  types, rights) in words; Health badge replaced at once. Seen and left as they are:
  the free/busy grid's hour header (two characters per hour, compact by design).

- ✅ Release 1.3.0 (2026-12-24, asked by the maintainer): official sources looked at again
  (reference 4.36.3, attribute table 5.5.0 with identical catalogues, quota API
  1.0.0-BETA, latest changelog 26.9.0: nothing new); packages built with Python 3.14,
  tests on 3.12 to 3.15, GitHub Actions updated.

**Ideas, not planned** (maintainer 2026-12-15):
- SSH to the server, beyond the terminal: left out for now. Reasons: hosted Carbonio
  services usually give customers no SSH access; CLAUDE.md says Diamante uses only the
  official APIs and never runs the server's commands; an EDR-watched PC running remote
  commands, and keeping the key of an all-powerful server user, are risks. If ever
  done, for self-managed servers only: a fixed list of read-only commands (e.g. the
  product version, reading an attribute), host-key verification, the key in the OS
  keyring, confirmation and audit log. Ask the maintainer before starting.

## After 1.3.0 — console parity ✅ (v1.4.0)

Maintainer 2026-12-27: "carry on, complete the project" (goal of 2026-12-22: the
alternative to the web admin console, every field with its own place). The official
admin panel guide (https://docs.zextras.com/carbonio/html/adminpanel/toc.html) was
compared with Diamante; the SOAP reference is still 4.36.3, the attribute table 5.5.0.

**Gap list** (functions of the admin panel with a documented API, in order of use):
1. Every setting of domains, classes of service and accounts (the forms covered about
   11 of 223 domain settings and 12 class of service policies).
2. Create and delete domains (CreateDomain, DeleteDomain); create, copy, rename, delete
   classes of service (CreateCos, CopyCos, RenameCos, DeleteCos).
3. Domain: test of the LDAP/AD authentication (CheckAuthConfig), GAL sync account
   (CreateGalSyncAccount, DeleteGalSyncAccount, SyncGalAccount, CheckGalConfig),
   certificates of virtual hosts (GetDomainCert, VerifyCertKey, UploadDomCert).
4. Storage volumes of a server (GetAllVolumes, CreateVolume, ModifyVolume, DeleteVolume,
   SetCurrentVolume).
5. Administrators: list (GetAllAdminAccounts), global administrator flag, delegated
   roles (groups of the domain; domain initialisation is documented for the CLI only).
6. Dynamic lists (CreateDistributionList `dynamic`), rename of lists and resources,
   system retention policies, mailbox maintenance (ReIndex, RecalculateMailboxCounts,
   GetMailbox, FlushCache).
7. SAML configuration (official REST API, authentication of the calls not stated).

**Not possible from documented APIs** (admin panel functions documented only for the
CLI or not at all): Operations, Notifications, Subscriptions, Backup administration and
account restore, Legal hold, HSM policies and S3 buckets, ActiveSync DoS filter, 2FA
policies and service credentials (`carbonio auth ...`), white-label logos upload.

**Progress**:
- ✅ 1. Every setting (2026-12-27): `tools/attr_catalog.py` now builds three catalogues.
  `accounts/features.json` (583; `scope` account / cos; labels in
  `tools/feature_labels.py` and `tools/policy_labels.py`, the rest in "advanced" by
  name), `domains/domain.json` (223; `tools/domain_labels.py` plus the labels of
  `tools/config_labels.py` for shared attributes). "All settings" tab (AttrTree) on
  the domain card (GetDomain `applyConfig` 1 = in effect, 0 = set on the domain) and on
  the class of service card; the account tab is "Settings and policies". Many values
  and long texts are edited in a window (`qt/dialogs.ask_text`). Not yet verified on a
  real server.
- ✅ 2. Domains and classes of service (2026-12-27): CreateDomain, DeleteDomain,
  CreateCos, CopyCos, RenameCos, DeleteCos (`domains/api.py`, `plans.py`); buttons on
  the page and the cards, entries in the "New" menu; typed name before a deletion.
  Not yet verified on a real server.
- ✅ 3. Domain checks and address book (2026-12-27): `domains/directory.py`,
  `qt_directory.py` (tab "Checks and address book"): CheckAuthConfig, CheckGalConfig,
  GetDomainCert, GAL sync accounts (GetDataSources, CreateGalSyncAccount,
  SyncGalAccount, DeleteGalSyncAccount). `core/redact.py` masks secret directory
  attributes (`a` elements named `*Password`, `*Key`…) in logs and raw views.
  Domain certificate upload and removal (2026-12-28, maintainer agreed): three PEM
  files read from disk, VerifyCertKey, then ModifyDomain of `zimbraSSLCertificate`
  (certificate followed by the chain: an assumption) and `zimbraSSLPrivateKey`; the
  key is never shown, logged or audited. UploadDomCert is not used (the upload that
  gives its `aid` is not in the reference). The words of `verifyResult` are not
  listed: only true / 1 / valid / ok count as accepted. The Proxy restart stays a
  server-side step. SAML: left out (maintainer 2026-12-28), its page does not say how
  to authenticate the calls.
  Not yet verified on a real server.
- ✅ 4. Storage volumes (2026-12-27): `servers/volumes.py`, `qt_volumes.py` (tab of the
  Servers page): GetAllVolumes, CreateVolume, ModifyVolume, SetCurrentVolume,
  DeleteVolume. Only for the mailbox server the profile connects to (the reference
  does not say how to address another one). Types 1 / 2 / 10 as on the reference
  page; the current volume is never deleted. Not yet verified on a real server.
- ✅ 5. Administrators (2026-12-27): module `admins` (GetAllAdminAccounts; ModifyAccount
  `zimbraIsAdminAccount` only from `admins/api.py`). Taking global administration
  away is refused from the signed-in account and from the last global administrator.
  Delegated roles are not changed (documented for the CLI only).
- ✅ 6 (part). Rename of lists and resources (RenameDistributionList,
  RenameCalendarResource) and mailbox maintenance on the account card
  (`accounts/maintenance.py`: GetMailbox, RecalculateMailboxCounts, ReIndex start /
  status / cancel; the words of ReIndex `status` are not listed on its page, unknown
  ones are shown as the server gives them). Dynamic lists (`CreateDistributionList` with `dynamic`,
  `memberURL`; `zimbraIsACLGroup` sent as FALSE because the attribute table marks it
  required and immutable in a dynamic group: an assumption to check on a real server).
  Still to do: system retention policies, FlushCache; 7 (SAML: its page does not say how to authenticate
  the calls, ask the maintainer).

- ✅ Release 1.4.0 (2026-12-28, asked by the maintainer): official sources looked at again
  (nothing new), documents and screenshots brought up to date; README split in two
  languages, new look for README and guides (maintainer). System retention policies,
  FlushCache and a write-only field for bind passwords stay open (TODO).

**Decisions**:
- The checks send only the attributes their reference pages list, with the values
  saved on the domain; the bind password is the one the server returns with the domain
  or one typed for the check (memory only). SyncGalAccount: `by="name"` for the data
  source (the page does not list the values of `by`): to verify on a real server.
- Deletions are refused before any request while the object is in use (a domain with
  accounts or not counted; a class of service used by accounts, named as default or in
  the account limits of a domain, or when a domain could not be counted). `default`
  and `defaultExternal` are never renamed or deleted. The reference does not say what
  the server itself refuses: Diamante's rule is the careful one.
- Names of new classes of service: letters, digits, dot, dash, underscore (Diamante's
  own rule; the reference gives none).
- Secrets kept in the directory (`*Password`, `zimbraPreAuthKey`, keys) are in no
  catalogue: never read into the GUI, never written. A write-only field for the bind
  passwords of an external LDAP is a later step (TODO).
- What a form of the card already edits is not repeated in the tree
  (`ACCOUNT_ELSEWHERE`, `COS_ELSEWHERE`, `domain_labels.ELSEWHERE`); the administrator
  flags of an account stay out until the Administrators page (step 5).

## After 1.4.0 — both languages everywhere ✅ (v1.4.1)

**Progress**:
- ✅ Italian and English everywhere (maintainer 2026-12-28: "put both languages everywhere,
  especially where one is missing"): Italian changelog from 0.1.0, ROADMAP and TODO in Italian;
  command help, errors and check results in the language of the settings (`core/i18n.tr`,
  `locales/source.it.json`, `cli/localize.py`), Qt's own texts (`qt/qttexts.py`). Still
  English: code, commits, `CLAUDE.md` (instructions for the tool), `LICENSE` (legal text),
  names and values read by programs (`--json`, Nagios states, perfdata).
- ✅ Release 1.4.1 (2026-12-28, asked by the maintainer): how to choose the language of the
  checks without the window is in the README; no Carbonio request changed.

## After 1.4.1 — find, compare and copy from anywhere ✅ (v1.5.0)

Maintainer 2026-12-29: the functions exist but are hard to reach when needed; also smarter,
more convenient functions and a more polished, modern look.

**Progress**:
- ✅ The same actions on every object (`qt/objects.py`): Compare… and Duplicate… first in every
  card and in the right-click menu of the lists; the other object is chosen by searching
  (`PickDialog`), never typed whole. Compare also reads resources and domains.
- ✅ Duplicate an account (the plan of `bulk/clone.py`), a list (`lists/plans.plan_duplicate`),
  a resource (`resources/plans.plan_duplicate`); a class of service was already copied.
- ✅ One search box for objects, pages and actions; "Search and compare" section; Overview with
  start cards; new look (`qt/theme.py`, `tools/make_ui_assets.py`); card sections that wrap
  and forms that reflow (`qt/tabs.py`); lists that fill by themselves.
- ✅ Compare in words (`compare/words.py`): labels from the card forms, then from the
  catalogues under their group; values as on the cards; technical names in the tooltip, in a
  column of the report and behind a switch. Used by the page, the CLI text, the report and Bulk.
- ✅ Every object card: sections as a list on the left (`SectionTabs.set_side`, set by
  `ObjectCard`), under headings where many (`ObjectCard.add_tab_group`). `ReflowArea` fits a
  section in steps: columns stacked, then form labels above their fields.
- ✅ Lists beside a card keep their columns inside their width (`qt/page.keep_in_width`).
- ✅ Duplicate a domain (`domains/plans.plan_duplicate_domain`, CreateDomain with attributes).
- ✅ Release 1.5.0 (2026-12-29, asked by the maintainer): official sources looked at again
  (nothing new), new screenshots, readable hint in the focused search box.

**Decisions**:
- No new request: CreateAccount, CreateDistributionList, AddDistributionListMember,
  CreateCalendarResource, GetCalendarResource and GetDomain were already used. Not yet verified
  on a real server.
- A copy never takes the password, aliases, mail or owners of the model; it is always a plan
  confirmed in the usual dialog (dry run, write mode, audit log).
- Lists are read by themselves only when the password is saved: nothing is asked just for
  opening a page.
- Copy of a domain (chosen without the maintainer, who may change it): only values set on the
  domain itself, among those Diamante can write. Never: status, type, description and notes,
  host names, the "access", "external" and "calendar" groups (addresses of the original and
  links to outside services), anything named like a certificate, key or password. The "auth",
  "gal", "galsync" and "autoprov" groups only when asked. An alias domain is refused. What
  stays behind is named in the plan, one note each.

