<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
    <img src="docs/assets/banner-light.svg" width="100%" alt="Diamante: desktop app and command line for mail administrators">
  </picture>
</p>

<h1 align="center">Diamante</h1>

<p align="center"><em>Management & health-check suite for Carbonio</em></p>

<p align="center"><b>English</b> · <a href="README.it.md">Italiano</a></p>

<p align="center">
  <a href="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml"><img src="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/KonjikiNoYami1991/Diamante/releases"><img src="https://img.shields.io/github/v/release/KonjikiNoYami1991/Diamante?include_prereleases&amp;label=release" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/python-3.12%20%E2%86%92%203.15-1a5fb4" alt="Python 3.12 to 3.15">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-1a5fb4" alt="Windows, Linux, macOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a5fb4" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#download"><b>Download</b></a> ·
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#command-line">Command line</a> ·
  <a href="#carbonio-versions-and-known-limits">Known limits</a> ·
  <a href="#guides">Guides</a>
</p>

Diamante is an open-source **desktop app and command line for the administrators of
Carbonio mail servers**. It aims to replace the web admin console, and adds the tools the
console does not have: who has access to what, side-by-side comparisons, bulk changes from a
model, a "Doctor" that finds forgotten problems, trends and quota forecasts.

<p align="center">
  <img src="docs/screenshots/overview.png" width="85%" alt="Overview: state of the servers at a glance and the most used actions">
</p>

| 🖥️ A real desktop program | 🎛️ Every setting in its place | 🔎 Answers the console lacks | 🤖 Ready for monitoring |
|---|---|---|---|
| Windows, Linux and macOS; Italian and English; light, dark and high contrast. | 583 settings for accounts, 223 for domains, 730 for servers and global configuration, in words. | Who can open this mailbox? Who forwards mail to whom? When will it be full? | `diamante check …` with the exit codes Nagios, Icinga and RMM tools expect. |

