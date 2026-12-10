<p align="center"><img src="diamante/assets/diamante.png" width="112" alt="Diamante icon"></p>

<h1 align="center">Diamante</h1>

<p align="center"><em>Management & health-check suite for Carbonio</em></p>

<p align="center">
  <a href="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml"><img src="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="https://github.com/KonjikiNoYami1991/Diamante/releases"><img src="https://img.shields.io/github/v/release/KonjikiNoYami1991/Diamante?include_prereleases&amp;label=release" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-blue" alt="Python 3.12 and 3.13">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey" alt="Windows, Linux, macOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#screenshots">Screenshots</a> ·
  <a href="#download-windows">Download</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#command-line">Command line</a> ·
  <a href="#italiano">🇮🇹 Italiano</a>
</p>

---

Diamante is an open-source **desktop app and command line for the administrators of
Carbonio mail servers**. It talks to the server only through the official SOAP API and
aims to be a full replacement for the web admin console, plus the clever, often-requested
tools the console does not have: who has access to what, side-by-side comparisons, bulk
changes from a model, a "Doctor" that finds forgotten problems, trends and quota forecasts.

It works with any Carbonio installation: nothing about your environment is hardcoded,
everything comes from the connection profiles you create.

> [!NOTE]
> **Status: v1.0.0 — milestone M17 complete** (search as you type, export of every
> table, distribution lists, automatic reply / forwarding / send rights, resources,
> mailbox access, domains and classes of service). Next: release builds for Windows,
> Linux and macOS (M18). Every request is written from the official API
> reference and tested against mocked responses; not yet verified on a real server.
> What comes next: [docs/ROADMAP.md](docs/ROADMAP.md).

## Safe by design

| | |
|---|---|
| 🔒 **No secrets on disk** | Passwords live only in the OS keyring (Windows Credential Manager, macOS Keychain, Secret Service); auth tokens stay in memory. Profiles are exported **without secrets**. |
| 👀 **Read-only by default** | Write mode is an explicit switch per profile. Every change to Carbonio — from a button, a menu, a shortcut or the palette — is a plan shown in full, with **confirmation, dry run and a local audit log**. |
| 🕵️ **Delegated access is audited** | Opening or changing someone else's mailbox (shares, signatures, export) needs an admin profile and write mode, and every access is written to the audit log. |
| 🛡️ **TLS verified** | Verify (default), custom CA bundle, or insecure for labs only — with a permanent red badge. |
| 🧹 **Clean logs** | Tokens, passwords, cookies and `Authorization` headers are redacted from every log line. |
| 🧩 **EDR friendly** | No PowerShell, no code generated at runtime; a "onedir" build that never unpacks to `%TEMP%`. |

## Features

The sidebar groups the pages as below. Admin pages need an admin profile; a page appears
only if it is enabled in the profile.

### 📈 Monitoring

| Page | What it does |
|---|---|
| **Health** | Server health, stopped services, mail queues of every MTA, fullest mailboxes; manual or automatic refresh, thresholds per profile. |
| **History** | Queues, services and mailbox quotas recorded over time on your computer, trend charts and the estimated day each mailbox gets full. |
| **Mail queue** | Browse, filter and page the queues of every MTA; hold, release, requeue, delete and flush (write mode, every message listed in the confirmation). |
| **Doctor** | Forwarding outside or in loops, empty or ownerless lists, closed accounts still in lists or holding rights, forgotten auto-replies, never-used accounts, expiring passwords, inactive administrators, the TLS certificate and the mail DNS of the domains (MX, SPF, DMARC, DKIM). Each finding explained, exportable to XLSX/PDF. |
| **Monitoring checks** | `diamante check health\|services\|queue\|quota\|doctor\|cert\|dns\|forecast\|lockouts\|domain-limits` for Nagios / Icinga / RMM tools: one line with perfdata, exit codes 0 OK / 1 WARNING / 2 CRITICAL / 3 UNKNOWN. |

