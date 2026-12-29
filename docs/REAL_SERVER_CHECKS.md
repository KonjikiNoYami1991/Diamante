<p align="center"><img src="../diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Checks on a real Carbonio server</h1>

<p align="center"><em>Try Diamante on your Carbonio, reading only</em></p>

<p align="center"><b>English</b> · <a href="REAL_SERVER_CHECKS.it.md">Italiano</a></p>

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../CHANGELOG.md">Changelog</a> ·
  <b>Real server checks</b> ·
  <a href="SOURCES.md">Official sources</a> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="../CONTRIBUTING.md">Contributing</a>
</p>

---

Every request in Diamante is written from the official API reference and tested against
mocked responses only. This list checks, on a real server, the open points of
[ROADMAP.md](ROADMAP.md) marked "→ verify on a real server" that can be checked by
**reading**. Every command below is read-only: nothing changes on Carbonio. Keep
**write mode off** in the profile for the whole run; Diamante refuses every command that
writes anyway.

`NAME` is the profile name. `user@example.org`, `list@example.org` and `example.org`
stand for real objects of your server: pick an ordinary user that has at least one
list, one alias and one shared folder.

## How to report the results

- Paste the output command by command (an issue, or the session you are working with).
  Mask real names and addresses if you prefer (e.g. `jane.doe@…` → `user1@…`): the shape
  and the values matter, not the people. Never commit real output, exports or
  screenshots with real data.
- If a command fails, run it again with `-v` right after `diamante`
  (e.g. `diamante -v whoami --profile NAME`). It prints the SOAP requests and responses
  with tokens and passwords redacted, but with real names and addresses: mask them
  before sharing.
- For each point, record in ROADMAP "Open points" what was found and the Carbonio
  version it was found on.

## 0. Setup

Download the command line of the release to check from the GitHub Releases page and
check it against `SHA256SUMS.txt` (see "Download" in the README):

- Windows: `diamante-cli-<version>-windows.exe` (SmartScreen may ask for confirmation).
- Linux: the AppImage with `--cli` first (`./Diamante-<version>-linux-x86_64.AppImage --cli`).
- macOS: `Diamante.app/Contents/MacOS/diamante-cli` from the app bundle zip.

Below, `diamante` stands for that command. First:

```
diamante version
```

It must print the version of the release. To check changes not yet released, run from
source instead: clone the repository, `pip install -e .` in a virtual environment.

Profiles saved by an earlier version are read as they are. Otherwise:

```
diamante profile add --name NAME --host mail.example.org --username admin@example.org
```

## 1. Connection and role (open point 5)

```
diamante profile test NAME
diamante whoami --profile NAME --json
```

With a **delegated admin** account too (or a test one), in a second profile:

```
diamante whoami --profile NAME-DELEGATED --json
diamante domains list --profile NAME-DELEGATED
diamante -v domains list --profile NAME-DELEGATED
diamante check quota --profile NAME-DELEGATED
```