> [!WARNING]
> **No change has ever been tried on a real Carbonio server**, and only a few reads have.
> Every request follows the [official documentation](docs/SOURCES.md) and is tested against
> simulated answers. Start with write mode off, use the dry run, then try on a test account.
> See [known limits](#carbonio-versions-and-known-limits).

> [!NOTE]
> This page describes **v1.5.0**. What changed is in the [changelog](CHANGELOG.md).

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

Pages are grouped in sections, as in the bar on the left of the window. Admin pages need an
admin profile, and a page appears only if it is enabled in the profile: a new profile starts
with Health only, turn on the others in **Menu → Profiles**.

### 📈 Monitoring

| Page | In short |
|---|---|
| **Health** | Server health, stopped services, mail queues, fullest mailboxes. |
| **History** | Queues, services and quotas over time, with the day each mailbox gets full. |
| **Mail queue** | Browse and filter every queue; hold, release, requeue, delete, flush. |
| **Doctor** | Finds forgotten problems and explains them, DNS and certificate included. |

<details>
<summary>More about monitoring</summary>

- **Health**: manual or automatic refresh, thresholds per profile. Where the server gives no
  quota limit it shows the largest mailboxes by space used.
- **History**: recorded on your computer only, with trend charts and forecasts.
- **Mail queue**: every message an action touches is listed in the confirmation.
- **Doctor**: forwarding outside or in loops, empty or ownerless lists, closed accounts still in
  lists or holding rights, forgotten automatic replies, never-used accounts, expiring passwords,
  inactive administrators, the TLS certificate, and MX, SPF, DMARC and DKIM of the domains. It names
  the DNS servers asked (they can be set per profile) and warns about internal copies of a zone.
  Results can be exported to XLSX and PDF.
- **Command line checks**: `health`, `services`, `queue`, `quota`, `doctor`, `cert`, `dns`,
  `forecast`, `lockouts`, `domain-limits`; one line with perfdata, exit codes 0 OK, 1 WARNING,
  2 CRITICAL, 3 UNKNOWN.
</details>

### 👥 Users and groups

| Page | In short |
|---|---|
| **Accounts** | Everything about an account on one card, from creation to offboarding. |
| **Onboarding** | A new employee from a template, in one plan to confirm. |
| **Logins and lockouts** | Who is locked out, expiring or inactive; unlock and end sessions. |
| **Distribution lists** | Members, aliases, properties, owners; dynamic lists too. |
| **Resources** | Rooms and equipment with their booking rules. |
| **Find** | One search over accounts, lists, aliases and resources; address conflicts. |
| **Who has access** | Every grant, share, owner and member on an account, list or folder. |
| **Reverse searches** | From a person: what they can open, send for, receive and appear in. |

<details>
<summary>More about users and groups</summary>

- **Accounts, everyday work**: create, duplicate, change, rename, delete (typing the address to confirm), lock
  and unlock, aliases, lists, password reset, **automatic reply** with dates, **forwarding** (hidden
  one too), "send as" and "send on behalf of", access to the mailbox and its folders, and an
  **offboarding wizard**.
- **Accounts, settings**: **583 settings and policies** in groups (features, preferences, contact
  data, password, session, retention and mobile rules), each inherited or set on the account.
- **Accounts, person card**: *Seen from the other side* shows what the person can open, for whom they
  can send, who forwards mail to them and where they appear; open sessions on request.
- **Accounts, mailbox**: size, recalculation of space and counts, rebuild of the search index, and
  the **unified quota** (read only, Carbonio 26.06+).
- **Onboarding**: address from given name and surname (e.g. `{given}.{surname}`), aliases, class of
  service, lists, attributes, signature and shared mailboxes. The password is generated, shown once
  and changed at the first login. Templates can be exported and shared.
- **Logins and lockouts**: until when an account is locked, failed logins, passwords expired or about
  to expire, accounts never used or idle for N days, open web, IMAP and admin sessions.
- **Distribution lists**: paste many addresses at once; create, duplicate, rename and delete; dynamic lists with
  their members rule (an LDAP query).
- **Resources**: automatic accept, decline if busy, recurring meetings, allowed conflicts, capacity,
  place and contact; create, duplicate, rename and delete.
- **Find**: whose an address is, addresses used twice, aliases pointing nowhere, the tree of a nested
  list with its cycles and actual recipients.
- **Who has access**: domain grants and denials too, with groups expanded into people and the chain of
  nested lists.
- **Reverse searches**: shared folders are found by asking every mailbox of the domain, with progress
  and Stop.
</details>

### 📬 Mailboxes and calendars

| Page | In short |
|---|---|
| **Mailbox** | Folders, search and preview; export of messages and attachments. |
| **Calendars** | Free/busy of several people side by side, and the slots free for all. |
| **Signatures** | Institutional signatures filled from the directory, previewed and pushed. |
| **Watcher** | Rules that run in real time on the mail arriving in a folder. |

<details>
<summary>More about mailboxes and calendars</summary>

- **Mailbox**: never marks as read; exports the original EML, a PDF summary and the attachments, with
  the content of signed `.p7m` files extracted.
- **Signatures**: HTML and text with placeholders (`{{displayName}}`, `{{title}}`…), differences per
  mailbox; a user's own signature is never overwritten unless you ask.
- **Watcher**: CSV log, export, register of Italian certified mail (PEC) receipts; no message is
  processed twice.
</details>

### 🛠️ Administration

| Page | In short |
|---|---|
| **Domains and classes of service** | Every setting, limits and seats, certificates, address book. |
| **Servers and configuration** | Global configuration, every server, storage volumes. |
| **Administrators** | Who administers what; give or take away global administration. |
| **Bulk** | Make many objects like a model, or change them from a CSV. |
| **Compare** | Two to four objects side by side (accounts, lists, resources, domains, classes of service…), also across servers and over time; started from any card or list with **Compare…**. |
| **Reports** | Audit reports in XLSX and PDF. |

<details>
<summary>More about administration</summary>

- **Domains**: create, duplicate (settings only) and delete; **223 settings** (LDAP or Active Directory authentication, global
  address list, automatic account creation, disclaimer, look of the web interfaces…); accounts against
  the **account limits**; **seats by size**, which providers often sell as licences; the fullest
  mailboxes.
- **Domains, checks and address book**: try the LDAP or Active Directory authentication and the external
  address book, manage the address book (GAL) synchronisation accounts, read the certificate, upload one
  from PEM files (verified by the server first) or remove it.
- **Classes of service**: create, copy, rename and delete; everything a class gives its accounts, and
  **who uses it**.
- **Deletions** ask to type the name and are refused while the object is in use.
- **Servers and configuration**: 730 settings (MTA and relay, anti-spam, anti-virus, IMAP, POP3, web and
  ports, security, backup, logs…), each with where its value comes from and which services to restart.
  Secrets, keys and certificates are never shown.
- **Storage volumes**: list, create, modify, make current and delete those of the connected mailbox server.
- **Administrators**: global administration is never taken from the account you are signed in with, nor
  from the last global administrator.
- **Bulk**: accounts, lists, classes of service and calendar shares, choosing exactly what to copy; clone
  an account. Identity, system and secret attributes are never written.
- **Compare**: differences in words and symbols, settings by their label and values by their meaning (technical names on request); **snapshots** saved locally show what changed later.
- **Reports**: inactive accounts, administrators and grants, shared folders, lists, mailbox quota.
</details>

### ✨ Everywhere

| | |
|---|---|
| ⌨️ **Fast** | One search box for objects, pages and actions (Ctrl+F), **Compare…** and **Duplicate…** on every card and right-click menu, command palette (Ctrl+K), Ctrl+1…9 for the sections, favourites and recent objects. |
| 🗂️ **Organised** | A list beside every card, a *New* menu on every page, values in words instead of attribute names. |
| 🛟 **Forgiving** | Unsaved changes ask before being lost; failures say what to do, in words. |
| ♿ **Accessible** | Contrast tested to WCAG AA, status always with icon and words, keyboard and screen readers, text from 80 % to 200 %. |
| 📤 **Exportable** | Right-click any table to copy it or save it to Excel or CSV, always as text and never as formulas. |
| 🪪 **Knows who you are** | Recognises global administrators, delegated administrators and users, and shows only what they can use. |

## Screenshots

| | |
|:---:|:---:|
| <img src="docs/screenshots/account.png" alt="Accounts: the list on the left, the card with its form on the right"><br>**Accounts**: list and card | <img src="docs/screenshots/domain-settings.png" alt="Every setting of a domain, with its value and where it comes from"><br>**Domains**: every setting |
| <img src="docs/screenshots/servers.png" alt="Global configuration and servers, one control per setting"><br>**Servers and configuration** | <img src="docs/screenshots/administrators.png" alt="Administrators with kind, status and last sign-in"><br>**Administrators** |
| <img src="docs/screenshots/doctor.png" alt="Doctor: findings by severity, each explained"><br>**Doctor** | <img src="docs/screenshots/calendar.png" alt="Free/busy of three people side by side"><br>**Calendars** |

<p align="center">
  <img src="docs/screenshots/compare.png" width="85%" alt="Compare: two accounts side by side, settings in words, only the differences"><br>
  <b>Compare</b>: two accounts side by side, in words
</p>

<p align="center"><sub>Invented example data. The interface is in Italian too.</sub></p>

## Download

> [!TIP]
> On a Windows PC with a strict antivirus or EDR choose the **onedir zip**: it never unpacks
> anything to `%TEMP%`.

Every [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contains, for
Windows (x86_64), Linux (x86_64) and macOS (Apple Silicon), the graphical interface and
the command line:

| File | What it is |
|---|---|
| 🪟 `Diamante-<version>-windows.exe` | Windows: the graphical interface (single file). |
| 🪟 `diamante-cli-<version>-windows.exe` | Windows: the command line (single file), same commands as `diamante` below. |
| 🪟 `Diamante-<version>-windows-onedir.zip` | Windows: both, in one folder. Single-file executables unpack themselves to `%TEMP%` at every start; this one does not, so prefer it where an EDR/antivirus is strict. |
| 🐧 `Diamante-<version>-linux-x86_64.AppImage` | Linux: one file with both (glibc 2.35 or newer, e.g. Ubuntu 22.04+, Debian 12+). |
| 🍎 `Diamante-<version>-macos-arm64.zip` | macOS 14 or later on Apple Silicon: `Diamante.app`, with the command line inside. |
| 🔑 `SHA256SUMS.txt` | Checksums of every file: `Get-FileHash <file>` (Windows), `sha256sum -c SHA256SUMS.txt --ignore-missing` (Linux), `shasum -a 256 <file>` (macOS). |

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

```text
QUOTA WARNING - 2 account(s) >= 85% (max 91.3% user@example.org) | over_warn=2;; over_crit=0;; max_pct=91.3%;85;95
```

Any error (unreachable server, wrong password, missing rights, missing profile) gives
`UNKNOWN` and exit code 3. Passwords live in the keyring of the OS user that stored them:
run `diamante profile set-password NAME` as the same user your monitoring agent runs as.
Without a terminal a password that is not saved cannot be asked: the check is `UNKNOWN`.

The text after the state follows the language of the settings (Italian by default); states, exit
codes, performance data and `--json` names never change. Choose it in Menu → Settings, or, without
the window, with `{"language": "en"}` in the `settings.json` of the agent's user: `%LOCALAPPDATA%\Diamante`
(Windows), `~/.config/Diamante` (Linux), `~/Library/Application Support/Diamante` (macOS), or
`diamante-data` in portable mode.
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
| 📘 **Written for** | The SOAP API reference 4.36.3, the attribute table 5.5.0 and the changelogs of Carbonio 26.3, 26.6 and 26.9 (checked on 2026-12-29). |
| 👁️ **Seen on a real server** | Carbonio 26.9, reading only: role of the account, visible domains and classes of service, `GetQuotaUsage`. |
| ⚠️ **Not tried on a real server** | Everything else, **including every change** and every duplicate. Start with write mode off, use dry run, then try on a test account. The list of checks is in [docs/REAL_SERVER_CHECKS.md](docs/REAL_SERVER_CHECKS.md): results are welcome. |
| 🕰️ **Older versions** | They may work, but none was tested, so no minimum version is promised. The unified quota needs 26.6 or later. |

### Known limits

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
- **Service restarts**: some changes to servers and global configuration need a service restart: Diamante says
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

## Guides

| Guide | What it is for |
|---|---|
| 📝 [Changelog](CHANGELOG.md) | What is new in each version. |
| 🧪 [Checks on a real server](docs/REAL_SERVER_CHECKS.md) | Read-only commands to try Diamante on your Carbonio. |
| 📚 [Official sources](docs/SOURCES.md) | Every request, attribute and standard, with a link to its page. |
| 🔐 [Security](SECURITY.md) | How data is protected, and how to report a vulnerability. |
| 🤝 [Contributing](CONTRIBUTING.md) | Rules, workflow and releases. |
| 🗺️ [Roadmap](docs/ROADMAP.md) | Decisions and open points (working notes). |

---

<p align="center">
  License: <a href="LICENSE">MIT</a> — Copyright (c) 2026 Diamante contributors.<br>
  <sub>Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of Zextras s.r.l.</sub>
</p>
