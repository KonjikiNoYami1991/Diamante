<p align="center"><img src="diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Changelog</h1>

<p align="center"><em>What is new in each version</em></p>

<p align="center"><b>English</b> · <a href="CHANGELOG.it.md">Italiano</a></p>

<p align="center">
  <a href="README.md">Home</a> ·
  <b>Changelog</b> ·
  <a href="docs/REAL_SERVER_CHECKS.md">Real server checks</a> ·
  <a href="docs/SOURCES.md">Official sources</a> ·
  <a href="SECURITY.md">Security</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

---

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.5.0] - 2026-12-29 — find, compare and copy from anywhere

### Before you use it
- **Duplicating was never tried on a real Carbonio server**, like every other change Diamante
  makes. Start with **Dry run** on and read the plan, then try on a test account, a test list
  and a test domain, and check the new object in the Carbonio console.
- After duplicating a domain, set what stays with the model yourself: host names, sign-in
  addresses, certificate, keys and passwords. The plan names them one by one.
- `diamante compare` now prints labels and values in words. A script that reads its text must
  use `--json`, which has not changed.

### Added
- **Compare… and Duplicate… on every object**: the first two buttons of every card (account,
  list, resource, domain, class of service) and the right-click menu of the lists. Compare asks
  for the other object by searching while you type, or takes the two to four rows selected in
  the list. Resources and domains can now be compared too (GetCalendarResource, GetDomain:
  private keys are compared by digest, never shown).
- **Duplicate an account, a list, a resource**: a new object like a model. Account: class of
  service, own settings and (if wanted) the same lists; never the password, aliases or mail.
  List: properties and members, or the rule of a dynamic list. Resource: type, booking rules,
  place and contact. Every copy is a plan shown whole and confirmed, with dry run and audit log.
  Not yet verified on a real server.
- **Duplicate a domain**: a new domain with the settings of a model (default class of service,
  account limits, sharing, mail, look, filters), as one CreateDomain. Never copied: status, host
  names and sign-in addresses, certificate, keys and passwords, accounts and lists; the
  connections to an outside directory (authentication, GAL, automatic account creation) only
  when asked, and without passwords. The plan lists every setting copied and names, one by one,
  those that stay behind. Not yet verified on a real server.
- **One search box**: the box at the top finds objects, pages and actions together; Enter opens
  the first result, or searches the whole directory in Find.
- **Overview "What do you want to do?"**: start cards (find, compare, duplicate a user, new
  employee, who has access, locked accounts…) instead of a wall of buttons; the quick actions
  are a tidy list by section.
- **Search and compare** section in the left bar: Find, Compare, Who has access and Reverse
  searches together.

### Changed
- **New look**: lighter panels, a dark top bar with a wide search box, clearer buttons, lists
  and menus; arrows of menus and number boxes drawn properly. Contrast still WCAG AA, tested.
- **Compare in words**: the table, the text output of `diamante compare` and the XLSX / PDF
  report show the label of each setting and the meaning of its values (Yes / No, states, sizes,
  durations) as the cards do, instead of attribute names and codes. The technical name is the
  tooltip of the row, a column of the report and what the filter also searches; "Technical
  names" shows everything as the server keeps it. `--json` and snapshots are unchanged.
- **Sections of every card in a list on the left**: account, domain, class of service, list and
  resource cards all show their sections down the left side, under headings where there are
  many (account: Account, Addresses and lists, Mail, Who can use it, Details), instead of rows
  of buttons. When the card is narrow the labels of a form go above their fields, so nothing
  is cut and nothing scrolls sideways.
- **Lists beside a card never scroll sideways**: the lists of accounts, distribution lists,
  resources, domains and classes of service keep their columns inside their width. The name
  stays whole, short columns too; longer texts are cut with "…" and shown whole in a tooltip.
- **Sections of a card never cut**: they wrap onto more rows instead of hiding behind scroll
  arrows, and columns of a form go one under the other when the card is narrow.
- **Accounts and Lists pages**: one box above the list (a whole address opens its card), the
  list fills by itself when the page opens (if the password is saved), "New…" beside the title,
  Reload beside Close. The Domains page reads its lists by itself too.

### Fixed
- The hint in the search box at the top was almost invisible in the light theme while the box
  was active, as it is when the window opens.

## [1.4.1] - 2026-12-28 — Italian and English everywhere

### Added
- **The command line in Italian and English**: help of every command, headings, usage errors,
  error messages and the summary line of the checks follow the language chosen in the settings
  (Italian by default). Before, they were in English only.
- The menus of text boxes and the other texts of Qt itself are in the chosen language too, like
  the tagline and the trademark notice in the window and in the reports.

### Changed
- **Monitoring**: the words after the state in `diamante check …` are now in the chosen language.
  States (`OK`, `WARNING`, `CRITICAL`, `UNKNOWN`), exit codes, performance data and the names in
  `--json` do not change. If your monitor searches the English words, use those instead, or set
  the language to English for the user that runs the checks (the README says how).

### Documentation
- The changelog is in Italian from the first version, and the roadmap and the to-do list have an
  Italian page too. Tests check that no text exists in one language only.

## [1.4.0] - 2026-12-28 — what the admin console does, on your desktop

### Before you use it
Diamante now covers the functions of the Carbonio admin panel that have a documented API:
every setting of domains, classes of service and accounts, creating and deleting them,
domain certificates, administrators, storage volumes, mailbox maintenance.

- Every request follows the official documentation (SOAP API reference 4.36.3, attribute
  table 5.5.0, checked again on 2026-12-28) and is tested against simulated answers. **No
  change was ever tried on a real server**, those of this version included. Start with write
  mode off, use the dry run, then try on a test account and a test domain.
- **Domain certificate**: try it on a test domain first. The certificate is stored followed by
  its authority chain, an order the documentation does not state, and it is used only after
  you restart the Carbonio Proxy on the server.
- **Dynamic lists** are created as lists that cannot be used to give rights
  (`zimbraIsACLGroup` FALSE): an assumption, not confirmed by the documentation.
- An administrator with two-factor authentication **cannot sign in** on Carbonio 26.6 or
  later: how to send the code is not documented.
- The unified quota is **read only**; the address of its API and the unit of its numbers are
  not confirmed.
- Not in Diamante, because there is no documented API or it is not complete enough: SAML,
  delegated administrator roles, backup and restore, notifications, subscriptions, legal
  hold, HSM and S3, two-factor policies, logo upload.
- The macOS package needs **macOS 14** or later.

### Added
- **Every setting of a domain**: the domain card has an *All settings* tab with 223 settings
  in groups (authentication with LDAP or Active Directory, sign-in pages, global address list
  and its synchronisation, automatic account creation, disclaimer, sharing, look of the web
  interfaces, administrator filters…), each with its own control and where its value comes
  from (the domain or the global configuration).
- **Every setting of a class of service**: the same tab on the class of service card, with
  the features, preferences and policies a class gives its accounts (password rules, sessions,
  retention, limits, mobile devices…).
- **Accounts**: the *Features and preferences* tab is now *Settings and policies*, 583
  settings instead of 260: contact and company data, delivery, IMAP and POP3, password and
  lockout rules, sessions, retention, limits, sharing, mobile device policies.
- **Create and delete domains; create, copy, rename and delete classes of service**, from the
  Domains and classes of service page and from the *New* menu. A deletion asks to type the name,
  and Diamante refuses it before asking the server while the domain still has accounts or the
  class is still used by accounts or domains; the classes of service every server has are never
  renamed or deleted.
- **Checks and address book** tab on the domain card: try the LDAP or Active Directory
  authentication with a user name and password, try the external address book with a search,
  read the domain's certificate, and create, synchronise again or delete the address book (GAL)
  synchronisation accounts.
- **Storage volumes** tab on the Servers and configuration page: the volumes of the mailbox
  server Diamante is connected to; create, modify, make current, delete.
- **Administrators** page: every global and delegated administrator with status and last
  sign-in; give or take away global administration (never from the account Diamante is signed
  in with, never from the last global administrator).
- **Domain certificate**: upload certificate, authority chain and private key from PEM
  files (the server verifies them first) or remove the domain's own certificate. The new
  certificate is used after the Carbonio Proxy is restarted on the server.
- **Dynamic distribution lists**: create one with its members rule (an LDAP query) and
  change the rule from the list card.
- **Mailbox** menu on the account card: size of the mailbox, recalculate space and folder
  counts, rebuild the search index (start, state, stop).
- **Rename** a distribution list or a calendar resource from its card.
- Settings with many values, scripts and message texts open in a window (the *…* button), one
  value per line.
- Passwords and keys kept in the directory (for example the password Carbonio uses to reach an
  external LDAP) are never shown and cannot be changed from these tabs.