> [!TIP]
> **To find out.** Is the role right? Are the delegated admin's domains right? Does
> `domains list` show only its domains? Does the server already filter `GetAllDomains`
> for a delegated admin (visible in the `-v` output, before Diamante's own filter)?
> 
## 2. Monitoring checks (open points 6, 30)

```
diamante check health   --profile NAME
diamante check services --profile NAME --json
diamante check queue    --profile NAME
diamante check quota    --profile NAME --json
diamante check cert     --profile NAME
diamante check dns      --profile NAME
diamante check lockouts --profile NAME
diamante check domain-limits --profile NAME
```

If `check dns` reports SPF/DMARC missing that exist on the Internet, this computer's
DNS may be a company server with internal copies of the zones (an "Internal DNS"
warning says so): ask a public DNS server for that run, e.g.
`diamante check dns --profile NAME --dns-server <IP of a public resolver>`, or save it
in the profile with `diamante doctor dns-servers <IP> --profile NAME`.

> [!TIP]
> **To find out.** The Carbonio version (printed by `profile test`; for the unified quota,
> open point 30, 26.06, 26.09 or later matters). Are the services reported as stopped
> really stopped (open point 6)?
> 
## 3. Directory: domains, classes of service, searches (open point 31)

```
diamante domains list --profile NAME
diamante domains show example.org --profile NAME --json
diamante cos list --profile NAME
diamante cos usage default --profile NAME
diamante account show user@example.org --profile NAME
diamante find text doe --profile NAME
diamante find owner info@example.org --profile NAME
diamante find conflicts --profile NAME
diamante find tree list@example.org --profile NAME
```

> [!TIP]
> **To find out.** Do the numbers (accounts per domain and per class of service, limits)
> match the Carbonio admin console?
> 
## 4. Logins and lockouts (open points 7, 28, 29)

```
diamante logins locked   --profile NAME
diamante logins expiring --profile NAME
diamante logins inactive --profile NAME --days 90
diamante logins sessions --profile NAME --json
```

> [!TIP]
> **To find out.** Is the last login of someone you know plausible? Is anyone who uses mail
> reported as "never logged in"? Are the session start and last-use dates right (this
> year, not 1970 or far in the future)?
> 
## 5. Mail queues (open points 9, 10)

```
diamante queue list --profile NAME
```

If a queue has messages (usually `deferred`), with the MTA name shown by `queue list`:

```
diamante queue show --server MTA-NAME --queue deferred --profile NAME --json
diamante queue show --server MTA-NAME --queue deferred --filter todomain=example.net --profile NAME
```

> [!TIP]
> **To find out.** Are the message dates right? Does the filter narrow the list?
> 
## 6. Reverse searches and who has access (open points 18, 22, 24)

```
diamante reverse all user@example.org --profile NAME --no-shares
diamante reverse access user@example.org --profile NAME
diamante access account user@example.org --profile NAME
diamante access dl list@example.org --profile NAME
diamante access folder user@example.org /Calendar --profile NAME
```

`reverse access` without `--no-shares` asks every mailbox of the domain: on large
domains it takes a while (Ctrl+C stops it; in the GUI, the Stop button of Reverse
searches keeps the partial results).

> [!TIP]
> **To find out.** Does it find the shares, the "send as" / "send on behalf of" rights and
> the forwarding to that person you know of (also forwarding with several addresses)?
> 
## 7. Doctor and reports

```
diamante doctor run --profile NAME --problems --explain
diamante report inactive --profile NAME --format xlsx --output FOLDER
diamante report dl --profile NAME --format xlsx --output FOLDER
```

> [!TIP]
> **To find out.** Any false alarms in the Doctor? Do the reports open in Excel? (Keep the
> files local; describe what is wrong instead of sharing them.)
> 
### Unified quota (open point 30, Carbonio 26.06+)

Open an account card (Accounts page), then its *Unified quota* tab; do the same on a
class of service and on a domain. Compare with the account's *Storage Usage* in the
Admin Panel.

> [!TIP]
> **To find out.** Does it answer on the admin port, or with which error? If the Admin Panel
> calls another address (browser developer tools, Network, "quota"), write the part before
> `/admin/quota` in the profile (Storage Quota API address) and try again. Is the size
> "if in bytes" the one the Admin Panel shows?
> 
### Console functions that only read (new in 1.4.0)

In the graphical interface, always with write mode off:

- **Domains and classes of service**, a domain, *All settings*: do the values match the Admin
  Panel, and does "Where it comes from" look right? The same on a class of service.
- *Checks and address book*: read the certificate; list the synchronisation accounts; if the
  domain uses LDAP or Active Directory, try the authentication with your own user.
- **Servers and configuration**, *Storage volumes*: are the volumes, their types and the current
  ones right?
- **Administrators**: is anyone missing, or shown with the wrong kind?
- An account card, *Mailbox* menu: is the size of the mailbox right?

## 8. Optional: your own mailbox (open points 13, 14, 17)

Only with a **user** profile (your own account, `profile add … --user`), which reads
your own mailbox and opens no one else's:

```
diamante mailbox folders --profile NAME-USER
diamante mailbox search --profile NAME-USER --query "in:inbox" --limit 5 --json
diamante calendar freebusy user@example.org colleague@example.org --profile NAME
```

> [!TIP]
> **To find out.** Are the message dates right? Does the free/busy match the calendars?
> 
## Left out on purpose

Open points 8, 11, 12, 20, 25, 26 and 27 can be checked only by **writing** to the
server (queue actions, offboarding, delegated access, shares, unlock, ending
sessions), like every creation, deletion, rename, certificate upload and volume change of
1.4.0, and every duplicate of 1.5.0 (account, list, resource, domain). Check them in a second round, on a test account, once reading works.