### 👥 Users and groups

| Page | What it does |
|---|---|
| **Accounts** | An account card: create, modify, lock/unlock, aliases, distribution lists, password reset, **automatic reply** with dates, **forwarding** (also hidden), **send rights** ("send as" / "send on behalf of"), **access** to the mailbox and its folders (read, edit, manage), and an **offboarding wizard**. Every change is a plan with per-step results and rollback notes. |
| **Onboarding** | A new employee from a **template**: address from given name and surname (e.g. `{given}.{surname}`), aliases, class of service, lists, fixed attributes, an institutional signature and access to shared mailboxes, all in one plan to confirm. The password is generated, shown once and must be changed at the first login. Templates are saved per profile and can be exported to share with colleagues. |
| **Logins and lockouts** | Accounts **locked out by failed logins** (until when, or already over) with **unlock**, failed logins recorded, passwords expired or about to expire, accounts never used or with no login for N days, and the **open sessions** (web, IMAP, admin) with "end the user's web sessions". The account card shows the same in words. |
| **Distribution lists** | A list card with members (paste many addresses at once), aliases, properties, owners (shown) and every attribute; create and delete lists. |
| **Resources** | Rooms and equipment: booking rules (automatic accept, decline if busy, recurring meetings, allowed conflicts), place (capacity, site, building, floor, room), contact and every attribute; create and delete resources. |
| **Find** | One search over accounts, lists, aliases and resources; whose an address is; addresses used twice and aliases pointing nowhere; the tree of a nested list with cycles and its actual recipients. |
| **Who has access** | For an account, a list or a folder: every grant (domain grants and denials too), shared folder, owner and member; groups expanded into people, with the chain of nested lists. |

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
| **Domains and classes of service** | Every domain with its status, accounts per class of service against the **account limits** (whole domain and per class of service, marked in words when near full), default class of service, virtual host names and every setting, plus the fullest mailboxes; every class of service with its policies and **who uses it** (accounts per domain, and the accounts themselves on request, including those that get it as the domain default). Read-only. |
| **Bulk** | Make accounts, lists, classes of service or calendar shares like a model, choosing exactly what (an attribute, a value, an alias, a member, a share…), also across servers; clone an account; changes from a CSV. Identity, system and secret attributes are never written. |
| **Compare** | Two to four accounts, classes of service, lists or calendars side by side, also from different servers (e.g. production and test); differences marked in words and symbols. **Snapshots** save them locally to see later what changed. |
| **Reports** | Audit reports to XLSX and PDF: inactive accounts, administrators and grants, shared folders, distribution lists, mailbox quota. |

### ✨ Everywhere

- **Overview** with the state of the servers at a glance.
- **Search as you type** (Ctrl+F): accounts, lists, aliases, resources and domains in the
  directory, next to your recent objects.
- **Command palette** (Ctrl+K), Ctrl+1…9 to jump to a section, favourites and recent
  objects per profile.
- **Right-click on any table**: copy, export to Excel or CSV exactly as shown, plus the
  actions of the page. Exported cells are always text, never formulas.
- Italian or English; light, dark, high-contrast or system theme (contrast tested to WCAG AA);
  status always shown with icon **and** words; every control reachable from the keyboard.

## Screenshots

<p align="center">
  <img src="docs/screenshots/overview.png" width="49%" alt="Overview">
  <img src="docs/screenshots/account.png" width="49%" alt="Account card">
</p>

More: [Find](docs/screenshots/find.png) · [Doctor](docs/screenshots/doctor.png) ·
[Calendars](docs/screenshots/calendar.png). Screenshots use example data only.

## Download (Windows)