### Changed
- The packages carry the current versions of the libraries (typer 0.30.1; the others as in
  1.3.0).

### Fixed
- Domains and classes of service: in a 1280-pixel window the list beside the card was squeezed
  until the domain names were cut; the buttons of *Checks and address book* now take two short
  rows.

### Documentation
- **Italian and English everywhere**: the security policy, contributing guide, official sources,
  real-server checks and changelog now exist in Italian too; the Italian part of the README has
  every command line example; release descriptions are in both languages. A test compares their
  structure.
- **README and guides with a new look**: the Italian README is now a page of its own
  ([README.it.md](README.it.md)); short tables with the details one click away, links between
  the guides, warnings that stand out, screenshots in English and Italian.
- README, official sources, security policy and real-server checks cover everything new in
  this version; new screenshots (all settings of a domain, administrators).

### Security
- The bind password of an external LDAP and similar secrets kept in the directory are masked in
  the *All attributes* tabs and in debug logs.

## [1.3.0] - 2026-12-24 — a desktop console for every setting

### Before you use it
The first release meant to replace the Carbonio web admin console: a new window, and forms
for accounts, domains, classes of service, servers and the global configuration.

- Every request follows the official documentation (SOAP API reference 4.36.3, attribute
  table 5.5.0, Carbonio 26.3 to 26.9) and is tested against simulated answers. Only some
  reads were tried on a real server (Carbonio 26.9); **no change was ever tried on one**.
  Start with write mode off, use the dry run, then try on a test account.
- An administrator with two-factor authentication **cannot sign in** on Carbonio 26.6 or
  later: how to send the code is not documented.
- The unified quota is **read only**; the address of its API and the unit of its numbers
  are not confirmed.
- The macOS package needs **macOS 14** or later.

