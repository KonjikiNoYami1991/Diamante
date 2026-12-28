<p align="center"><img src="diamante/assets/diamante.png" width="112" alt="Diamante icon"></p>

<h1 align="center">Diamante</h1>

<p align="center"><em>Management & health-check suite for Carbonio</em></p>

<p align="center">
  <a href="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml"><img src="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/KonjikiNoYami1991/Diamante/releases"><img src="https://img.shields.io/github/v/release/KonjikiNoYami1991/Diamante?include_prereleases&amp;label=release" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/python-3.12%20to%203.15-blue" alt="Python 3.12 to 3.15">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey" alt="Windows, Linux, macOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#download">Download</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#command-line">Command line</a> ·
  <a href="#carbonio-versions-and-known-limits">Versions and limits</a> ·
  <a href="docs/SOURCES.md">Official sources</a> ·
  <a href="#italiano">🇮🇹 Italiano</a>
</p>

---

Diamante is an open-source **desktop app and command line for the administrators of
Carbonio mail servers**. It talks to the server only through the official APIs (SOAP, and
REST to read the unified quota) and aims to be a full replacement for the web admin console, plus the clever, often-requested
tools the console does not have: who has access to what, side-by-side comparisons, bulk
changes from a model, a "Doctor" that finds forgotten problems, trends and quota forecasts.

It works with any Carbonio installation: nothing about your environment is hardcoded,
everything comes from the connection profiles you create.