Every [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contains:

| File | What it is |
|---|---|
| `Diamante-<version>-windows.exe` | The graphical interface (single file). |
| `diamante-cli-<version>-windows.exe` | The command line (single file), same commands as `diamante` below. |
| `Diamante-<version>-windows-onedir.zip` | Both, in one folder. Single-file executables unpack themselves to `%TEMP%` at every start; this one does not, so prefer it where an EDR/antivirus is strict. |
| `SHA256SUMS.txt` | Check the download with `Get-FileHash <file>`. |

The executables are not code-signed (a deliberate choice): Windows SmartScreen may ask
for confirmation ("More info" → "Run anyway"); check the download with `SHA256SUMS.txt`.
For portable use, create an empty `portable.flag` next to the executable: data then goes
to `diamante-data\` beside it.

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
diamante profile test NAME      # authenticate + read the server version
diamante profile export FILE    # share profiles without passwords
diamante profile import FILE
```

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
<summary><b>Who has access and Find</b></summary>

`find owner`, `conflicts` and `tree` exit 1 when they find a problem.

```bash
diamante access account alice@example.org --profile NAME --expand
diamante access dl staff@example.org --profile NAME --no-members
diamante access folder alice@example.org /Calendar --profile NAME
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

## Development

```bash
ruff check .
ruff format --check .
pytest
```

Build the Windows executables (output in `dist/`):

```bash
pip install -e .[build]
python tools/build.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and
[CHANGELOG.md](CHANGELOG.md).

---

## Italiano

<p align="center"><em>Suite di gestione e controllo dello stato per Carbonio</em></p>

Diamante è un'applicazione desktop e a riga di comando, open source, **per chi amministra
server di posta Carbonio**. Parla con il server solo attraverso le API SOAP ufficiali e
punta a sostituire la console web di amministrazione, aggiungendo gli strumenti furbi e
spesso richiesti che la console non ha: chi ha accesso a cosa, confronti affiancati,
modifiche in blocco da un modello, un "Doctor" che trova i problemi dimenticati, andamenti
e previsione delle quote.

Funziona con qualsiasi installazione di Carbonio: nulla del tuo ambiente è scritto nel
codice, tutto arriva dai profili di connessione che crei.

> [!NOTE]
> **Stato: v1.0.0 — milestone M17 completata** (ricerca mentre scrivi, esportazione di
> ogni tabella, liste di distribuzione, risposta automatica / inoltro / deleghe di invio,
> risorse, accesso alle caselle, domini e classi di servizio). Prossimo passo: build per
> Windows, Linux e macOS (M18). Ogni richiesta è scritta
> dalla documentazione ufficiale delle API e provata con risposte simulate; non ancora
> verificata su un server reale. I prossimi passi: [docs/ROADMAP.md](docs/ROADMAP.md).

### Sicuro per progetto

| | |
|---|---|
| 🔒 **Nessun segreto su disco** | Le password stanno solo nel portachiavi del sistema operativo (Gestione credenziali di Windows, Portachiavi di macOS, Secret Service); i token solo in memoria. I profili si esportano **senza segreti**. |
| 👀 **Sola lettura per impostazione predefinita** | La modalità scrittura si attiva per profilo. Ogni modifica a Carbonio — da un pulsante, un menu, una scorciatoia o la palette — è un piano mostrato per intero, con **conferma, simulazione e log di audit locale**. |
| 🕵️ **Accesso delegato registrato** | Aprire o modificare la casella di un altro (condivisioni, firme, esportazione) richiede un profilo amministratore e la modalità scrittura, e ogni accesso finisce nel log di audit. |
| 🛡️ **TLS verificato** | Verifica (predefinita), bundle CA personalizzato oppure non sicuro solo per laboratorio, con un avviso rosso fisso. |
| 🧹 **Log puliti** | Token, password, cookie e intestazioni `Authorization` vengono oscurati in ogni riga di log. |
| 🧩 **Amico degli EDR** | Niente PowerShell, nessun codice generato durante l'esecuzione; una versione "onedir" che non estrae mai nulla in `%TEMP%`. |

### Funzioni

La barra laterale raggruppa le pagine come qui sotto. Le pagine di amministrazione
richiedono un profilo amministratore; una pagina compare solo se è attiva nel profilo.

#### 📈 Monitoraggio

| Pagina | Cosa fa |
|---|---|
| **Salute** | Stato del server, servizi fermi, code di posta di ogni MTA, caselle più piene; aggiornamento manuale o automatico, soglie per profilo. |
| **Storico** | Code, servizi e quote delle caselle registrati nel tempo sul tuo PC, grafici dell'andamento e giorno stimato in cui ogni casella si riempie. |
| **Code di posta** | Mostra, filtra e scorre le code di ogni MTA; blocca, rilascia, rimetti in coda, elimina e flush (modalità scrittura, ogni messaggio elencato nella conferma). |
| **Doctor** | Inoltri verso l'esterno o in ciclo, liste vuote o senza proprietari, account chiusi ancora in liste o con permessi, risposte automatiche dimenticate, account mai usati, password in scadenza, amministratori inattivi, certificato TLS e DNS di posta dei domini (MX, SPF, DMARC, DKIM). Ogni risultato spiegato, esportabile in XLSX/PDF. |
| **Controlli di monitoraggio** | `diamante check health\|services\|queue\|quota\|doctor\|cert\|dns\|forecast\|lockouts\|domain-limits` per Nagios / Icinga / strumenti RMM: una riga con perfdata, codici di uscita 0 OK / 1 WARNING / 2 CRITICAL / 3 UNKNOWN. |

#### 👥 Utenti e gruppi

| Pagina | Cosa fa |
|---|---|
| **Account** | La scheda di un account: crea, modifica, blocca/sblocca, alias, liste di distribuzione, reset password, **risposta automatica** con date, **inoltro** (anche nascosto), **deleghe di invio** ("invia come" / "invia per conto di"), **accesso** alla casella e alle sue cartelle (lettura, modifica, gestione) e una procedura di **offboarding**. Ogni modifica è un piano con l'esito di ogni passo e le note per annullarla. |
| **Onboarding** | Un nuovo dipendente da un **modello**: indirizzo da nome e cognome (es. `{given}.{surname}`), alias, classe di servizio, liste, attributi fissi, firma istituzionale e accesso alle caselle condivise, tutto in un unico piano da confermare. La password è generata, mostrata una sola volta e va cambiata al primo accesso. I modelli sono salvati per profilo e si possono esportare per condividerli con i colleghi. |
| **Accessi e blocchi** | Account **bloccati per accessi falliti** (fino a quando, o blocco già finito) con **sblocco**, accessi falliti registrati, password scadute o in scadenza, account mai usati o senza accessi da N giorni e le **sessioni aperte** (web, IMAP, amministrative) con "chiudi le sessioni web dell'utente". La scheda account mostra le stesse informazioni a parole. |
| **Liste di distribuzione** | La scheda di una lista con membri (incollando molti indirizzi insieme), alias, proprietà, proprietari (mostrati) e tutti gli attributi; crea ed elimina liste. |
| **Risorse** | Sale e attrezzature: regole di prenotazione (accettazione automatica, rifiuto se occupata, riunioni ricorrenti, conflitti ammessi), luogo (capienza, sede, edificio, piano, stanza), contatto e tutti gli attributi; crea ed elimina risorse. |
| **Trova** | Una sola ricerca tra account, liste, alias e risorse; di chi è un indirizzo; indirizzi usati due volte e alias orfani; l'albero di una lista annidata con i cicli e i destinatari effettivi. |
| **Chi ha accesso** | Per un account, una lista o una cartella: ogni permesso (anche sul dominio, con i divieti), cartella condivisa, proprietario e membro; i gruppi si espandono nelle persone, con la catena delle liste annidate. |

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
| **Domini e classi di servizio** | Ogni dominio con stato, account per classe di servizio confrontati con i **limiti di account** (dell'intero dominio e per classe di servizio, segnalati a parole quando sono quasi pieni), classe di servizio predefinita, nomi host virtuali e tutte le impostazioni, più le caselle più piene; ogni classe di servizio con le sue regole e **chi la usa** (account per dominio e, su richiesta, gli account stessi, compresi quelli che la ricevono come predefinita del dominio). Sola lettura. |
| **Operazioni massive** | Rende account, liste, classi di servizio o condivisioni di agenda uguali a un modello scegliendo esattamente cosa (un attributo, un valore, un alias, un membro, una condivisione…), anche tra server diversi; clona un account; modifiche da CSV. Attributi di identità, di sistema e segreti non vengono mai scritti. |
| **Confronta** | Da due a quattro account, classi di servizio, liste o agende affiancati, anche da server diversi (per esempio produzione e test); differenze indicate a parole e con simboli. Le **istantanee** li salvano in locale per vedere più avanti cosa è cambiato. |
| **Report** | Report di audit in XLSX e PDF: account inattivi, amministratori e permessi, cartelle condivise, liste di distribuzione, quota delle caselle. |

#### ✨ Ovunque

- **Panoramica** con lo stato dei server a colpo d'occhio.
- **Ricerca mentre scrivi** (Ctrl+F): account, liste, alias, risorse e domini nella
  directory, accanto agli oggetti recenti.
- **Palette dei comandi** (Ctrl+K), Ctrl+1…9 per saltare a una sezione, preferiti e
  oggetti recenti per profilo.
- **Tasto destro su ogni tabella**: copia, esporta in Excel o CSV esattamente come la vedi,
  più le azioni della pagina. Le celle esportate sono sempre testo, mai formule.
- Italiano (predefinito) o inglese; tema chiaro, scuro, alto contrasto o come il sistema
  (contrasto verificato WCAG AA); lo stato è sempre icona **e** parole; ogni comando si
  raggiunge da tastiera.

### Scaricare (Windows)

Ogni [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contiene:

| File | Cos'è |
|---|---|
| `Diamante-<versione>-windows.exe` | L'interfaccia grafica (file singolo). |
| `diamante-cli-<versione>-windows.exe` | La riga di comando (file singolo), stessi comandi di `diamante`. |
| `Diamante-<versione>-windows-onedir.zip` | Entrambi in una cartella. Gli eseguibili a file singolo si estraggono in `%TEMP%` a ogni avvio; questa versione no, quindi preferiscila dove un EDR/antivirus è severo. |
| `SHA256SUMS.txt` | Verifica i download con `Get-FileHash <file>`. |

Gli eseguibili non sono firmati (scelta voluta): SmartScreen può chiedere conferma
("Ulteriori informazioni" → "Esegui comunque"); verifica il download con `SHA256SUMS.txt`. Per l'uso
portable crea un file vuoto `portable.flag` accanto all'eseguibile: i dati vanno in
`diamante-data\` accanto a esso.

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

I comandi sono gli stessi descritti nella [sezione inglese](#command-line), con esempi per
ogni gruppo: `profile`, `check`, `report`, `queue`, `account`, `signature`, `mailbox`,
`watch`, `compare`, `snapshot`, `access`, `find`, `doctor`, `history`, `bulk`, `calendar`.
Le modifiche partono solo con la modalità scrittura attiva nel profilo (`--dry-run`
funziona sempre e non invia nulla), chiedono conferma salvo `--yes` e vengono registrate
in `audit.jsonl` nella cartella di configurazione. I report contengono dati personali:
conservali secondo la vostra policy privacy e non metterli mai nel repository. Liste di
distribuzione, risorse e accesso alle caselle si gestiscono dall'interfaccia grafica.

---

<p align="center">
  License: <a href="LICENSE">MIT</a> — Copyright (c) 2026 Diamante contributors.<br>
  Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of Zextras s.r.l.
</p>