### Added
- **Unified quota (Carbonio 26.06+), read only**: a *Unified quota* tab on the account
  card (limit in effect and where it comes from, total space used, status, space used by
  mail, Files and chats), on the domain card (the domain's cap) and on the class of
  service card (its limit), read when the tab is opened from the REST "Storage Quota
  API" (1.0.0-BETA). The reference gives neither the port and path of the API nor the
  unit of the numbers: the tab says so, shows the numbers as they are with their size
  "if in bytes", and a profile can name another address on its own host
  (`quota_api_url`; empty = the admin port). An unexpected answer is an error, never "no
  limit". Changing the quota is not offered. Not yet verified on a real server.
- **List on the left, card on the right**: the Accounts and Distribution lists pages
  have a list beside the card, like Domains and Resources: a filter (empty = all),
  "List" and the objects found with address, status in words and name (first 500,
  SearchDirectory); a click or Enter opens the card, and the open object is
  highlighted in the list.
- **Servers and configuration page**: the global configuration and every server in a
  list on the left, their settings on the right (730 settings: those in words in 17
  groups such as MTA and relay, anti-spam, anti-virus, attachments, IMAP, POP3, LMTP,
  web and ports, security, calendar, GAL, backup, logs, look of the web interfaces; the
  others, mostly Postfix and proxy values, under their own name in Advanced). Each row
  says where its value comes from (set on the server, from the global configuration,
  or the product default) and which services to restart; secrets, keys, certificates
  and values the server keeps for itself are left out. Right-click a row to remove its
  value. Changes are plans with confirmation, dry run and audit (GetAllConfig,
  GetServer, ModifyConfig, ModifyServer). `tools/attr_catalog.py` now builds both
  catalogues; the settings tree is shared (`qt/attrtree.py`, `core/attrcat.py`).
  Numbers and durations that are not set show "(not set)". Not yet verified on a real
  server.
- **Features and preferences of an account**: a new tab of the account card lists 260
  features and preferences (services such as calendar, contacts, files and chat; mail,
  writing, identities, notifications, cleanup, filters, calendar, contacts, security,
  look) in 13 groups, one control each (check box, choice in words, number with its
  limits, duration with unit, text), with where each value comes from (the account
  itself or its class of service), a search box and "only those set on the account".
  Right-click a row to go back to the class of service value. Only changed rows are
  sent (ModifyAccount). Names, types, allowed values and limits come from the official
  attribute table (`tools/attr_catalog.py` builds `accounts/features.json`); not yet verified on a real server.
- **Domains and classes of service can be changed**: the domain card's Settings tab is a
  form (description, status, default class of service, GAL mode, time zone, notes,
  account limit for the domain and per class of service, virtual host names, public
  service host name; the type is shown only) and the class of service card's Policies
  tab too (description, password length and age, lockout, retention of messages, trash
  and junk with number + unit, mobile sync, mailbox server pool as check boxes, notes).
  Only the fields that change are sent (ModifyDomain / ModifyCos), in words in the
  confirmation; the previous read-only view stays as Summary. Not yet verified on a
  real server.
- **Rename and delete an account** from its card (More menu): RenameAccount and
  DeleteAccount, each a plan with the usual confirmation, dry run and audit; deleting
  first asks to type the address and says it cannot be undone (Offboarding or the Closed
  status suggested instead). Not yet verified on a real server.
- **Account general data can be edited**: the General tab of the account card is a form
  (first name, last name, display name, description, class of service, hidden from the
  GAL, administrators' notes; "Save general data" shows the usual confirmation with
  classes of service by name), with the other general information read-only beside it.
- **Doctor DNS servers**: a profile can name the DNS servers (IP addresses) its DNS
  checks ask, for a computer whose own DNS is a company server with internal copies of
  the zones (split DNS). Empty = this computer's DNS, as before. Set in the profile form,
  on the Doctor page ("DNS servers", Save in profile) or with
  `diamante doctor dns-servers IP... --profile NAME` (`--clear` to empty it); for one
  run only, `--dns-server IP` on `doctor run` and `check dns`.
- The Doctor says which DNS servers answered ("DNS answers from this computer's DNS
  servers (…)" or "… from the profile's DNS servers (…)"), on the page, in the export,
  in `doctor run` and as `dns` in `check dns|doctor --json`.
- **Internal DNS** finding (warning): when the primary name server of a domain's zone
  (SOA) has an internal name (no dot, `.local`, `.lan`, `.internal`, `.corp`,
  `home.arpa`…) or an internal address (RFC 1918, RFC 6598, RFC 4193, loopback,
  link-local), the answers come from a company copy of the zone and the SPF, DMARC and
  DKIM results may not be what other mail servers see. Not yet verified on a real
  server.
- **Seats by size** (maintainer's choice of name 2026-12-15): the per-class account
  limits of a domain (`zimbraDomainCOSMaxAccounts`), which providers often sell as
  licences per mailbox size, now show the mailbox size of the class of service (its
  `zimbraMailQuota`, deprecated since 26.9), the seats, the free seats or how many
  accounts are over the limit ("over the limit" in words). On the domain card ("Accounts
  and seats by size"), on the class of service card (size in the header, seats and free
  per domain), in `domains show` ("Seats by size") and in `check domain-limits`
  (`example.org [mail-25gb, 25 GB] 3/1 (2 over)`; `--json` adds `size`, `free`,
  `over`). Status and perfdata unchanged.

### Changed
- **Aligned with the official attribute table 5.5.0** (docs.zextras.com/attr, checked
  2026-12-22; before, an older attrs.xml of the mailbox source): `tools/attr_catalog.py`
  now reads that table's data. New settings: Carbonio Storages, 12/24-hour time format,
  OTP setup wizard and OTP grace period with its end date (account), free/busy visible
  without signing in (domain and global configuration, 26.9), `carbonioMemcachedEndpoint`
  (26.3). No longer offered because deprecated: the old chat settings (26.3: use *Chats
  and video calls (WSC)*), Memcached address and port (26.3), domain quota settings and
  `zimbraReverseProxySNIEnabled` (26.9); an old value still shows in *All attributes* of
  an account. Not yet verified on a real server.
- **A more modern, accessible look**: rounded controls with more room, the main action
  of each page filled with the accent colour, tables with clear headers and row
  hover, tabs with an accent underline, panels as cards, slim scroll bars and menus
  in the same style. Borders, focus and accent now reach the WCAG non-text contrast
  (3:1) in every theme, checked by a test (`theme.UI_PAIRS`), as the text already did
  (4.5:1).
- **One hierarchy for every dialog** (`qt/dialogs.py`): every dialog belongs to the
  window it was opened from (a dialog opened from a dialog belongs to that dialog), is
  modal to that window only, opens centred on it, cancels with Esc and gives the
  keyboard focus back to the control it came from. Questions, messages and one-line
  inputs use the same helpers: buttons in the interface language (they showed Qt's
  English "Yes/No/Discard/OK" before) and, where work can be lost, the safe answer as
  default and Esc. A test checks that every dialog class uses the shared base.
- **Text size**: Ctrl + / Ctrl - / Ctrl 0 and three entries in the Menu make the text
  of the whole window bigger or smaller, from 80 % to 200 % of the system size (WCAG
  1.4.4), titles and sidebar included; kept in the settings. Changing it is instant
  (the fixed sizes are set on the widgets, not through the stylesheet).
- **Screen readers**: every table has a name (its columns until the page gives a
  better one), and results and errors in the status line are announced (Qt 6.8+). A
  test walks every page and checks that every control has a name and takes the
  keyboard focus.
- **Failures say what to do**: next to the technical detail, a line in words for an
  unreachable server (network, VPN, host name), a timeout (try again or raise the
  profile's timeout), a refused certificate, a refused sign-in, an expired session,
  missing rights and two-step verification.
- **Empty tables say what to do** ("Choose the sections and press Run the checks…")
  instead of staying blank.
- **Double click or Enter on a row opens it**: in tables with a right-click menu and
  no action of their own (e.g. Logins and lockouts, Find), the first entry that only
  reads runs, such as "Open account card"; entries that change something never run
  this way.
- **Unsaved changes are not lost silently**: opening another account, domain, class
  of service, server or the global configuration while a form has changes asks first
  (Discard / Cancel); reloading the same object after saving does not ask.
- **Window like a desktop admin console**: a coloured top bar (name, profile, status,
  search, a "New" menu to create an account, employee, list or resource), a primary bar
  on the left with one button per section (icon + words), a secondary bar with only the
  pages of that section (the last page opened there is remembered) and a breadcrumb
  above the page. The Overview has no secondary bar. Icons are simple line drawings of
  our own (`diamante/qt/icons.py`).
- **Organised views instead of text boxes**: the confirmation dialog and the
  "Results" of every page show the plan as a tree (one row per step, its details
  below, undo lines muted, outcome marked with icon, words and colour); Bulk shows its
  plans the same way; the Health dashboard shows services, mail queues and mailbox
  quotas as tables (problem rows marked, levels in words); the mail queue summary is a
  grouped table (item, messages). New shared widgets in `diamante/qt/outline.py`.
- Calendars: free/busy is a table (a row per person under each day, a column per
  step, hours in the header); each cell has its symbol, a tint and a tooltip in words.
- The Overview activity log and the Watcher events are lists with the time of each
  line; Signatures shows its details as a tree and the signature itself in a new
  Preview tab.
- **Account card in words**: the General and Status and access tabs and the text output
  of `diamante account show` show labels instead of attribute names, the account status
  and the class of service by name (`GetAllCos`, best effort in the CLI: the id when it
  cannot be read), Yes/No instead of TRUE/FALSE and local dates instead of generalized
  times; the last login appears once. A new **All attributes** tab keeps the raw
  attributes; `--json` stays raw.
- **Confirmations and results in words** for every change Diamante makes (accounts,
  logins and sessions, distribution lists, resources, mailbox access, mail queues,
  signatures, onboarding, bulk operations, delegated access to a mailbox): the
  confirmation dialog, the results box and the CLI show the plan in the chosen language,
  with attribute labels and values in words ("Status: Active → Locked", "give \"Send
  as\" to …", "/Inbox: … gets Read") instead of `zimbraAccountStatus: active -> locked`,
  `GrantRight sendAs …` or `FolderAction grant … perm r`; step results read done /
  simulated / not run / error, "undo" and "note" are translated, and so are the messages
  of the forms and of the bulk CSV checks. Attributes Diamante has no label for (bulk
  operations may copy any attribute) keep their name. The audit log keeps the raw
  attributes and rights in `details`.
- Page review, values in words: Mail queues show the queue and the filter field in
  words (the Postfix queue name stays in brackets) and message sizes as KB/MB instead of
  bytes (also in `diamante queue show`, with the summary kinds in words); Who has access
  and Reverse searches show the grantee type in words ("Person", "Group (list)", "All
  signed-in users"…), folder rights as a level ("Read", "Read and edit"…), known rights
  by name ("Send as") and a denied right as "(DENIED)" instead of `usr`, `r`, `DENY
  sendAs`, also in `diamante access` and `diamante reverse`.
- `check quota`: when no account read has a quota limit (`GetQuotaUsage` returns
  `limit` 0), the line says "no quota limit from GetQuotaUsage in N domain(s), M
  account(s): unlimited, or the unified quota of Carbonio 26.9+"
  instead of "max 0.0%"; `--json` adds `unlimited`. Status and perfdata unchanged
  (OK, `max_pct=0%`). Seen on a real server running Carbonio 26.9, where
  `GetQuotaUsage` returns `limit` 0 for every account although the class of service
  still carries a (deprecated) `zimbraMailQuota`.
- Health page, mailbox quotas: the same case says the server reports no quota limit:
  the mailboxes are unlimited, or the server uses the unified quota, shown
  in the cards; no empty "fullest mailboxes" list.
- When the server gives no quota limit (maintainer's choice 2026-12-15: show the space
  used, do not chase the unified quota), the Health page lists the **largest mailboxes
  by space used** (`GetQuotaUsage` `sortBy` `totalUsed`, mail only), and the domain
  card's "Fullest mailboxes" shows the largest by space used, without the quota and use
  columns. `check quota` is unchanged (no extra request); its `--json` has `largest`
  (empty there, filled for the dashboard).
- **Values in words** on the domain and class of service cards and in the text output
  of `diamante domains show` and `diamante cos show`: settings with their names
  instead of attribute names, classes of service by name in the per-class account
  limits (`zimbraDomainCOSMaxAccounts`), Yes/No, sizes in GB, quotas of 0 as
  "unlimited", durations as "30 days" (a Trash/Junk lifetime of 0 = kept, a lockout of
  0 = until an administrator unlocks it, as the attribute reference says), the GAL mode
  and domain type in words, and the mailbox servers of a class of service by name
  (`GetAllServers`, best effort: ids when it cannot be read). Deprecated quota
  attributes keep their mark. `--json` and the "all attributes" tab stay raw.
- **Packages built with Python 3.14** instead of 3.12: for Windows and macOS the build
  service has no 3.12 newer than 3.12.10 (April 2025), so the packages were missing the
  security fixes published since. They also carry the current versions of the libraries
  (PySide6 6.12.1, requests 2.34.2, pydantic 2.14.4, dnspython 2.9.2, reportlab 5.2.0…).
  This Qt version needs macOS 14 or later.
- **Python 3.14 and 3.15** supported and tested (from source: 3.12 to 3.15).
- GitHub Actions updated: `checkout` 7, `setup-python` 7.

### Fixed
- **Two wrong labels** in Features and preferences: the maximum size of chat files and of
  the group picture is in **MB**, not bytes, and the calendar reminder is off with **0**
  (-1 means at the time of the event).
- Bulk: a failed step was not reported as failed after the results were translated
  (the check looked for the English word); it now uses the step results.
- Health page: the status badge of a section is replaced at once on refresh (before, the
  old badge could stay on screen next to the new one until the next event).
- CLI on Windows: output piped into another program (e.g. `diamante compare account …
  | findstr quota`) crashed with `UnicodeEncodeError` on symbols such as `≠`, missing
  from the console code page (cp850/cp1252). Such characters are now replaced with `?`
  (seen on a real computer, 2026-12-15).

### Documentation
- **Official sources** ([docs/SOURCES.md](docs/SOURCES.md)): versions checked and when,
  a link for each SOAP request, the attribute table, the quota API, the sign-in guides,
  the administration guide and the mail DNS standards; what is not documented and what
  Diamante does about it; how to check again. A test keeps it equal to the code.
- **README** brought up to date with the new interface, with the Carbonio versions
  Diamante is written for and its known limits (2FA, unified quota read only, little
  tried on a real server); new screenshots, made by `tools/screenshots.py`.
- Health and `check quota` no longer say that the unified quota cannot be read: they
  point to the cards that show it.

## [1.2.0] - 2026-12-15 — M19 roles, reverse searches and a clearer interface

### Added
- `docs/REAL_SERVER_CHECKS.md`: read-only commands to check the open points of the
  ROADMAP on a real Carbonio server, phase by phase.
- **Password not saved** (M19, like FileZilla's "Ask for password"): a profile may keep
  its password out of the OS keyring. It is asked once, when first needed, and kept in
  memory only while Diamante is open. Not yet verified on a real server.
  - GUI: the dialog opens from any page, also for background work; nothing is asked
    at start (the Overview says to press Refresh) and the role is found once the
    password is typed; the typed passwords are forgotten when another profile becomes
    active.
  - Profile form: "Save the password in the system keyring" (on by default); unticked,
    the keyring entry is deleted and the password kept for the session.
  - CLI: asked in the terminal (prompt on stderr); without a terminal `check` commands
    exit UNKNOWN (3) saying the password must be saved;
    `diamante profile forget-password NAME`; `profile add --no-password` now means a
    profile that does not save it.
- **Domain lists of a delegated administrator** (M19): Diamante shows only the domains
  the delegated admin has rights on (found with `GetAllEffectiveRights`), and says so.
  Not yet verified on a real server.
  - Domains and classes of service, Doctor and Reports show the line "Delegated admin:
    only the domains you manage are shown (…)".
  - `diamante check quota|doctor|dns|domain-limits|forecast`: the same note as a second
    output line and as `scope` in `--json`; only those domains are checked.
  - Not filtered for a global admin, for a delegated admin with rights on every domain
    (`whoami` says so) or when the rights could not be read (then the line says the full
    list is shown).
- **Who is signed in** (M19): Diamante finds whether the profile's account is a global
  administrator, a delegated (domain) administrator or a user, at start, at every
  profile switch and with "Test connection" (admin login; `GetAccount` on itself for
  `zimbraIsAdminAccount` / `zimbraIsDelegatedAdminAccount`; `GetAllEffectiveRights` for
  a delegated admin's domains; user login when the admin login is refused). Not yet
  verified on a real server.
  - Role badge in the top bar, with the domains and the check time in its tooltip.
  - The profile keeps the role found; "Administrator login" is no longer ticked by hand:
    the form shows the role, read-only.
  - For a delegated administrator, Health, Mail queues and History show why they are
    for global administrators only, and the Overview tiles say so.
  - `diamante whoami --profile NAME [--json]`: role, rights by object type and the
    steps that found them, without secrets; `profile test` saves the role too and
    `profile list` shows it.
- **Reverse searches** (M19), a new page in Users and groups and `diamante reverse`:
  starting from a person, four answers in four tabs, read-only. Not yet verified on a
  real server.
  - *Can open*: rights held by the person or by the lists they belong to
    (`GetGrants`, grantee with `all=1`), and folders shared with them. No request lists
    the shares an account received, so the mailboxes of the person's domain (or of every
    domain, on request) are asked one by one (`GetShareInfo` with `owner`), keeping the
    shares for the person, an alias, one of their lists, their domain, every user or the
    public. Progress and Stop: a stopped walk keeps what it found and says the list is
    partial; mailboxes that cannot be read are counted.
  - *Can send for*: the `sendAs` / `sendOnBehalfOf` grants among those rights.
  - *Forwarded by*: accounts and resources whose forwarding (set by the user, or hidden
    and set by an administrator) points to the person or an alias (`SearchDirectory`).
  - *Appears in*: lists (also nested, with the list it comes through), aliases, lists
    the person owns, resources they are the contact of.
  - Right-click opens the account, list or resource card, or runs the searches on
    another person; Find and Who has access offer "Reverse searches on this person".
  - `diamante reverse all|access|send|forward|appear NAME --profile P [--all-domains]
    [--no-shares] [--json]`.

- **Person card** (M19): the account card, opened from the top search too, now also
  shows the person from the other side. Not yet verified on a real server.
  - New tab *Seen from the other side*: what the person can open, for whom they can
    send, who forwards mail to them and where they appear (the reverse searches),
    read with the card. The folders shared with the person are searched only with
    "Find folders shared with this person" (every mailbox of the domain, or of every
    domain), with progress and Stop.
  - *Open mailbox* in the action bar goes to the Mailbox page, which asks for write
    mode and confirmation as before (delegated access).
  - *Show open sessions* in Status and access: read on request (`GetSessions` lists
    every session of the server that answers; the person's are kept); global
    administrators only, a delegated administrator is told why.

### Changed
- **Choosing the profile** (M19): the active profile is changed from Menu → Profiles
  only. The top bar shows its name (account and server in the tooltip) instead of a
  drop-down; Menu → Profiles marks the active profile (✔ and "active") and has
  "Use this profile"; editing a profile no longer makes it the active one; a profile in
  the command palette opens Menu → Profiles on it. Bulk operations and Compare show
  their profile choices only when more than one profile is saved.
- Page review (M19), one page at a time with before/after screenshots:
  - Overview: the quick actions are grouped by sidebar section (Monitoring, Users and
    groups, Mailboxes and calendars, Administration), the section's name before its
    buttons; the titles of Favourites, Recently used and Activity are on one line.
  - Account: an empty page shows how to start and the accounts opened recently
    (favourites first, ★; double-click or Enter opens one) instead of a blank card
    with its buttons floating in the middle; the actions appear with the account.
    "Dry run" and a short read-only warning (full text in the tooltip) sit at the
    bottom of the page; Results appear only when a plan has run, with Clear.
  - Distribution lists and Resources: the same start panel (recent lists / resources),
    write bar at the bottom and results on demand; the resource table's headers are
    readable before anything is listed.
  - Mail queues: the actions on the selected messages share one line with the paging,
    under "On the selected messages:", and Flush (the whole queue) stands apart; the
    write bar is at the bottom.
  - Logins and lockouts: Dry run and the read-only warning move from the top to the
    write bar at the bottom; Results appear on demand; the filter says what it filters.
  - Health: before the first read each box says "Not read yet." in the normal font and
    the "press Refresh" hint is in the status line (gone after the first read).
  - History: the controls are on two lines, "Show: … Period: …" and recording.
  - Doctor: the explanation of the selected result is in an "Explanation" box, in the
    normal font, with a placeholder while nothing is selected.
  - Onboarding: Dry run and the read-only warning move from the form to the write bar
    at the bottom; Results appear on demand.
  - Bulk operations: each tab's plan is in a "Plans to apply" box that says what will
    appear there, with Dry run and Apply under it; the Clone account fields are aligned
    in a form.
  - Signatures: Dry run and the read-only warning move to the write bar at the bottom;
    the "how to start" hint is in the status line and a placeholder of Details.
  - Mailbox: the read-only warning is short and next to Open (full text in its tooltip),
    one line less; the search box is enabled once a mailbox is open; the "how to start"
    hint is a placeholder of the preview.
  - Watcher: Start, Stop, the state and the short read-only warning are on one line
    (full text in the tooltip); the "how to start" hint is a placeholder of the event
    list, no longer a fake first event.
  - Calendars: "Addresses separated by commas, spaces or new lines" is the placeholder
    (and tooltip) of People, not a note next to the button; the columns of "Common
    free slots" fit their headers.
  - Compare: the event period (From, To, calendars) is on its own line, shown only for
    "Calendar events"; the dates are no longer cut.
  - Domains and classes of service: the columns fit their headers, the list is wider
    than the card, and an empty card starts at the top with the domains / classes of
    service opened recently (the start panel of every card stays at the top when the
    list is empty).
  - Who has access, Reverse searches, Find: the results filter is on the right of the
    search options (or of the search), no longer on a line of its own. Who has access
    shows "Folder:" only for an account's folder and "Show the list members" only
    for a distribution list (hidden, no longer just disabled). The person card's
    "Reverse searches" tab has its filter on the right too.
  - Reports: the domain and days boxes are short; "Days without login" and the
    "Also grants on every mailbox" are shown only for the report they apply to; the
    privacy note is on the button line; the progress bar appears with the first
    Generate and the "Last report generated" box once there is one.

### Fixed
- Top bar badges ("Role to check", "READ ONLY"…) were cut on windows about 1200 pixels
  wide: they keep their full words now and the search box gives way.

## [1.1.0] - 2026-12-10 — M18 releases for every operating system

### Added
- Releases for **Linux** and **macOS** next to Windows, built by the public release
  workflow on version tags, each with the graphical interface and the command line:
  - Linux x86_64: `Diamante-<version>-linux-x86_64.AppImage` (glibc 2.35+). The command
    line is the same file run through a link named `diamante-cli` or with `--cli`.
  - macOS Apple Silicon: `Diamante-<version>-macos-arm64.zip` with `Diamante.app`; the
    command line is `Diamante.app/Contents/MacOS/diamante-cli`.
  - One `SHA256SUMS.txt` for every file of the release.
  - Nothing is code-signed (maintainer's decision): the README explains how to open the
    files on each system.
- Portable mode on Linux and macOS: `portable.flag` next to the `.AppImage` or next to
  `Diamante.app`.
- Release workflow "Run workflow": a trial build of all three systems that publishes
  nothing.
- Closing and clearing (asked after the first tries on a real server):
  - Mailbox: **Close mailbox** ends the delegated session in Diamante (the token is
    forgotten) and empties folders, messages, preview and the account box; the
    activity log notes it. Closing the window or changing profile ends it too.
  - Object cards (account, list, resource, domain, class of service): a **✕ Close**
    button empties the card and the name box.
  - Overview: right-click on Favourites or Recently used to open or remove one object
    (also the Delete key); **Clear** buttons for Recently used and for the activity log
    (the audit log is never touched). Nothing changes on the server.

### Changed
- The AppImage tools are downloaded at fixed versions (appimagetool 1.9.1, runtime
  20251108) and checked against SHA-256 digests before use.
- Documentation check (2026-12-10) against the official Carbonio changelogs 26.06.0 and
  26.09.0: no code change, because nothing they announce is documented in the SOAP API
  reference, which is still 4.36.3 (generated 2026-09-17). Recorded as open points:
  - Quota: 26.09 removes "the legacy V1 quota APIs" and the aggregate quota attributes
    in favour of a unified V2 model; 26.06 removes the class of service quota settings
    (CO-3478) and aligns the quota API responses (CO-3179). The reference still lists
    `GetQuotaUsage` unchanged and not deprecated, and documents no V2 quota request.
    Diamante already copes if it fails: `check quota` turns UNKNOWN naming the domains
    not readable (a new test covers it), History records the error, the quota report
    lists it, the domain card shows it (open point 30).
  - Two-factor authentication: since 26.06 `AuthRequest` can no longer skip the second
    factor (CO-3809). An account with 2FA on cannot sign in to Diamante; the fault is
    shown as "two-factor authentication, not supported yet" (open point 2).
  - Unauthenticated free/busy is off from 26.09: Diamante always asks it signed in, so
    nothing changes.
- Release workflow: `actions/upload-artifact` v4 → v7 and `actions/download-artifact`
  v4 → v8, which run on Node.js 24 (GitHub deprecates Node.js 20 on its runners; the
  trial build of 1.1.0 warned about it). Same inputs; checkout v5 and setup-python v6
  already run on Node.js 24.
- Release workflow: a release written and published on the GitHub site (which creates
  the tag) now gets the built files added to it, with "Diamante <tag>" as its title if
  it has none; before, the workflow tried to create the same release again and failed.
- Release notes come only from this file (`tools/release_notes.py`), never from GitHub's
  generated notes, and the workflow refuses notes holding a link to a Claude session;
  commit messages no longer carry the session link either.
  The notes are written as UTF-8 on every system (the Windows runner's console code
  page could not print them and stopped the first try).

## [1.0.0] - 2026-12-10 — M17 everyday tools for the IT service

### Added
- M17, step 17a — search as you type: the search box at the top looks up accounts,
  lists, aliases, resources and domains in the directory (admin profiles) after three
  characters, next to the matching recent objects; choosing a result opens it (the
  account card, the target of an alias; lists, domains and resources in Find for now).
  A domain administrator's search leaves domains out automatically. Read-only; not yet
  verified on a real server.
- M17, step 17b — every table can be exported from its right-click menu to Excel
  (XLSX) or CSV, exactly as shown: only the rows that pass the filter, groups kept
  (collapsible in Excel). Cells are always text, so data from the server can never run
  as a spreadsheet formula. Local only.
- M17, step 17c — new **Distribution lists** page: a list card with members (filter;
  paste many addresses at once to add or remove them), aliases, properties (display name,
  description, notes, Reply-To, share message to new members), owners (shown only) and
  every attribute; create and delete lists. Every change is confirmed step by step, with
  dry run, write mode and audit log (a deleted list's members and aliases stay in the
  audit log). Lists opened anywhere in Diamante open in their card. Enable it in the
  profile. Not yet verified on a real server.
- M17, step 17d — three new tabs in the account card: **Automatic reply** (on/off, optional
  start and end dates, a different reply for external senders), **Forwarding** (the user's
  forwarding, keep a local copy, hidden forwarding set by administrators) and **Send
  rights** (who may send as / on behalf of the account; grant and remove). New requests
  `GrantRight` and `RevokeRight`. A badge shows when the automatic reply is on. Every
  change is a plan with confirmation, dry run, write mode and audit log. The right names
  follow Zimbra and are not yet verified on a real server (open point 22).
- M17, step 17e — new **Resources** page: a card for rooms and equipment with booking
  rules (automatic accept, decline if busy, decline recurring meetings, allowed
  conflicts), place (capacity, site, building, floor, room), contact and every
  attribute; list the resources of a domain, create (never with a password) and delete
  them (type, properties and aliases kept in the audit log). Who may book is shown only
  (open point 23). New requests `GetAllCalendarResources`, `GetCalendarResource`,
  `CreateCalendarResource`, `ModifyCalendarResource`, `DeleteCalendarResource`.
- M17, step 17e — new **Access** tab in the account card (e.g. shared mailboxes such
  as office@): who may open the mailbox or which of its folders, with the level in
  words (read, read and edit, manage); give access to a user or a group on the whole
  mailbox or a folder and remove it, through audited delegated access. Whether
  subfolders follow a grant is not documented (open point 24).
- Every change of 17e is a plan with confirmation, dry run, write mode and audit log;
  resources and lists open in their own cards from the search box, recents and Find.
  Requests checked on the API reference 4.36.3; not yet verified on a real server.
- M17, step 17f — new **Onboarding** page (group "Users and groups") and command
  `diamante onboard`: a new employee from a template as one plan to confirm. A template
  holds the domain, the address pattern from given name and surname (lowercase, no
  accents or apostrophes, e.g. `{given}.{surname}`, `{g}{surname}`), alias patterns, the
  class of service, lists, fixed attributes (same rules as Bulk: never secret, system or
  personal identity attributes), whether a new password is required at the first login,
  an institutional signature (written through audited delegated access to the new
  mailbox) and access to shared mailboxes (e.g. office@, with the level). The plan:
  create the account, add aliases, add to lists, create the signature, give access to
  the shared mailboxes; the address and aliases are checked as free before anything is
  planned. The password is generated, shown once and never stored. Templates are saved
  on this computer per profile (`<config>/onboarding/<profile id>.json`, never secrets)
  and can be exported and imported as JSON to share with colleagues. No new request;
  not yet verified on a real server (a mailbox opened through delegated access right
  after it is created, open point 25).
- M17, step 17g — new **Logins and lockouts** page (group "Users and groups") and
  command `diamante logins locked|expiring|inactive|sessions|end-sessions`: accounts
  locked out by failed logins (still locked, until when, or lockout already over),
  failed logins recorded, passwords expired or expiring, accounts never used and
  accounts with no login for N days (new threshold "inactive days", 90), and the open
  sessions (web/SOAP, IMAP, admin) of the server that answers (`GetSessions`).
  Right-click an account to open its card, unlock it or end its web sessions.
- 17g — **Unlock** (page, account card, `diamante account unlock`) now sets the status
  back to active *and* clears the failed logins and the lockout time
  (`zimbraPasswordLockoutFailureTime`, `zimbraPasswordLockoutLockedTime`), read again
  just before planning; nothing is planned when the account is already active with no
  failed login recorded. Not yet verified on a real server (open point 26).
- 17g — **End web sessions** of a user through audited delegated access
  (`EndSession` with `all=1`); IMAP/POP clients may stay connected; not yet verified
  on a real server (open point 27). Every change is a plan with confirmation, dry run,
  write mode and audit log.
- 17g — the account card's "Status and access" tab starts with the logins in words:
  last login (rough estimate), password changed and expiry, failed login policy (from
  the class of service), failed logins recorded and the lockout.
- 17g — new monitoring check `diamante check lockouts [--warn N --crit N]`: number of
  accounts whose lockout is still running (profile thresholds `lockout_warn` 1 and
  `lockout_crit` 10). New requests `GetSessions` (urn:zimbraAdmin) and `EndSession`
  (urn:zimbraAccount).
- 17g documentation check: the SOAP API reference is still 4.36.3 and every request
  Diamante uses is still there; the attribute reference (data version 5.5.0) marks
  `zimbraLastLogonTimestamp` as ephemeral and "a rough estimate"; Carbonio 26.03 made
  the admin panel's "Last access" show the real last logon, 26.06 keeps web and admin
  sessions separate. No change breaks an existing feature.
- M17, step 17h — new **Domains and classes of service** page (group "Administration"),
  read-only, with two tabs. **Domains**: every domain with its status (in words),
  accounts per class of service against the account limits (`zimbraDomainMaxAccounts`
  and `zimbraDomainCOSMaxAccounts`, "near the limit" / "at the limit" in words), the
  default class of service (the domain's or the server's), alias domains, and a domain
  card with settings, accounts and limits, the fullest mailboxes and every attribute.
  **Classes of service**: every class of service with how many accounts use it and of
  which domains it is the default; a card with its policies (password, lockout,
  lifetimes, mobile sync), who uses it (accounts per domain, and on request the
  accounts themselves, also those that get it as the domain default) and every
  attribute. Domains and classes of service opened from the search box, recent items
  or Find now open in their card (Find stays the fallback when the page is off).
- 17h — commands `diamante domains list|show` and `diamante cos list|show|usage`
  (`--json`; `cos usage --accounts` lists the accounts), and the monitoring check
  `diamante check domain-limits [--warn N --crit N]`: the highest percentage of an
  account limit in use (new profile thresholds `domain_limit_warn_pct` 85 and
  `domain_limit_crit_pct` 95; UNKNOWN when a domain with a limit could not be counted).
  New requests `CountAccount` and `GetDomain`.
  Not yet verified on a real server (open points 30–31).
- 17h documentation check: the SOAP API reference is still 4.36.3. The attribute
  reference marks `zimbraMailQuota`, `zimbraMailDomainQuota`, the domain aggregate quota
  attributes and `zimbraDomainAdminMaxMailQuota` deprecated since 26.9.0, "in favor of
  the new unified quota management system": Carbonio 26.06 introduced one quota for
  mail, files and chat, and 26.09 removed the "V1" quota APIs. Diamante never writes
  these attributes; the cards mark them "deprecated" when set. Whether
  `GetQuotaUsage` (Health, `check quota`, History and forecast, the Doctor's quota
  report) still answers on 26.09 is not documented: nothing was changed, the domain
  card shows its error instead of failing (open point 30).

### Fixed
- The generated password of a new account (or of a password reset) is now shown as soon
  as the account step succeeds, also when a later step of the same plan fails (GUI and
  CLI); before, it was lost.

### Changed
- README (English and Italian) reorganised: features grouped like the sidebar, a
  "safe by design" summary, command-line examples in collapsible sections, and the
  Italian section brought up to date with the English one.

## [0.17.0] - 2026-12-09 — M16 modern, accessible interface (Qt)

### Changed
- `diamante-gui` (and `Diamante.exe`) now open the new Qt (PySide6-Essentials)
  interface: grouped sidebar, Overview, object cards, right-click menus, global search,
  command palette, WCAG AA themes. Every section works there with the same safety flow
  as before (write mode, confirmation of every change, dry run, audit log). Not yet
  verified on a real server.
- The Windows build ships Qt instead of Tk; the command-line build still contains no
  GUI code. `tools/build.py` also starts the GUI executable in a smoke test
  (`Diamante --smoke-test`: offscreen, empty configuration, no server contacted).
- Overview: quick actions wrap in a grid, so their labels are never cut off when every
  module is enabled.

### Removed
- The CustomTkinter interface (`diamante/gui/`, the modules' `gui.py`) and the
  `customtkinter` dependency; the `diamante-qt` preview command (use `diamante-gui`).

### Added
- M16, first step: new Qt (PySide6-Essentials) interface. Sidebar
  navigation, profile selector, TLS and write-mode badges with icon and words, light /
  dark / high-contrast / follow-the-system themes (the system's high-contrast setting
  always wins; WCAG AA contrast of every text pair checked by a test), visible keyboard
  focus, accessible names, profile form and first-run wizard, confirmation dialog,
  settings and about. Command palette (Ctrl+K), Ctrl+1…9 to jump to a section,
  favourite sections (shown first) and recently used objects per profile (names only,
  `<config>/recents/<profile id>.json`).
- Theme "system" (follow the operating system) for profiles and settings.
- M16, step 16c1 — professional structure of the Qt interface: sidebar in collapsible
  groups (Monitoring, Users and groups, Mailboxes and calendars, Administration; the
  open/closed state is remembered, favourites in their own group); Overview page with
  status tiles (server, services, queues, quotas), quick actions, favourites, recent
  objects and activity; global search box (Ctrl+F); menu button for profiles,
  settings and about. Accounts are shown as a card: status badges, a Status menu, reset
  password and offboarding, tabs General (filterable attributes), Aliases, Lists and
  Status and access. Every table has a right-click menu (copy rows, copy the whole
  table, plus the page's actions; actions that change Carbonio still ask for
  confirmation) and Ctrl+C.
- M16, step 16c2 — signatures, mailbox, watcher and calendars in the Qt interface.
  Signatures: HTML and text editors in tabs, the three steps (preview, check mailboxes,
  apply) on one bar, results per account in a table. Mailbox: folders, messages and
  preview side by side, export from the right-click menu, delegated mailboxes in
  "recently used". Watcher: state badge and event log; the watch stops when the window
  closes or the profile changes. Calendars: date and time pickers, the free/busy grid
  next to a copyable table of common free slots. Opening another person's mailbox and
  every signature change still ask for confirmation and are audited.
- M16, step 16c3 — who has access, find, Doctor and audit reports in the Qt interface:
  every section now works there. Results are grouped in expandable rows; problems
  (denied rights, conflicts, cycles, critical findings) are written in words and
  coloured. Right-click connects the sections: open a person's account card, see who
  has access to them, show the tree of a list. Reports show progress, can be
  cancelled, list the files written and open their folder.
- M16, second step: health, mail queue, accounts, bulk, compare and history now work in
  the Qt interface, with the same safety flow as the old one (write mode, a
  confirmation listing every change, dry run forced on read-only profiles, audit log,
  secrets redacted from errors). History charts are drawn with QPainter: series differ
  by colour and dash pattern, are named in a legend, and the same numbers are in the
  table and in the chart's accessible description. Accounts opened and objects compared
  are added to "recently used".

## [0.16.0] - 2026-12-07 — M15 bulk operations

### Added
- Bulk module (admin profiles, write mode). Every change is a plan shown in full, with
  confirmation, dry run, write mode on the receiving profile and the audit log.
  - Granular alignment: one source and one or more receivers (accounts, classes of
    service, distribution lists, calendar shares), also on another profile. Choose whole
    attributes, single values of multi-value attributes, single aliases, list
    memberships, list members, single shares, or every difference of a section. Accounts
    are read with their own values only (`applyCos=0`): what comes from the COS is never
    copied; the COS is matched by name on the receiver's server. Aliases are moved on the
    same server (an address cannot belong to two accounts). Calendar shares are given or
    revoked on the receiver's folder with the same path through audited delegated access.
  - Clone an account: a new account with the COS, the lists and the attributes of a
    model (all or chosen ones), plus its own names; optional generated password shown once.
  - Bulk CSV: one row per account (`account`, attribute columns, `name[]` for several
    values, `cos`, `+alias`/`-alias`, `+liste`/`-liste`); empty cell = unchanged,
    `(empty)` = remove; row-by-row preview, a failing row does not stop the others.
  - Deny-list instead of an allow-list: identity, system and secret attributes are never
    written; personal identity attributes (names, sender identities) are never copied.
- `diamante bulk align|clone|csv|template`; "Bulk" GUI tab (Align, Clone account, CSV).
- Requests: `ModifyCos`, `ModifyDistributionList` (urn:zimbraAdmin), `FolderAction`
  `grant` / `!grant` (urn:zimbraMail); `GetShareInfo` `folderId` / `granteeId` now read.

### Not done
- List owners are compared but not changed: no documented admin request changes them
  (open point 19).

## [0.15.0] - 2026-12-07 — M14 history dashboard

### Added
- History module (admin profiles; the server is only read): services, mail queues (per
  MTA and per queue) and the quota of every mailbox with a finite quota recorded in a
  local SQLite file per profile (`<config>/history/<profile id>.sqlite3`; quota once per
  mailbox per day), pruned after the profile's retention (default 400 days).
  `GetServiceStatus`, `GetAllServers`, `GetMailQueueInfo`, `GetAllDomains`,
  `GetQuotaUsage` (every page, `sortBy=totalUsed`).
- Quota forecast: a least-squares line through the recent readings (at least 3 over 2
  days) gives the growth per day and the estimated day each mailbox reaches its quota.
- `diamante history record|show|forecast|prune|info` (`record` is meant for a scheduled
  task) and `diamante check forecast` (mailboxes full within N days, from the local
  history; `--record` reads the server first; stale history is UNKNOWN).
- "History" GUI tab: queues, services and quotas over 1–365 days, line charts drawn on
  the canvas (series told apart by dash pattern and legend, not only colour), the same
  numbers in a table, "Record now" and automatic recording while the tab is open.
- Profile: history retention and forecast thresholds (days), also in the profile form.

## [0.14.0] - 2026-12-07 — M13 Doctor

### Added
- Doctor module (read-only): every finding has a severity in words (OK, INFO, WARNING,
  CRITICAL), a one-line detail and an explanation of why it matters.
  - Directory (admin): forwarding to domains not on the server (and without a local
    copy), forwarding loops, forwarding to addresses nobody uses, empty lists, lists
    without owners, closed or locked accounts still in lists, auto-replies active for
    long, accounts never used, passwords expiring or expired (`zimbraPasswordMaxAge`
    inherited from the COS), administrators not logging in for long.
  - Access (admin): rights held by, or given on, closed / locked accounts, and folders
    they still share.
  - TLS certificate on the profile's user and admin ports: days before expiry and trust
    with the profile's TLS settings (read with a short handshake, nothing sent).
  - Mail DNS of the domains with the computer's resolver: MX (and their addresses), SPF
    (one record, final `all`, DNS-lookup limit), DMARC (policy, reports), DKIM for the
    selectors saved in the profile or given on the command line.
  - `diamante doctor run` (`--section`, `--domain`, `--dkim-selector`, `--problems`,
    `--explain`, `--json`, `--export` XLSX/PDF), `diamante doctor selectors`, and the
    monitoring checks `diamante check doctor|cert|dns`.
  - "Doctor" GUI tab: sections, domains, DKIM selectors (saved in the profile), problems
    only, explanation of the selected finding, export.
- Profile: Doctor thresholds in days (certificate warning/critical, password expiry,
  auto-reply, never-used accounts, inactive administrators) and DKIM selectors, also in
  the profile form.
- Dependency: `dnspython` (ISC licence) for the DNS checks.

## [0.13.0] - 2026-12-07 — M12 search everywhere + nested lists

### Added
- Find module (read-only, admin profiles), CLI `diamante find`:
  - `text`: one search over accounts, distribution lists, aliases and resources
    (address, aliases, name, display name, uid), optionally of one domain, capped at
    1000 results. The text is escaped (RFC 2254) before it goes into the LDAP filter.
  - `owner`: whose is this address: the accounts, lists or resources using it and the
    alias entries with that name; a conflict (more than one object) and aliases pointing
    nowhere are reported in words (exit 1).
  - `conflicts`: addresses used by more than one object and orphan aliases, for all
    domains or one (exit 1 when something is found).
  - `tree`: the members of a list with nested lists opened, cycles reported, and the
    actual recipients (`--recipients`); depth and size are capped.
  - `SearchDirectory`, `GetAllDistributionLists`, `GetDistributionList`.
- "Find" GUI tab with the same four questions, a filter and problems marked in words.

### Changed
- CLAUDE.md lists the official documentation sources and the requests in use, to be
  re-checked for changes at every update.

## [0.12.0] - 2026-12-07 — M11 who has access + snapshots

### Added
- Who-has-access module (read-only, admin profiles): for an account (grants on it and on
  its domain, folders it shares), a distribution list (grants, owners, members) or a
  folder and its subfolders (shares): who, which right or share rights, on what; denied
  rights marked in words. Group grantees can be expanded into people, recursively with a
  cycle guard, showing the chain of nested lists ("via staff → it"). `GetGrants`,
  `GetShareInfo`, `GetDistributionList`, `GetAllDistributionLists`.
  `diamante access account|dl|folder`.
- Snapshots: accounts, classes of service, lists and calendar permissions saved as JSON in
  the config folder (no secrets; calendar events never saved) and compared later with
  their live state: `diamante snapshot save|list|diff` (diff exit 0 unchanged, 1 changed),
  "Save snapshots" and "Compare with the latest snapshot" in the Compare tab.

### Changed
- The key of the secret digests is kept in the OS keyring (created on first use), so
  digests stay comparable between runs and in snapshots; a per-process key is used when
  no keyring works.

## [0.11.0] - 2026-12-07 — M10 calendars

### Added
- Calendars module (read-only): free/busy of several people side by side
  (`GetFreeBusy`), one row per person and one character per step with a legend in words,
  and the slots in which everybody is free; working hours, step (15/30/60 min), weekends,
  tentative events and shortest slot are configurable. Time without data is never
  counted as free. An admin profile reads free/busy as its own account on the user
  endpoint (no delegated access). `diamante calendar freebusy` (exit 0 = a common free
  slot exists, 1 = none).
- Compare: calendar permissions (`GetShareInfo`: which calendars each account shares,
  with whom and with which rights) and calendar events in a date range (`Search`
  `types=appointment` with expanded occurrences; missing, extra, moved or renamed
  meetings matched by their iCalendar UID). Other people's calendars open only through
  delegated access: write mode, a confirmation listing every calendar, one audit entry
  each. `diamante compare calendar|events`.
- Roadmap: granular alignment of two or more compared objects (M15).

## [0.10.0] - 2026-12-07 — M9 compare

### Added
- Compare module (read-only, admin profiles): two to four accounts, classes of service or
  distribution lists side by side, each read from any saved profile, so the same object
  can be compared between servers (`GetAccount`, `GetAccountMembership`, `GetAllCos`,
  `GetCos`, `GetDistributionList`).
- Accounts: every attribute, effective (inherited from the COS) or set on the account
  only; COS shown by name; aliases and list memberships (direct or via another list).
  Lists: settings, members (paged) and owners. Classes of service: every setting; values
  withheld by the server for permission reasons are marked.
- Identity and bookkeeping attributes (IDs, names, `...Timestamp`) hidden unless asked
  for; secret attributes (`userPassword`, keys, two-factor secrets…) are replaced by a
  per-run keyed digest when read, so they are reported only as "same" / "different".
- GUI tab: one profile per object, differences-only switch, text filter, copy (Ctrl+C),
  status in words and symbols; export to XLSX/PDF.
- `diamante compare account|cos|dl` with `--other-profile`, `--set-only`, `--all`,
  `--show-hidden`, `--json`, `--export`; exit code 0 identical, 1 differences, 2 error.
- Roadmap: M10 calendars, M11 "who has access" and snapshots, M12 PySide6 GUI.

### Changed
- Report columns accept a literal header (used for the compared objects' names).

## [0.9.0] - 2026-12-07 — M8 packaging & release

### Added
- Windows executables built with PyInstaller from `packaging/diamante.spec`:
  `Diamante.exe` (GUI, no console) and `diamante-cli.exe` (console; same commands as
  `diamante`), each as a single file and, together, as an "onedir" zip that unpacks
  nothing to `%TEMP%` at start-up (preferred where an EDR runs). UPX is never used.
- Windows version resources generated from `diamante.__version__` (company and copyright
  "Diamante contributors", trademark notice) by `tools/version_info.py`.
- `tools/build.py`: builds both layouts, smoke-runs `diamante-cli version`, writes
  `SHA256SUMS.txt`.
- Release workflow: a `v*` tag matching `__version__` runs the tests, builds and smoke
  tests the executables and publishes them with `SHA256SUMS.txt` in a GitHub Release.
- CI: a Windows job builds the onedir layout and smoke-tests it on every push.
- Optional dependency group `build` (`pip install -e .[build]`).

## [0.8.0] - 2026-12-04 — M7 real-time mailbox watcher

### Added
- Watcher module: watches one folder of a mailbox with `CreateWaitSet` / `WaitSet`
  (long-poll) / `DestroyWaitSet`; every notification, reconnect or 5 minutes without
  notifications triggers a catch-up search of the folder by descending ID.
- Checkpoint per watch (high-water mark + message in progress, atomic writes): no message
  is processed twice, also after a crash (an interrupted message is reported, not
  reprocessed). The first run starts from the newest message (`--backlog N` to include
  older ones).
- Reconnect with exponential backoff (2 s to 5 min); an expired long-poll is not an error.
- Built-in rules (plain classes in the package; nothing loaded from outside):
  `log` (`messages.csv`), `export` (EML + PDF + attachments, as the mailbox module) and
  `pec` (certified mail envelopes and receipts recognised from `X-Trasporto` /
  `X-Ricevuta`; `daticert.xml` and `postacert.eml` saved; `pec-register.csv`). Rules only
  read the mailbox and run isolated: one failing rule does not stop the others.
- CSV cells that a spreadsheet would run as formulas are neutralised; `daticert.xml` with
  a DTD is not parsed.
- Another user's mailbox is watched through delegated access (admin profile, write mode,
  confirmation, audit entry).
- CLI: `diamante watch rules|run|status` (`run --once` for schedulers). GUI Watcher tab.
- `SoapClient.call(timeout=...)` for long-polls; `RequestTimeout` for read timeouts.

## [0.7.0] - 2026-12-04 — M6 mailbox browser & export

### Added
- Mailbox module: folder tree with counts (`GetFolder`), paged search with the server
  query language (`Search`, messages only), message preview from the original MIME
  (`GetMsg raw=1`). Nothing is ever marked as read.
- A user profile opens its own mailbox. An admin profile opens another account's mailbox
  only through delegated access: write mode, confirmation, one audit entry per open.
- Export per message, into the chosen folder only: original `message.eml`, `message.pdf`
  (headers, text body, attachments with size and SHA-256; reproducible bytes) and
  `attachments/`. File names are sanitised (Windows device names, path parts, reserved
  characters) and every path is checked against the export folder. Each export is
  recorded in the audit log (account, folder, message IDs).
- Signed `.p7m` files (CMS SignedData, DER/BER/Base64, nested signatures) and S/MIME
  `smime.p7m` messages: the original is kept and the signed content extracted with a
  small pure-Python reader. The signature is **not** verified (the PDF says so).
- `SoapClient.fetch`: authenticated download (`ZM_AUTH_TOKEN` cookie) of the content URL
  the server returns for large or non-ASCII messages; only https on the profile's own
  host, no redirects, size limit.
- CLI: `diamante mailbox folders|search|export`. GUI Mailbox tab.

## [0.6.0] - 2026-12-04 — M5 institutional signatures

### Added
- Signatures module (admin profiles): HTML and/or text templates with `{{attribute}}`
  placeholders from a fixed list of documented account attributes (unknown placeholders are
  rejected; values are HTML-escaped in HTML templates; a line whose placeholders are all
  empty is dropped). Pure substitution: nothing is evaluated.
- Read-only preview per account or per domain (`GetAccount` / `SearchDirectory`; closed
  accounts skipped), saved as files if wanted. The preview is exactly what is pushed.
- Delegated sessions (`DelegateAuthRequest`) on the user endpoint, re-delegated when the
  token expires, never using a password. Opening one is delegated access: write mode,
  confirmation and one audit entry per mailbox, also when only reading.
- Per-account decision and diff (`GetSignatures`, `GetPrefs`): create, update, unchanged, or
  *exists* (a different signature with the same name is never overwritten unless asked).
  Optionally set it as default for new mail and replies (`ModifyPrefs`).
- Push with `CreateSignature` / `ModifySignature`, dry run, one audit entry per account;
  a failure on one account does not stop the others.
- CLI: `diamante signature placeholders|preview|push`. GUI Signatures tab.

## [0.5.0] - 2026-12-04 — M4 account lifecycle & offboarding

### Added
- Accounts module (admin profiles): look up an account (attributes, aliases, COS,
  distribution lists including indirect ones) with `GetAccount`, `GetAccountMembership`,
  `GetAllCos`.
- Account changes as **plans** built from the current state, each step with a rollback
  note: create (`CreateAccount`), modify a documented allow-list of attributes
  (`ModifyAccount`), lock/unlock (`zimbraAccountStatus`), aliases (`Add/RemoveAccountAlias`),
  distribution lists (`Add/RemoveDistributionListMember`), password reset (`SetPassword`,
  server policy warnings reported).
- Offboarding wizard: lock (locked/closed/maintenance), hide from the GAL, forwarding with
  or without a local copy, automatic reply, administrator note, removal from every direct
  distribution list (the exact member address is looked up, alias included) and of aliases.
  Indirect and dynamic list memberships are reported, not changed.
- Plans run step by step through the write gate: dry run walks the same steps without any
  write request; execution stops at the first failure and reports later steps as not run;
  one audit entry per step.
- Generated passwords (`secrets` module) are shown once and never written to logs or the
  audit log.
- CLI: `diamante account show|cos|create|set|lock|unlock|alias|lists|password|offboard`.
- GUI Accounts tab with offboarding and new-account dialogs.

### Fixed
- GUI: closing a dialog within ~200 ms of opening it could crash Tk 9 (Python 3.15 on
  Windows); dialogs now share a base class that defers the real destroy.

## [0.4.0] - 2026-12-04 — M3 mail queue

### Added
- Mail queue module (admin profiles): browse any queue of any MTA (`GetMailQueue`) with
  summaries (reasons, senders, recipient domains...), filters, paging and forced rescans.
- Queue actions **hold / release / requeue / delete** by message ID (`MailQueueAction`)
  and **flush** of an MTA (`MailQueueFlush`), only with the profile's write mode.
- `diamante.core.writes`: the single gate for every write action — refuses to send when
  write mode is off, dry run (sends nothing, not even a login), one audit-log entry per
  action including dry runs and failures; write requests are never retried automatically.
- GUI confirmation dialog listing every object that will change; the confirm button stays
  disabled until "I have checked the list" is ticked.
- CLI: `diamante queue list|show|action|flush` with `--dry-run` and confirmation
  (`--yes` to skip it in scripts).

## [0.3.0] - 2026-12-04 — M2 audit reports

### Added
- Audit reports module (read-only, admin profiles), exported to XLSX and PDF:
  - **Inactive accounts**: no login for N days (default 90) or never logged in
    (`SearchDirectory` with `zimbraLastLogonTimestamp`; the value is a server-side estimate).
  - **Administrators and grants**: global and delegated admins, grants held by delegated
    admins, grants on every domain and optionally on every mailbox (`GetGrants`).
  - **Shared folders** of every mailbox (`GetShareInfo`).
  - **Distribution lists**: members, owners and lists per member
    (`GetAllDistributionLists`, `GetDistributionList`, paged).
  - **Mailbox quota**: used space, quota and percentage of every mailbox (`GetQuotaUsage`).
- `diamante report inactive|grants|shares|dl|quota --profile NAME [--domain D] [--days N]
  [--include-mailboxes] [--format xlsx,pdf] [--output DIR]`.
- GUI Reports tab: parameters, formats, output folder, progress bar and cancel.
- Errors on single items (one mailbox, one list) go to an "Errors" sheet instead of
  aborting the report; missing rights on the first item abort with a clear message.
- XLSX: one sheet per table plus an "Info" sheet, typed cells, autofilter, frozen header;
  server values are always written as text (no formula injection).

### Fixed
- CI: GUI tests skip instead of failing when the runner's Tcl installation cannot load
  `init.tcl` (intermittent on GitHub windows-latest with Python 3.13).
- CI: actions updated to `checkout@v5` and `setup-python@v6` (Node 24).

## [0.2.0] - 2026-12-04 — M1 health & monitoring

### Added
- Health module (read-only, admin profiles): `CheckHealth`, `GetServiceStatus`,
  `GetAllServers` (MTAs), `GetMailQueueInfo` (all MTAs queried in parallel),
  `GetAllDomains` + `GetQuotaUsage` (per domain, across all mailbox servers, paged).
- `diamante check health|services|queue|quota`: Nagios-style one-line output with perfdata,
  `--json`, exit codes 0/1/2/3; any failure is UNKNOWN (3).
- Thresholds per profile (quota %, queue messages), overridable with `--warn/--crit`.
- GUI Health tab: four status cards, manual and automatic refresh (60 s), worker thread.
- Profile form: module selection and threshold fields.
- `SoapClient.fork()` for thread-safe parallel requests sharing one login.

### Changed
- New profiles enable the `health` module by default.
- The dashboard logs in once before running the checks (a wrong password is not retried).

## [0.1.0] - 2026-12-04 — M0 scaffold

### Added
- Project scaffold: `pyproject.toml` (hatchling), ruff, pytest, `.gitignore`, MIT license.
- `SoapClient`: JSON SOAP envelopes, admin and user endpoints, token in the SOAP header,
  proactive and reactive token refresh (re-authenticate once, retry once), retries on
  connection errors for idempotent calls, typed exceptions from SOAP faults.
- Account and admin `AuthRequest`; "Test connection" with `GetVersionInfo`
  (falls back to `GetInfo` for user logins when the version is not exposed).
- Connection profiles (pydantic) with CRUD, import/export without secrets; imports that
  contain secrets are rejected.
- OS keyring storage for passwords; secret redaction for logs and debug output.
- TLS modes per profile: verify, custom CA bundle, insecure (with red warning badge).
- Append-only JSONL audit log (ready for write actions from M3 on).
- i18n (Italian default, English) and three GUI themes (light, dark, high contrast).
- GUI shell (CustomTkinter): first-run wizard, profiles manager, settings, About dialog.
- CLI (`diamante`): `version`, `profile list|add|remove|set-password|export|import|test`,
  `check health|queue|quota|services` placeholders returning UNKNOWN (3).
- Branding: original diamond icon generated by `tools/make_icon.py`, tagline and trademark notice.
- GitHub Actions: ruff and pytest on Windows and Linux, Python 3.12 and 3.13.
- Docs: README (EN + IT), ROADMAP, CONTRIBUTING, SECURITY.