> [!NOTE]
> **Status.** This page describes v1.4.0, which covers the functions of the admin panel that have
> a documented API: every setting of accounts, domains, classes of service, servers and global
> configuration, creating and deleting them, domain certificates, administrators, storage
> volumes: [download it](#download). What changed is in [CHANGELOG.md](CHANGELOG.md).
>
> Every request is written from the [official documentation](docs/SOURCES.md) and tested
> against mocked responses. **Almost nothing has been tried on a real server yet**: read
> [Carbonio versions and known limits](#carbonio-versions-and-known-limits) before using
> write mode in production.

## Safe by design

| | |
|---|---|
| 🔒 **No secrets on disk** | Passwords live only in the OS keyring (Windows Credential Manager, macOS Keychain, Secret Service); auth tokens stay in memory. A profile may also **not save** its password: it is asked once and kept in memory while Diamante is open. Profiles are exported **without secrets**. |
| 👀 **Read-only by default** | Write mode is an explicit switch per profile. Every change to Carbonio — from a button, a menu, a shortcut or the palette — is a plan shown in full, with **confirmation, dry run and a local audit log**. |
| 🕵️ **Delegated access is audited** | Opening or changing someone else's mailbox (shares, signatures, export) needs an admin profile and write mode, and every access is written to the audit log. |
| 🛡️ **TLS verified** | Verify (default), custom CA bundle, or insecure for labs only — with a permanent red badge. |
| 🧹 **Clean logs** | Tokens, passwords, cookies and `Authorization` headers are redacted from every log line. |
| 🧩 **EDR friendly** | No PowerShell, no code generated at runtime; a "onedir" build that never unpacks to `%TEMP%`. |

## Features

The icon bar on the left opens the sections below; the bar next to it lists the pages of
the section. Admin pages need an admin profile; a page appears only if it is enabled in
the profile (a new profile starts with Health only: turn on the others in Menu → Profiles).

**Who is signed in.** At start, at every profile switch (Menu → Profiles, "Use this
profile") and with "Test connection"
Diamante finds whether the account is a global administrator, a delegated (domain)
administrator or a user, and the top bar shows it; you no longer tick "administrator" by
hand. A delegated administrator sees its domains in the badge tooltip, and Health, Mail
queues and History say they are for global administrators only. Its domain lists
(Domains, Doctor, Reports and the domain `check` commands) keep only the domains it
manages, and a line says so. `diamante whoami
--profile NAME` prints the role, the rights by object type and how they were found (no
secrets), useful to check a delegated account.

### 📈 Monitoring

| Page | What it does |
|---|---|
| **Health** | Server health, stopped services, mail queues of every MTA, fullest mailboxes (the largest by space used when the server gives no quota limit); manual or automatic refresh, thresholds per profile. |
| **History** | Queues, services and mailbox quotas recorded over time on your computer, trend charts and the estimated day each mailbox gets full. |
| **Mail queue** | Browse, filter and page the queues of every MTA; hold, release, requeue, delete and flush (write mode, every message listed in the confirmation). |
| **Doctor** | Forwarding outside or in loops, empty or ownerless lists, closed accounts still in lists or holding rights, forgotten auto-replies, never-used accounts, expiring passwords, inactive administrators, the TLS certificate and the mail DNS of the domains (MX, SPF, DMARC, DKIM; it names the DNS servers asked, which can be set per profile, and warns about internal copies of a zone). Each finding explained, exportable to XLSX/PDF. |
| **Monitoring checks** | `diamante check health\|services\|queue\|quota\|doctor\|cert\|dns\|forecast\|lockouts\|domain-limits` for Nagios / Icinga / RMM tools: one line with perfdata, exit codes 0 OK / 1 WARNING / 2 CRITICAL / 3 UNKNOWN. |

### 👥 Users and groups

| Page | What it does |
|---|---|
| **Accounts** | A list of accounts (filter, status in words) beside an account card: create, modify (general data in a form; **583 settings and policies** by group: features, preferences, contact data, password, session, retention and mobile rules, inherited or set on the account), rename, delete (typed confirmation), lock/unlock, aliases, distribution lists, password reset, **automatic reply** with dates, **forwarding** (also hidden), **send rights** ("send as" / "send on behalf of"), **unified quota** (read only, Carbonio 26.06+), **access** to the mailbox and its folders (read, edit, manage), and an **offboarding wizard**. Every change is a plan with per-step results and rollback notes. It is also the **person card**: *Seen from the other side* shows what the person can open, for whom they can send, who forwards mail to them and where they appear; *Open mailbox* and the open sessions on request. Its details are shown **in words** (labels, the class of service by name, Yes/No, dates; raw attributes in *All attributes* and in `--json`). A **Mailbox** menu shows the mailbox size, recalculates space and counts and rebuilds the search index. |
| **Onboarding** | A new employee from a **template**: address from given name and surname (e.g. `{given}.{surname}`), aliases, class of service, lists, fixed attributes, an institutional signature and access to shared mailboxes, all in one plan to confirm. The password is generated, shown once and must be changed at the first login. Templates are saved per profile and can be exported to share with colleagues. |
| **Logins and lockouts** | Accounts **locked out by failed logins** (until when, or already over) with **unlock**, failed logins recorded, passwords expired or about to expire, accounts never used or with no login for N days, and the **open sessions** (web, IMAP, admin) with "end the user's web sessions". The account card shows the same in words. |
| **Distribution lists** | A list card with members (paste many addresses at once), aliases, properties, owners (shown) and every attribute; create and delete lists. Dynamic lists too: create one with its members rule (an LDAP query) and change the rule. |
| **Resources** | Rooms and equipment: booking rules (automatic accept, decline if busy, recurring meetings, allowed conflicts), place (capacity, site, building, floor, room), contact and every attribute; create and delete resources. |
| **Find** | One search over accounts, lists, aliases and resources; whose an address is; addresses used twice and aliases pointing nowhere; the tree of a nested list with cycles and its actual recipients. |
| **Who has access** | For an account, a list or a folder: every grant (domain grants and denials too), shared folder, owner and member; groups expanded into people, with the chain of nested lists. |
| **Reverse searches** | Starting from a person: what they can open (rights, also through their lists, and folders shared with them, found by asking every mailbox of the domain, with progress and Stop), for whom they can send, who forwards mail to them (visible or hidden forwarding), where they appear (lists also nested, aliases, lists they own, resources they are the contact of). |

### 📬 Mailboxes and calendars

| Page | What it does |
|---|---|
| **Mailbox** | Folders, search and preview (never marks as read); export each message as the original EML, a PDF summary and its attachments, with the content of signed `.p7m` files extracted. |
| **Calendars** | Free/busy of several people side by side (legend in words) and the slots in which everybody is free. |
| **Signatures** | Institutional HTML/text signatures filled from directory attributes (`{{displayName}}`, `{{title}}`…): preview, per-mailbox diff, push; a user's own signature is never overwritten unless asked. |
| **Watcher** | Watches a folder in real time (WaitSet) and runs rules on new mail: CSV log, export, Italian certified mail (PEC) receipt register. Checkpointed: no message processed twice. |

### 🛠️ Administration

| Page | What it does |
|---|---|
| **Domains and classes of service** | Every domain with its status, accounts per class of service against the **account limits** (whole domain and per class of service, marked in words when near full), **seats by size** (per class of service: mailbox size, accounts, seats, free or how many over the limit; providers often sell these seats as licences), default class of service, virtual host names and every setting **in words** (names instead of ids, Yes/No, sizes, durations; raw attributes in their own tab and in `--json`), plus the fullest mailboxes; every class of service with its policies and **who uses it** (accounts per domain, and the accounts themselves on request, including those that get it as the domain default). The settings of a domain and the policies of a class of service can be **changed in a form** (one field per setting; only what changes is sent, with the usual confirmation, dry run and audit). Domains can be **created and deleted**, classes of service **created, copied, renamed and deleted** (a deletion asks to type the name and is refused while the object is in use). A **Checks and address book** tab tries the LDAP or Active Directory authentication and the external address book, reads the domain's certificate and manages the address book (GAL) synchronisation accounts. An **All settings** tab on both cards has every other setting, one control each: 223 for a domain (LDAP or Active Directory authentication, global address list, automatic account creation, disclaimer, look of the web interfaces…), and for a class of service everything it gives its accounts. The **unified quota** of a domain or class of service is shown read only (Carbonio 26.06+). The domain's own certificate can be uploaded from PEM files (verified by the server first) or removed. |
| **Servers and configuration** | The **global configuration** and every **server** in a list on the left, their settings on the right: every setting the official attribute table lets an administrator give them (MTA and relay, anti-spam, anti-virus, attachments and sizes, IMAP, POP3, LMTP, web and ports, security, calendar, GAL, backup, logs, look of the web interfaces, and the other ones under their own name in *Advanced*), one control each, with where the value comes from (set on the server, from the global configuration, or the product default) and which services to restart. Secrets, keys and certificates are never shown. Changes are plans (ModifyConfig / ModifyServer) with confirmation, dry run and audit. Global administrators. A **Storage volumes** tab lists the volumes of the mailbox server Diamante is connected to and lets you create, modify, make current and delete them. |
| **Administrators** | Every global and delegated administrator with status and last sign-in; give or take away **global administration** as a confirmed plan (never from the account Diamante is signed in with, never from the last global administrator). The roles of delegated administrators have no documented API and are not changed. |
| **Bulk** | Make accounts, lists, classes of service or calendar shares like a model, choosing exactly what (an attribute, a value, an alias, a member, a share…), also across servers; clone an account; changes from a CSV. Identity, system and secret attributes are never written. |
| **Compare** | Two to four accounts, classes of service, lists or calendars side by side, also from different servers (e.g. production and test); differences marked in words and symbols. **Snapshots** save them locally to see later what changed. |
| **Reports** | Audit reports to XLSX and PDF: inactive accounts, administrators and grants, shared folders, distribution lists, mailbox quota. |

### ✨ Everywhere

- **Overview** with the state of the servers at a glance and the most used actions.
- **"New" menu** in the top bar: account, list, resource… from any page; a breadcrumb
  says where you are.
- **List beside the card** for accounts, lists, domains, classes of service and servers:
  click one, change it on the right. Leaving a form with unsaved changes asks first.
- **Failures say what to do**, in words, next to the technical detail.
- **Search as you type** (Ctrl+F): accounts, lists, aliases, resources and domains in the
  directory, next to your recent objects.
- **Command palette** (Ctrl+K), Ctrl+1…9 to jump to a section, favourites and recent
  objects per profile (right-click or Delete removes one, "Clear" empties the list).
- Every object card and the open mailbox have a **Close** button.
- **Right-click on any table**: copy, export to Excel or CSV exactly as shown, plus the
  actions of the page. Exported cells are always text, never formulas.
- Italian or English; light, dark, high-contrast or system theme (contrast tested to WCAG AA);
  status always shown with icon **and** words; every control reachable from the keyboard
  and named for screen readers; text size from 80 % to 200 % (Ctrl +, Ctrl -, Ctrl 0).

## Screenshots

<p align="center">
  <img src="docs/screenshots/overview.png" width="49%" alt="Overview: state of the servers and quick actions">
  <img src="docs/screenshots/account.png" width="49%" alt="Accounts: the list on the left, the card with its form on the right">
</p>
<p align="center">
  <img src="docs/screenshots/domain.png" width="49%" alt="Settings of a domain in a form">
  <img src="docs/screenshots/servers.png" width="49%" alt="Global configuration and servers, one control per setting">
</p>

More: [every setting of a domain](docs/screenshots/domain-settings.png) ·
[Administrators](docs/screenshots/administrators.png) · [Doctor](docs/screenshots/doctor.png) · [Calendars](docs/screenshots/calendar.png).
Screenshots use example data only (`python tools/screenshots.py`).

## Download

Every [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contains, for
Windows (x86_64), Linux (x86_64) and macOS (Apple Silicon), the graphical interface and
the command line:

| File | What it is |
|---|---|
| `Diamante-<version>-windows.exe` | Windows: the graphical interface (single file). |
| `diamante-cli-<version>-windows.exe` | Windows: the command line (single file), same commands as `diamante` below. |
| `Diamante-<version>-windows-onedir.zip` | Windows: both, in one folder. Single-file executables unpack themselves to `%TEMP%` at every start; this one does not, so prefer it where an EDR/antivirus is strict. |
| `Diamante-<version>-linux-x86_64.AppImage` | Linux: one file with both (glibc 2.35 or newer, e.g. Ubuntu 22.04+, Debian 12+). |
| `Diamante-<version>-macos-arm64.zip` | macOS 14 or later on Apple Silicon: `Diamante.app`, with the command line inside. |
| `SHA256SUMS.txt` | Checksums of every file: `Get-FileHash <file>` (Windows), `sha256sum -c SHA256SUMS.txt --ignore-missing` (Linux), `shasum -a 256 <file>` (macOS). |

Nothing is code-signed (a deliberate choice), so each system asks once:

- **Windows**: SmartScreen may ask for confirmation ("More info" → "Run anyway").
- **Linux**: `chmod +x Diamante-*.AppImage`, then start it. The command line is the same
  file started through a link named `diamante-cli` (`ln -s Diamante-<version>-linux-x86_64.AppImage diamante-cli`)
  or with `--cli` first (`./Diamante-….AppImage --cli check health --profile NAME`).
  Without FUSE, add `--appimage-extract-and-run`. The graphical interface needs the
  X11/Wayland libraries of a desktop (on a minimal system also `libxcb-cursor0`); passwords
  need a Secret Service keyring (GNOME Keyring, KWallet).
- **macOS**: unzip, move `Diamante.app` to Applications, open it; macOS blocks it the
  first time: System Settings → Privacy & Security → "Open Anyway". The command line is
  `/Applications/Diamante.app/Contents/MacOS/diamante-cli` (link it into your `PATH` if
  you like).

For portable use, create an empty `portable.flag` next to the program (the `.exe` or its
folder, the `.AppImage`, or `Diamante.app`): data then goes to `diamante-data` beside
it. On macOS this works only once the app has left the quarantine of downloads (opened
once as above, or moved with Finder), otherwise macOS runs it from a hidden read-only copy.

## Quick start

Requirements: Python 3.12 or newer to run from source (Windows is the primary target;
Linux and macOS run from source); a Carbonio account, and for admin features an admin
account with the admin port reachable.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
diamante-gui                    # graphical interface
diamante --help                 # command line
```

On first run a wizard creates a profile, tests the connection (login and server version)
and saves it. Configuration lives in the user config folder (`%LOCALAPPDATA%\Diamante`
on Windows).

## Command line

Profiles:

```bash
diamante profile add            # asks for name, host, account, ports, password
diamante profile list
diamante profile test NAME      # authenticate, find the role, read the server version
diamante whoami --profile NAME  # role (global / delegated admin / user) and rights
diamante profile export FILE    # share profiles without passwords
diamante profile import FILE
diamante profile forget-password NAME  # stop saving it: asked when needed
```

A profile that does not save its password (GUI: untick "Save the password in the system
keyring"; CLI: `profile add --no-password` or `profile forget-password`) asks for it once,
in a dialog or in the terminal, and keeps it in memory only until Diamante closes; the GUI
forgets it when another profile becomes active.

Changes refuse to run unless write mode is enabled in the profile (`--dry-run` always
works and sends nothing), ask for confirmation unless `--yes` is given, and are written to
`audit.jsonl` in the config folder. Click a section to open it.

<details>
<summary><b>Monitoring checks</b> (exit codes 0 / 1 / 2 / 3)</summary>

Admin profile; thresholds come from the profile unless `--warn/--crit` are given.

```bash
diamante check health   --profile NAME          # CheckHealth
diamante check services --profile NAME          # stopped services (default 1/1)
diamante check queue    --profile NAME          # messages per MTA (default 100/500)
diamante check quota    --profile NAME --warn 80 --crit 90   # % of mailbox quota
diamante check quota    --profile NAME --json   # machine-readable
diamante check lockouts --profile NAME          # accounts locked out by failed logins (default 1/10)
diamante check domain-limits --profile NAME     # % of a domain's account limit used (default 85/95)
```

Example output:

```
QUOTA WARNING - 2 account(s) >= 85% (max 91.3% user@example.org) | over_warn=2;; over_crit=0;; max_pct=91.3%;85;95
```

Any error (unreachable server, wrong password, missing rights, missing profile) gives
`UNKNOWN` and exit code 3. Passwords live in the keyring of the OS user that stored them:
run `diamante profile set-password NAME` as the same user your monitoring agent runs as.
Without a terminal a password that is not saved cannot be asked: the check is `UNKNOWN`.
</details>

<details>
<summary><b>Audit reports</b></summary>

Files go to `--output`, the profile's report folder, or `Documents/Diamante reports`.

```bash
diamante report inactive --profile NAME --days 180            # no login for 180 days
diamante report grants   --profile NAME --include-mailboxes   # slow: one request per mailbox
diamante report shares   --profile NAME --domain example.org
diamante report dl       --profile NAME --format xlsx
diamante report quota    --profile NAME --output ./reports
```

Reports contain personal data (names, addresses, activity): store and share them according
to your privacy policy, and never commit them.
</details>

<details>
<summary><b>Mail queue</b></summary>

```bash
diamante queue list  --profile NAME                       # messages per queue and MTA
diamante queue show  --profile NAME --server MTA --queue deferred --filter todomain=example.org
diamante queue action hold --profile NAME --server MTA --queue deferred --id ID --dry-run
diamante queue action delete --profile NAME --server MTA --queue deferred --id ID1 --id ID2
diamante queue flush --profile NAME --server MTA          # postqueue -f
```
</details>

<details>
<summary><b>Accounts</b></summary>

```bash
diamante account show  user@example.org --profile NAME
diamante account lock  user@example.org --profile NAME --dry-run
diamante account alias user@example.org --profile NAME --add u2@example.org
diamante account lists user@example.org --profile NAME --remove staff@example.org
diamante account password user@example.org --profile NAME --generate
diamante account offboard user@example.org --profile NAME --forward-to manager@example.org --auto-reply "I have left the company." --dry-run
```
</details>

<details>
<summary><b>Onboarding</b></summary>

Templates are stored per profile; `example` prints a template to start from.

```bash
diamante onboard example > office.json
diamante onboard import office.json --profile NAME
diamante onboard list --profile NAME
diamante onboard run "Office staff" --given Anna --surname Rossi --title Clerk --profile NAME --dry-run
diamante onboard export shared.json --profile NAME
```
</details>

<details>
<summary><b>Logins and lockouts</b></summary>

`account unlock` sets the status back to active and clears the failed logins;
`end-sessions` uses audited delegated access (not yet verified on a real server).

```bash
diamante logins locked   --profile NAME [--domain example.org] [--json]
diamante logins expiring --profile NAME --days 14
diamante logins inactive --profile NAME --days 90
diamante logins sessions --profile NAME --type soap --account user@example.org
diamante account unlock user@example.org --profile NAME --dry-run
diamante logins end-sessions user@example.org --profile NAME --dry-run
```
</details>

<details>
<summary><b>Domains and classes of service</b></summary>

Read-only. Accounts are counted with `CountAccount` (system and calendar resources are
not counted, as for the account limits).

```bash
diamante domains list --profile NAME [--json]   # status, accounts/limit, default class of service
diamante domains show example.org --profile NAME
diamante cos list --profile NAME                # accounts and domains per class of service
diamante cos show standard --profile NAME
diamante cos usage standard --profile NAME --accounts   # who uses it (slower with --accounts)
```
</details>

<details>
<summary><b>Signatures</b></summary>

`push` opens delegated access to each mailbox, so it needs write mode even with
`--dry-run`, which reads the mailboxes and shows the diff without changing anything.

```bash
diamante signature placeholders
diamante signature preview --profile NAME --html sig.html --text sig.txt --domain example.org --out preview
diamante signature push --profile NAME --name Institutional --html sig.html --domain example.org --set-default --dry-run
```
</details>

<details>
<summary><b>Mailbox and watcher</b></summary>

User profile: own mailbox; admin profile: `--account` through delegated access, write mode
and confirmation; every open and export goes to the audit log. Ctrl+C stops the watcher.

```bash
diamante mailbox folders --profile NAME --account user@example.org
diamante mailbox search  --profile NAME --account user@example.org --folder /Inbox --query "has:attachment"
diamante mailbox export  --profile NAME --account user@example.org --folder /Inbox --query "from:pec@example.org" --out exports
diamante watch rules
diamante watch run    --profile NAME --account pec@example.org --folder /Inbox --rule pec --rule export --out watch-output
diamante watch run    --profile NAME --account pec@example.org --rule log --out watch-output --once
diamante watch status --profile NAME --account pec@example.org
```
</details>

<details>
<summary><b>Compare and snapshots</b> (exit 0 = identical, 1 = differences)</summary>

```bash
diamante compare account alice@example.org bob@example.org --profile NAME
diamante compare account alice@example.org bob@example.org --profile NAME --set-only --all
diamante compare account alice@example.org --profile prod --other-profile test
diamante compare cos default vip --profile NAME --json
diamante compare dl staff@example.org team@example.org --profile NAME --export reports --format xlsx,pdf
diamante compare calendar alice@example.org bob@example.org --profile NAME
diamante compare events alice@example.org bob@example.org --profile NAME --from 2026-12-01 --to 2027-01-01
diamante snapshot save account alice@example.org bob@example.org --profile NAME
diamante snapshot list --profile NAME
diamante snapshot diff account alice@example.org --profile NAME
```
</details>

<details>
<summary><b>Who has access, Reverse searches and Find</b></summary>

`find owner`, `conflicts` and `tree` exit 1 when they find a problem.

```bash
diamante access account alice@example.org --profile NAME --expand
diamante access dl staff@example.org --profile NAME --no-members
diamante access folder alice@example.org /Calendar --profile NAME
diamante reverse all alice@example.org --profile NAME            # what she can open, send, ...
diamante reverse access alice@example.org --profile NAME --all-domains
diamante reverse forward alice@example.org --profile NAME --json
diamante find text alice --profile NAME --kind account --kind alias
diamante find owner info@example.org --profile NAME
diamante find conflicts --profile NAME --domain example.org
diamante find tree staff@example.org --profile NAME --recipients
```
</details>

<details>
<summary><b>Doctor</b> (exit 1 on a warning or critical finding)</summary>

```bash
diamante doctor run --profile NAME --problems --explain
diamante doctor run --profile NAME --section dns --domain example.org --dkim-selector sel1
diamante doctor run --profile NAME --export reports --format xlsx,pdf
diamante doctor selectors sel1 example.org:sel2 --profile NAME   # saved in the profile
diamante doctor dns-servers 192.0.2.53 --profile NAME   # DNS servers to ask (--clear: this computer's)
diamante check dns --profile NAME --dns-server 192.0.2.53   # for this run only
diamante check doctor --profile NAME
diamante check cert   --profile NAME --warn 30 --crit 7          # days left
diamante check dns    --profile NAME --domain example.org
```

DKIM keys can only be found with their selector (it is not discoverable from DNS): give
the selectors your server signs with. DNS questions go to the resolver configured on this
computer.
</details>

<details>
<summary><b>History and forecast</b></summary>

The server is only read; readings stay in a local file per profile.

```bash
diamante history record   --profile NAME          # schedule it, e.g. every 30 minutes
diamante history show     queue mta.example.org --profile NAME --days 7
diamante history forecast --profile NAME --within 60
diamante check forecast   --profile NAME --warn 30 --crit 7   # days before a mailbox is full
```

On Windows, schedule `diamante-cli.exe history record --profile NAME --quiet` with Task
Scheduler, as the user who owns the profile (the password is read from that user's keyring).
</details>

<details>
<summary><b>Bulk changes</b></summary>

```bash
diamante bulk align account model@example.org a@example.org b@example.org --profile NAME          # show the differences
diamante bulk align account model@example.org a@example.org --profile NAME --pick attrs:zimbraFeatureMailEnabled --pick memberships
diamante bulk align cos staff guests --profile NAME --pick attrs:zimbraMailQuota --dry-run
diamante bulk clone model@example.org new@example.org --profile NAME --set displayName="New Person" --generate-password
diamante bulk template --attr description > changes.csv
diamante bulk csv changes.csv --profile NAME --dry-run
```

`--pick` is `section[:key[=value]]`: sections `attrs`, `aliases`, `memberships` (accounts),
`members`, `owners` (lists), `shares` (calendars); without a key, every difference of the
section. In the CSV an empty cell leaves the value as it is and `(empty)` removes it.
</details>

<details>
<summary><b>Calendars</b> (exit 0 = a common free slot, 1 = none)</summary>

```bash
diamante calendar freebusy alice@example.org bob@example.org --profile NAME --from 2026-12-07 --days 5 --start 09:00 --end 18:00 --min 60
```
</details>

Distribution lists, resources and mailbox access are managed from the graphical interface.

## Carbonio versions and known limits

| | |
|---|---|
| **Written for** | The SOAP API reference 4.36.3, the attribute table 5.5.0 and the changelogs of Carbonio 26.3, 26.6 and 26.9 (checked on 2026-12-28). |
| **Seen on a real server** | Carbonio 26.9, reading only: role of the account, visible domains and classes of service, `GetQuotaUsage`. |
| **Not tried on a real server** | Everything else, **including every change**. Start with write mode off, use dry run, then try on a test account. The list of checks is in [docs/REAL_SERVER_CHECKS.md](docs/REAL_SERVER_CHECKS.md): results are welcome. |
| **Older versions** | They may work, but none was tested, so no minimum version is promised. The unified quota needs 26.6 or later. |

Known limits:

- **Two-factor authentication**: an account with 2FA enabled cannot sign in to Diamante.
  [Since Carbonio 26.6](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.06.0.html)
  the SOAP sign-in enforces the second factor, and the reference does not say how to send the code.
- **Unified quota: read only.** Its
  [official API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html)
  is a beta that does not state the public address or the unit of the numbers. Diamante
  asks on the admin port (or at the address set in the profile) and shows the size "if in
  bytes"; it does not change the quota.
- **Health, History and `check quota`** still use `GetQuotaUsage`, which counts mail only
  and may give no limit where the unified quota is active.
- Some changes to servers and global configuration need a service restart: Diamante says
  which services, but does not restart them. A new domain certificate is used only after a
  restart of the Carbonio Proxy.
- **Domain certificate**: the documentation does not say in which order certificate and
  authority chain are stored; Diamante puts the certificate first. Try it on a test domain.
- **Not in Diamante**, for lack of a documented (or complete) API: SAML, delegated administrator
  roles, backup and restore, notifications, subscriptions, legal hold, HSM and S3, two-factor
  policies, logo upload. Storage volumes are those of the connected mailbox server only.

Every request, attribute and standard used, with a link to its official page:
**[docs/SOURCES.md](docs/SOURCES.md)**.

## Development

```bash
ruff check .
ruff format --check .
pytest
```

Build the packages of the system you are on (output in `dist/`; Windows: the
executables, macOS: the app bundle zip, Linux: the AppImage, which also needs
`--appimagetool PATH --appimage-runtime PATH`, see `.github/workflows/release.yml`):

```bash
pip install -e .[build]
python tools/build.py
```

Documentation: [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md),
[CHANGELOG.md](CHANGELOG.md), [official sources](docs/SOURCES.md),
[roadmap and open points](docs/ROADMAP.md),
[checks on a real server](docs/REAL_SERVER_CHECKS.md).

---

## Italiano

<p align="center"><em>Suite di gestione e controllo dello stato per Carbonio</em></p>

Diamante è un'applicazione desktop e a riga di comando, open source, **per chi amministra
server di posta Carbonio**. Parla con il server solo attraverso le API ufficiali (SOAP, e
REST per leggere la quota unificata) e punta a sostituire la console web di amministrazione, aggiungendo gli strumenti furbi e
spesso richiesti che la console non ha: chi ha accesso a cosa, confronti affiancati,
modifiche in blocco da un modello, un "Doctor" che trova i problemi dimenticati, andamenti
e previsione delle quote.

Funziona con qualsiasi installazione di Carbonio: nulla del tuo ambiente è scritto nel
codice, tutto arriva dai profili di connessione che crei.

> [!NOTE]
> **Stato.** Questa pagina descrive la v1.4.0, che copre le funzioni del pannello di
> amministrazione con un'API documentata: ogni impostazione di account, domini, classi di
> servizio, server e configurazione globale, la loro creazione ed eliminazione, certificati dei
> domini, amministratori, volumi di archiviazione: [scaricala](#scaricare). Le novità sono in [CHANGELOG.it.md](CHANGELOG.it.md).
>
> Ogni richiesta è scritta dalla [documentazione ufficiale](docs/SOURCES.it.md) e provata con
> risposte simulate. **Quasi nulla è stato ancora provato su un server reale**: leggi
> [Versioni di Carbonio e limiti noti](#versioni-di-carbonio-e-limiti-noti) prima di usare
> la modalità scrittura in produzione.

### Sicuro per progetto

| | |
|---|---|
| 🔒 **Nessun segreto su disco** | Le password stanno solo nel portachiavi del sistema operativo (Gestione credenziali di Windows, Portachiavi di macOS, Secret Service); i token solo in memoria. Un profilo può anche **non salvare** la password: viene chiesta una volta e tenuta in memoria finché Diamante resta aperto (nei controlli di monitoraggio senza terminale il risultato è UNKNOWN). I profili si esportano **senza segreti**. |
| 👀 **Sola lettura per impostazione predefinita** | La modalità scrittura si attiva per profilo. Ogni modifica a Carbonio — da un pulsante, un menu, una scorciatoia o la palette — è un piano mostrato per intero, con **conferma, simulazione e log di audit locale**. |
| 🕵️ **Accesso delegato registrato** | Aprire o modificare la casella di un altro (condivisioni, firme, esportazione) richiede un profilo amministratore e la modalità scrittura, e ogni accesso finisce nel log di audit. |
| 🛡️ **TLS verificato** | Verifica (predefinita), bundle CA personalizzato oppure non sicuro solo per laboratorio, con un avviso rosso fisso. |
| 🧹 **Log puliti** | Token, password, cookie e intestazioni `Authorization` vengono oscurati in ogni riga di log. |
| 🧩 **Amico degli EDR** | Niente PowerShell, nessun codice generato durante l'esecuzione; una versione "onedir" che non estrae mai nulla in `%TEMP%`. |

### Funzioni

La barra con le icone a sinistra apre le sezioni qui sotto; quella accanto elenca le pagine
della sezione. Le pagine di amministrazione richiedono un profilo amministratore; una
pagina compare solo se è attiva nel profilo (un profilo nuovo parte solo con Salute: le
altre si attivano in Menu → Profili).

**Chi ha fatto l'accesso.** All'avvio, a ogni cambio di profilo (Menu → Profili, "Usa
questo profilo") e con "Test connessione"
Diamante capisce se l'account è un amministratore globale, un amministratore delegato
(di dominio) o un utente, e lo mostra nella barra in alto: "amministratore" non si spunta
più a mano. Un amministratore delegato vede i suoi domini nel suggerimento del badge, e
Salute, Code di posta e Storico spiegano che sono riservati agli amministratori globali.
I suoi elenchi di domini (Domini, Doctor, Report e i comandi `check` sui domini) tengono
solo i domini che gestisce, e una riga lo dice.
`diamante whoami --profile NOME` stampa ruolo, diritti per tipo di oggetto e come sono
stati trovati (senza segreti), utile per verificare un account delegato.

#### 📈 Monitoraggio

| Pagina | Cosa fa |
|---|---|
| **Salute** | Stato del server, servizi fermi, code di posta di ogni MTA, caselle più piene (le più grandi per spazio usato quando il server non indica limiti di quota); aggiornamento manuale o automatico, soglie per profilo. |
| **Storico** | Code, servizi e quote delle caselle registrati nel tempo sul tuo PC, grafici dell'andamento e giorno stimato in cui ogni casella si riempie. |
| **Code di posta** | Mostra, filtra e scorre le code di ogni MTA; blocca, rilascia, rimetti in coda, elimina e flush (modalità scrittura, ogni messaggio elencato nella conferma). |
| **Doctor** | Inoltri verso l'esterno o in ciclo, liste vuote o senza proprietari, account chiusi ancora in liste o con permessi, risposte automatiche dimenticate, account mai usati, password in scadenza, amministratori inattivi, certificato TLS e DNS di posta dei domini (MX, SPF, DMARC, DKIM; indica i server DNS interrogati, impostabili per profilo, e avvisa delle copie interne di una zona). Ogni risultato spiegato, esportabile in XLSX/PDF. |
| **Controlli di monitoraggio** | `diamante check health\|services\|queue\|quota\|doctor\|cert\|dns\|forecast\|lockouts\|domain-limits` per Nagios / Icinga / strumenti RMM: una riga con perfdata, codici di uscita 0 OK / 1 WARNING / 2 CRITICAL / 3 UNKNOWN. |

#### 👥 Utenti e gruppi

| Pagina | Cosa fa |
|---|---|
| **Account** | Un elenco degli account (filtro, stato in parole) accanto alla scheda di un account: crea, modifica (dati generali in una maschera; **583 impostazioni e criteri** per gruppo: funzioni, preferenze, recapiti, regole di password, sessioni, conservazione e dispositivi mobili, ereditati o impostati sull'account), rinomina, elimina (con conferma scritta), blocca/sblocca, alias, liste di distribuzione, reset password, **risposta automatica** con date, **inoltro** (anche nascosto), **deleghe di invio** ("invia come" / "invia per conto di"), **quota unificata** (sola lettura, Carbonio 26.06+), **accesso** alla casella e alle sue cartelle (lettura, modifica, gestione) e una procedura di **offboarding**. Ogni modifica è un piano con l'esito di ogni passo e le note per annullarla. È anche la **scheda persona**: *Dall'altra parte* mostra cosa può aprire, per chi può inviare, chi le inoltra la posta e dove compare; *Apri casella* e le sessioni aperte su richiesta. I dati sono mostrati **in parole** (etichette, classe di servizio per nome, Sì/No, date; gli attributi grezzi in *Tutti gli attributi* e in `--json`). Il menu **Casella** mostra la dimensione della casella, ricalcola spazio e conteggi e ricostruisce l'indice di ricerca. |
| **Onboarding** | Un nuovo dipendente da un **modello**: indirizzo da nome e cognome (es. `{given}.{surname}`), alias, classe di servizio, liste, attributi fissi, firma istituzionale e accesso alle caselle condivise, tutto in un unico piano da confermare. La password è generata, mostrata una sola volta e va cambiata al primo accesso. I modelli sono salvati per profilo e si possono esportare per condividerli con i colleghi. |
| **Accessi e blocchi** | Account **bloccati per accessi falliti** (fino a quando, o blocco già finito) con **sblocco**, accessi falliti registrati, password scadute o in scadenza, account mai usati o senza accessi da N giorni e le **sessioni aperte** (web, IMAP, amministrative) con "chiudi le sessioni web dell'utente". La scheda account mostra le stesse informazioni a parole. |
| **Liste di distribuzione** | La scheda di una lista con membri (incollando molti indirizzi insieme), alias, proprietà, proprietari (mostrati) e tutti gli attributi; crea ed elimina liste. Anche liste dinamiche: creazione con la regola dei membri (una ricerca LDAP) e modifica della regola. |
| **Risorse** | Sale e attrezzature: regole di prenotazione (accettazione automatica, rifiuto se occupata, riunioni ricorrenti, conflitti ammessi), luogo (capienza, sede, edificio, piano, stanza), contatto e tutti gli attributi; crea ed elimina risorse. |
| **Trova** | Una sola ricerca tra account, liste, alias e risorse; di chi è un indirizzo; indirizzi usati due volte e alias orfani; l'albero di una lista annidata con i cicli e i destinatari effettivi. |
| **Chi ha accesso** | Per un account, una lista o una cartella: ogni permesso (anche sul dominio, con i divieti), cartella condivisa, proprietario e membro; i gruppi si espandono nelle persone, con la catena delle liste annidate. |
| **Ricerche inverse** | A partire da una persona: cosa può aprire (diritti, anche tramite le sue liste, e cartelle condivise con lei, trovate chiedendo a ogni casella del dominio, con avanzamento e Stop), per chi può inviare, chi le inoltra la posta (inoltro visibile o nascosto), dove compare (liste anche annidate, alias, liste di cui è proprietaria, risorse di cui è referente). |

#### 📬 Caselle e calendari

| Pagina | Cosa fa |
|---|---|
| **Casella** | Cartelle, ricerca e anteprima (senza mai segnare come letto); esporta ogni messaggio come EML originale, PDF riassuntivo e allegati, con il contenuto dei file firmati `.p7m` estratto. |
| **Agende** | Libero/occupato di più persone affiancato (legenda a parole) e gli orari in cui sono tutti liberi. |
| **Firme** | Firme istituzionali HTML/testo riempite con gli attributi della directory (`{{displayName}}`, `{{title}}`…): anteprima, differenze per casella, invio; la firma di un utente non viene mai sovrascritta senza una scelta esplicita. |
| **Sorveglianza** | Controlla una cartella in tempo reale (WaitSet) ed esegue regole sui nuovi messaggi: registro CSV, esportazione, registro delle ricevute PEC. Con checkpoint: nessun messaggio elaborato due volte. |

#### 🛠️ Amministrazione

| Pagina | Cosa fa |
|---|---|
| **Domini e classi di servizio** | Ogni dominio con stato, account per classe di servizio confrontati con i **limiti di account** (dell'intero dominio e per classe di servizio, segnalati a parole quando sono quasi pieni), **posti per taglia** (per classe di servizio: taglia della casella, account, posti, liberi o quanti oltre il limite; spesso il fornitore li vende come licenze), classe di servizio predefinita, nomi host virtuali e tutte le impostazioni **in parole** (nomi invece di id, Sì/No, dimensioni, durate; gli attributi grezzi nella loro scheda e in `--json`), più le caselle più piene; ogni classe di servizio con le sue regole e **chi la usa** (account per dominio e, su richiesta, gli account stessi, compresi quelli che la ricevono come predefinita del dominio). Le impostazioni di un dominio e le regole di una classe di servizio si **modificano in una maschera** (un campo per impostazione; viene inviato solo ciò che cambia, con la solita conferma, simulazione e audit). I domini si **creano ed eliminano**, le classi di servizio si **creano, copiano, rinominano ed eliminano** (l'eliminazione chiede di scrivere il nome ed è rifiutata se l'oggetto è in uso). La scheda **Verifiche e rubrica** prova l'autenticazione LDAP o Active Directory e la rubrica esterna, legge il certificato del dominio e gestisce gli account di sincronizzazione della rubrica (GAL). La scheda **Tutte le impostazioni**, nelle due schede, ha ogni altra impostazione con il suo controllo: 223 per un dominio (autenticazione LDAP o Active Directory, rubrica globale, creazione automatica degli account, disclaimer, aspetto delle interfacce web…) e, per una classe di servizio, tutto ciò che dà ai suoi account. La **quota unificata** di un dominio o di una classe di servizio si vede in sola lettura (Carbonio 26.06+). Il certificato proprio del dominio si può caricare da file PEM (verificati prima dal server) o rimuovere. |
| **Server e configurazione** | La **configurazione globale** e ogni **server** in un elenco a sinistra, le impostazioni a destra: tutte quelle che la tabella ufficiale degli attributi permette di dare (MTA e relay, antispam, antivirus, allegati e dimensioni, IMAP, POP3, LMTP, web e porte, sicurezza, calendario, GAL, backup, log, aspetto delle interfacce web, e le altre con il loro nome in *Avanzate*), ognuna con il suo controllo, da dove viene il valore (impostato sul server, dalla configurazione globale o predefinito) e quali servizi riavviare. Segreti, chiavi e certificati non sono mai mostrati. Le modifiche sono piani (ModifyConfig / ModifyServer) con conferma, simulazione e registro. Amministratori globali. La scheda **Volumi di archiviazione** elenca i volumi del server di posta a cui Diamante è collegato e permette di crearli, modificarli, renderli correnti ed eliminarli. |
| **Amministratori** | Ogni amministratore globale e delegato con stato e ultimo accesso; dai o togli l'**amministrazione globale** con un piano confermato (mai all'account con cui Diamante è collegato, mai all'ultimo amministratore globale). I ruoli degli amministratori delegati non hanno un'API documentata e non vengono cambiati. |
| **Operazioni massive** | Rende account, liste, classi di servizio o condivisioni di agenda uguali a un modello scegliendo esattamente cosa (un attributo, un valore, un alias, un membro, una condivisione…), anche tra server diversi; clona un account; modifiche da CSV. Attributi di identità, di sistema e segreti non vengono mai scritti. |
| **Confronta** | Da due a quattro account, classi di servizio, liste o agende affiancati, anche da server diversi (per esempio produzione e test); differenze indicate a parole e con simboli. Le **istantanee** li salvano in locale per vedere più avanti cosa è cambiato. |
| **Report** | Report di audit in XLSX e PDF: account inattivi, amministratori e permessi, cartelle condivise, liste di distribuzione, quota delle caselle. |

#### ✨ Ovunque

- **Panoramica** con lo stato dei server a colpo d'occhio e le azioni più usate.
- **Menu "Nuovo"** nella barra in alto: account, lista, risorsa… da qualsiasi pagina; un
  percorso dice sempre dove sei.
- **Elenco accanto alla scheda** per account, liste, domini, classi di servizio e server:
  un clic e modifichi a destra. Se lasci una maschera non salvata, prima te lo chiede.
- **Gli errori dicono cosa fare**, a parole, accanto al dettaglio tecnico.
- **Ricerca mentre scrivi** (Ctrl+F): account, liste, alias, risorse e domini nella
  directory, accanto agli oggetti recenti.
- **Palette dei comandi** (Ctrl+K), Ctrl+1…9 per saltare a una sezione, preferiti e
  oggetti recenti per profilo (tasto destro o Canc ne toglie uno, "Svuota" svuota l'elenco).
- Ogni scheda e la casella aperta hanno il pulsante **Chiudi**.
- **Tasto destro su ogni tabella**: copia, esporta in Excel o CSV esattamente come la vedi,
  più le azioni della pagina. Le celle esportate sono sempre testo, mai formule.
- Italiano (predefinito) o inglese; tema chiaro, scuro, alto contrasto o come il sistema
  (contrasto verificato WCAG AA); lo stato è sempre icona **e** parole; ogni comando si
  raggiunge da tastiera e ha un nome per i lettori di schermo; testo dall'80 % al 200 %
  (Ctrl +, Ctrl -, Ctrl 0).

Le immagini sono nella [sezione inglese](#screenshots).

### Scaricare

Ogni [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contiene, per
Windows (x86_64), Linux (x86_64) e macOS (Apple Silicon), l'interfaccia grafica e la riga
di comando:

| File | Cos'è |
|---|---|
| `Diamante-<versione>-windows.exe` | Windows: l'interfaccia grafica (file singolo). |
| `diamante-cli-<versione>-windows.exe` | Windows: la riga di comando (file singolo), stessi comandi di `diamante`. |
| `Diamante-<versione>-windows-onedir.zip` | Windows: entrambi in una cartella. Gli eseguibili a file singolo si estraggono in `%TEMP%` a ogni avvio; questa versione no, quindi preferiscila dove un EDR/antivirus è severo. |
| `Diamante-<versione>-linux-x86_64.AppImage` | Linux: un solo file con entrambi (glibc 2.35 o più recente, es. Ubuntu 22.04+, Debian 12+). |
| `Diamante-<versione>-macos-arm64.zip` | macOS 14 o successivo su Apple Silicon: `Diamante.app`, con dentro la riga di comando. |
| `SHA256SUMS.txt` | Impronte di ogni file: `Get-FileHash <file>` (Windows), `sha256sum -c SHA256SUMS.txt --ignore-missing` (Linux), `shasum -a 256 <file>` (macOS). |

Niente è firmato (scelta voluta), quindi ogni sistema chiede conferma una volta:

- **Windows**: SmartScreen può chiedere conferma ("Ulteriori informazioni" → "Esegui comunque").
- **Linux**: `chmod +x Diamante-*.AppImage`, poi avvialo. La riga di comando è lo stesso
  file avviato tramite un link chiamato `diamante-cli` (`ln -s Diamante-<versione>-linux-x86_64.AppImage diamante-cli`)
  oppure con `--cli` come primo argomento (`./Diamante-….AppImage --cli check health --profile NOME`).
  Senza FUSE aggiungi `--appimage-extract-and-run`. L'interfaccia grafica richiede le
  librerie X11/Wayland di un desktop (su un sistema minimale anche `libxcb-cursor0`); le
  password richiedono un portachiavi Secret Service (GNOME Keyring, KWallet).
- **macOS**: estrai lo zip, sposta `Diamante.app` in Applicazioni e aprila; la prima volta
  macOS la blocca: Impostazioni di Sistema → Privacy e sicurezza → "Apri comunque". La riga
  di comando è `/Applications/Diamante.app/Contents/MacOS/diamante-cli` (collegala nel tuo
  `PATH` se vuoi).

Per l'uso portable crea un file vuoto `portable.flag` accanto al programma (l'`.exe` o la
sua cartella, l'`.AppImage` oppure `Diamante.app`): i dati vanno in `diamante-data`
accanto a esso. Su macOS funziona solo dopo che l'app è uscita dalla quarantena dei
download (aperta una volta come sopra, o spostata con il Finder), altrimenti macOS la
avvia da una copia nascosta in sola lettura.

### Primi passi

Serve Python 3.12 o successivo per l'avvio dai sorgenti (Windows è la piattaforma
principale; Linux e macOS si avviano dai sorgenti); un account Carbonio e, per le funzioni
di amministrazione, un account amministratore con la porta admin raggiungibile.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
diamante-gui                    # interfaccia grafica
diamante --help                 # riga di comando
```

Al primo avvio una procedura guidata crea un profilo, prova la connessione (accesso e
versione del server) e lo salva. La configurazione sta nella cartella utente
(`%LOCALAPPDATA%\Diamante` su Windows).

### Riga di comando

Profili:

```bash
diamante profile add            # chiede nome, host, account, porte, password
diamante profile list
diamante profile test NAME      # accede, trova il ruolo, legge la versione del server
diamante whoami --profile NAME  # ruolo (amministratore globale / delegato / utente) e diritti
diamante profile export FILE    # condividi i profili senza password
diamante profile import FILE
diamante profile forget-password NAME  # non salvarla più: chiesta quando serve
```

Un profilo che non salva la password (interfaccia grafica: togli la spunta al salvataggio nel
portachiavi; riga di comando: `profile add --no-password` o `profile forget-password`) la chiede
una volta, in una finestra o nel terminale, e la tiene solo in memoria finché Diamante non si
chiude; l'interfaccia grafica la dimentica quando diventa attivo un altro profilo.

Le modifiche partono solo con la modalità scrittura attiva nel profilo (`--dry-run` funziona sempre
e non invia nulla), chiedono conferma salvo `--yes` e vengono registrate in `audit.jsonl` nella
cartella di configurazione. Fai clic su una sezione per aprirla.

<details>
<summary><b>Controlli di monitoraggio</b> (codici di uscita 0 / 1 / 2 / 3)</summary>

Profilo amministratore; le soglie sono quelle del profilo, salvo `--warn/--crit`.

```bash
diamante check health   --profile NAME          # CheckHealth
diamante check services --profile NAME          # servizi fermi (predefinito 1/1)
diamante check queue    --profile NAME          # messaggi per MTA (predefinito 100/500)
diamante check quota    --profile NAME --warn 80 --crit 90   # % della quota delle caselle
diamante check quota    --profile NAME --json   # per le macchine
diamante check lockouts --profile NAME          # account bloccati per accessi falliti (predefinito 1/10)
diamante check domain-limits --profile NAME     # % usata del limite di account di un dominio (predefinito 85/95)
```

Esempio di output:

```
QUOTA WARNING - 2 account(s) >= 85% (max 91.3% user@example.org) | over_warn=2;; over_crit=0;; max_pct=91.3%;85;95
```

Qualsiasi errore (server irraggiungibile, password sbagliata, diritti mancanti, profilo assente) dà
`UNKNOWN` e codice di uscita 3. Le password stanno nel portachiavi dell'utente di sistema che le ha
salvate: esegui `diamante profile set-password NAME` con lo stesso utente del tuo agente di
monitoraggio. Senza terminale una password non salvata non si può chiedere: il controllo è `UNKNOWN`.
</details>

<details>
<summary><b>Report di audit</b></summary>

I file vanno in `--output`, nella cartella dei report del profilo o in `Documents/Diamante reports`.

```bash
diamante report inactive --profile NAME --days 180            # nessun accesso da 180 giorni
diamante report grants   --profile NAME --include-mailboxes   # lento: una richiesta per casella
diamante report shares   --profile NAME --domain example.org
diamante report dl       --profile NAME --format xlsx
diamante report quota    --profile NAME --output ./reports
```

I report contengono dati personali (nomi, indirizzi, attività): conservali e condividili secondo la
vostra policy sulla privacy, e non metterli mai nel repository.
</details>

<details>
<summary><b>Code di posta</b></summary>

```bash
diamante queue list  --profile NAME                       # messaggi per coda e MTA
diamante queue show  --profile NAME --server MTA --queue deferred --filter todomain=example.org
diamante queue action hold --profile NAME --server MTA --queue deferred --id ID --dry-run
diamante queue action delete --profile NAME --server MTA --queue deferred --id ID1 --id ID2
diamante queue flush --profile NAME --server MTA          # postqueue -f
```
</details>

<details>
<summary><b>Account</b></summary>

```bash
diamante account show  user@example.org --profile NAME
diamante account lock  user@example.org --profile NAME --dry-run
diamante account alias user@example.org --profile NAME --add u2@example.org
diamante account lists user@example.org --profile NAME --remove staff@example.org
diamante account password user@example.org --profile NAME --generate
diamante account offboard user@example.org --profile NAME --forward-to manager@example.org --auto-reply "I have left the company." --dry-run
```
</details>

<details>
<summary><b>Onboarding</b></summary>

I modelli sono salvati per profilo; `example` stampa un modello da cui partire.

```bash
diamante onboard example > office.json
diamante onboard import office.json --profile NAME
diamante onboard list --profile NAME
diamante onboard run "Office staff" --given Anna --surname Rossi --title Clerk --profile NAME --dry-run
diamante onboard export shared.json --profile NAME
```
</details>

<details>
<summary><b>Accessi e blocchi</b></summary>

`account unlock` riporta lo stato ad attivo e azzera gli accessi falliti; `end-sessions` usa l'accesso
delegato registrato (non ancora verificato su un server reale).

```bash
diamante logins locked   --profile NAME [--domain example.org] [--json]
diamante logins expiring --profile NAME --days 14
diamante logins inactive --profile NAME --days 90
diamante logins sessions --profile NAME --type soap --account user@example.org
diamante account unlock user@example.org --profile NAME --dry-run
diamante logins end-sessions user@example.org --profile NAME --dry-run
```
</details>

<details>
<summary><b>Domini e classi di servizio</b></summary>

Sola lettura. Gli account sono contati con `CountAccount` (gli account di sistema e le risorse di
calendario non sono contati, come per i limiti di account).

```bash
diamante domains list --profile NAME [--json]   # stato, account/limite, classe di servizio predefinita
diamante domains show example.org --profile NAME
diamante cos list --profile NAME                # account e domini per classe di servizio
diamante cos show standard --profile NAME
diamante cos usage standard --profile NAME --accounts   # chi la usa (più lento con --accounts)
```
</details>

<details>
<summary><b>Firme</b></summary>

`push` apre l'accesso delegato a ogni casella, quindi richiede la modalità scrittura anche con
`--dry-run`, che legge le caselle e mostra le differenze senza cambiare nulla.

```bash
diamante signature placeholders
diamante signature preview --profile NAME --html sig.html --text sig.txt --domain example.org --out preview
diamante signature push --profile NAME --name Institutional --html sig.html --domain example.org --set-default --dry-run
```
</details>

<details>
<summary><b>Casella e sorveglianza</b></summary>

Profilo utente: la propria casella; profilo amministratore: `--account` con accesso delegato, modalità
scrittura e conferma; ogni apertura ed esportazione finisce nel registro di audit. Ctrl+C ferma la
sorveglianza.

```bash
diamante mailbox folders --profile NAME --account user@example.org
diamante mailbox search  --profile NAME --account user@example.org --folder /Inbox --query "has:attachment"
diamante mailbox export  --profile NAME --account user@example.org --folder /Inbox --query "from:pec@example.org" --out exports
diamante watch rules
diamante watch run    --profile NAME --account pec@example.org --folder /Inbox --rule pec --rule export --out watch-output
diamante watch run    --profile NAME --account pec@example.org --rule log --out watch-output --once
diamante watch status --profile NAME --account pec@example.org
```
</details>

<details>
<summary><b>Confronti e istantanee</b> (uscita 0 = identici, 1 = differenze)</summary>

```bash
diamante compare account alice@example.org bob@example.org --profile NAME
diamante compare account alice@example.org bob@example.org --profile NAME --set-only --all
diamante compare account alice@example.org --profile prod --other-profile test
diamante compare cos default vip --profile NAME --json
diamante compare dl staff@example.org team@example.org --profile NAME --export reports --format xlsx,pdf
diamante compare calendar alice@example.org bob@example.org --profile NAME
diamante compare events alice@example.org bob@example.org --profile NAME --from 2026-12-01 --to 2027-01-01
diamante snapshot save account alice@example.org bob@example.org --profile NAME
diamante snapshot list --profile NAME
diamante snapshot diff account alice@example.org --profile NAME
```
</details>

<details>
<summary><b>Chi ha accesso, Ricerche inverse e Trova</b></summary>

`find owner`, `conflicts` e `tree` escono con 1 quando trovano un problema.

```bash
diamante access account alice@example.org --profile NAME --expand
diamante access dl staff@example.org --profile NAME --no-members
diamante access folder alice@example.org /Calendar --profile NAME
diamante reverse all alice@example.org --profile NAME            # cosa può aprire, inviare, ...
diamante reverse access alice@example.org --profile NAME --all-domains
diamante reverse forward alice@example.org --profile NAME --json
diamante find text alice --profile NAME --kind account --kind alias
diamante find owner info@example.org --profile NAME
diamante find conflicts --profile NAME --domain example.org
diamante find tree staff@example.org --profile NAME --recipients
```
</details>

<details>
<summary><b>Doctor</b> (uscita 1 con un avviso o un problema critico)</summary>

```bash
diamante doctor run --profile NAME --problems --explain
diamante doctor run --profile NAME --section dns --domain example.org --dkim-selector sel1
diamante doctor run --profile NAME --export reports --format xlsx,pdf
diamante doctor selectors sel1 example.org:sel2 --profile NAME   # salvati nel profilo
diamante doctor dns-servers 192.0.2.53 --profile NAME   # server DNS da interrogare (--clear: quelli di questo computer)
diamante check dns --profile NAME --dns-server 192.0.2.53   # solo per questa esecuzione
diamante check doctor --profile NAME
diamante check cert   --profile NAME --warn 30 --crit 7          # giorni rimasti
diamante check dns    --profile NAME --domain example.org
```

Le chiavi DKIM si trovano solo conoscendone il selettore (dal DNS non si può scoprire): indica quelli
con cui firma il tuo server. Le richieste DNS vanno al resolver configurato su questo computer.
</details>

<details>
<summary><b>Storico e previsioni</b></summary>

Il server viene solo letto; le letture restano in un file locale per profilo.

```bash
diamante history record   --profile NAME          # da pianificare, es. ogni 30 minuti
diamante history show     queue mta.example.org --profile NAME --days 7
diamante history forecast --profile NAME --within 60
diamante check forecast   --profile NAME --warn 30 --crit 7   # giorni prima che una casella sia piena
```

Su Windows, pianifica `diamante-cli.exe history record --profile NAME --quiet` con l'Utilità di
pianificazione, con l'utente proprietario del profilo (la password viene letta dal suo portachiavi).
</details>

<details>
<summary><b>Operazioni massive</b></summary>

```bash
diamante bulk align account model@example.org a@example.org b@example.org --profile NAME          # mostra le differenze
diamante bulk align account model@example.org a@example.org --profile NAME --pick attrs:zimbraFeatureMailEnabled --pick memberships
diamante bulk align cos staff guests --profile NAME --pick attrs:zimbraMailQuota --dry-run
diamante bulk clone model@example.org new@example.org --profile NAME --set displayName="New Person" --generate-password
diamante bulk template --attr description > changes.csv
diamante bulk csv changes.csv --profile NAME --dry-run
```

`--pick` è `sezione[:chiave[=valore]]`: sezioni `attrs`, `aliases`, `memberships` (account), `members`,
`owners` (liste), `shares` (calendari); senza chiave, ogni differenza della sezione. Nel CSV una cella
vuota lascia il valore com'è e `(empty)` lo toglie.
</details>

<details>
<summary><b>Agende</b> (uscita 0 = c'è un orario libero comune, 1 = nessuno)</summary>

```bash
diamante calendar freebusy alice@example.org bob@example.org --profile NAME --from 2026-12-07 --days 5 --start 09:00 --end 18:00 --min 60
```
</details>

Liste di distribuzione, risorse e accesso alle caselle si gestiscono dall'interfaccia grafica.

### Versioni di Carbonio e limiti noti

| | |
|---|---|
| **Scritto per** | La documentazione delle API SOAP 4.36.3, la tabella degli attributi 5.5.0 e i changelog di Carbonio 26.3, 26.6 e 26.9 (controllati il 28/12/2026). |
| **Visto su un server reale** | Carbonio 26.9, solo in lettura: ruolo dell'account, domini e classi di servizio visibili, `GetQuotaUsage`. |
| **Mai provato su un server reale** | Tutto il resto, **comprese tutte le modifiche**. Comincia con la modalità scrittura spenta, usa la simulazione, poi prova su un account di test. L'elenco dei controlli è in [docs/REAL_SERVER_CHECKS.it.md](docs/REAL_SERVER_CHECKS.it.md): i risultati sono benvenuti. |
| **Versioni precedenti** | Potrebbero funzionare, ma nessuna è stata provata, quindi non è promessa una versione minima. La quota unificata richiede la 26.6 o successiva. |

Limiti noti:

- **Autenticazione a due fattori**: un account con la 2FA attiva non può accedere a
  Diamante. [Da Carbonio 26.6](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.06.0.html)
  l'accesso SOAP pretende il secondo fattore, e la documentazione non dice come inviare il codice.
- **Quota unificata: sola lettura.** La sua
  [API ufficiale](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html)
  è una beta che non indica l'indirizzo pubblico né l'unità dei numeri. Diamante la chiede
  sulla porta admin (o all'indirizzo scritto nel profilo) e mostra la dimensione "se in
  byte"; non modifica la quota.
- **Salute, Storico e `check quota`** usano ancora `GetQuotaUsage`, che conta solo la posta
  e può non indicare limiti dove è attiva la quota unificata.
- Alcune modifiche a server e configurazione globale richiedono il riavvio di un servizio:
  Diamante dice quali, ma non li riavvia. Un nuovo certificato del dominio viene usato solo dopo
  il riavvio del Proxy di Carbonio.
- **Certificato del dominio**: la documentazione non dice in che ordine si salvano certificato e
  catena delle autorità; Diamante mette prima il certificato. Provalo su un dominio di test.
- **Non presenti in Diamante**, perché manca un'API documentata (o completa): SAML, ruoli degli
  amministratori delegati, backup e ripristino, notifiche, abbonamenti, legal hold, HSM e S3,
  criteri per i due fattori, caricamento dei loghi. I volumi di archiviazione sono solo quelli
  del server di posta a cui Diamante è collegato.

Ogni richiesta, attributo e standard usato, con il link alla pagina ufficiale:
**[docs/SOURCES.it.md](docs/SOURCES.it.md)**.

### Sviluppo

```bash
ruff check .
ruff format --check .
pytest
```

Per costruire i pacchetti del sistema su cui sei (risultato in `dist/`; Windows: gli eseguibili, macOS:
lo zip dell'app, Linux: l'AppImage, che richiede anche `--appimagetool PERCORSO
--appimage-runtime PERCORSO`, vedi `.github/workflows/release.yml`):

```bash
pip install -e .[build]
python tools/build.py
```

Documentazione: [come contribuire](CONTRIBUTING.it.md), [sicurezza](SECURITY.it.md),
[novità](CHANGELOG.it.md), [fonti ufficiali](docs/SOURCES.it.md),
[controlli su un server reale](docs/REAL_SERVER_CHECKS.it.md) e, solo in inglese,
[roadmap e punti aperti](docs/ROADMAP.md).

---

<p align="center">
  License: <a href="LICENSE">MIT</a> — Copyright (c) 2026 Diamante contributors.<br>
  Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of Zextras s.r.l.
</p>
