<p align="center"><img src="diamante/assets/diamante.png" width="96" alt="Diamante icon"></p>

# Diamante

*Management & health-check suite for Carbonio*

Diamante is an open-source desktop (GUI) and command-line suite to manage and check
Carbonio mail servers through their official SOAP API. It works with any Carbonio
installation: nothing about your environment is hardcoded, everything comes from
connection profiles you create.

> **Status: early development (v0.17.0, milestone M16).** Foundation (profiles, secure
> credential storage, authentication, Qt GUI, CLI) plus the read-only **Health** (dashboard and
> monitoring checks), **Reports** (audit reports to XLSX/PDF), **Mail queue**, **Accounts** (lifecycle and
> offboarding), **Distribution lists**, **Signatures**, **Mailbox** (browse and export), **Watcher**, **Compare**, **Calendars**, **Who has access**, **Find**, **Doctor**, **History** and **Bulk** modules. More modules arrive milestone by milestone — see
> [docs/ROADMAP.md](docs/ROADMAP.md).

[Italiano](#italiano) below.

## Features

- Connection profiles (user or admin login), import/export as JSON **without secrets**.
- Passwords stored only in the OS keyring (Windows Credential Manager, macOS Keychain,
  Secret Service); auth tokens kept in memory only.
- SOAP client with automatic token refresh, typed SOAP faults, retries for read-only calls,
  secret redaction in every log line.
- TLS: verify (default), custom CA bundle, or insecure (lab only, with a permanent red badge).
- Read-only by default; write mode is an explicit per-profile switch (used from M3 on, always
  with confirmation, dry run and a local audit log).
- GUI in Italian or English, light / dark / high-contrast themes, first-run wizard.
- **Health dashboard** (admin profiles): server health, stopped services, mail queues of
  every MTA, fullest mailboxes; manual or automatic refresh, thresholds per profile.
- **Monitoring checks** for Nagios/Icinga/RMM tools: `diamante check health|services|queue|quota|doctor|cert|dns|forecast`,
  one-line output with perfdata, exit codes 0 OK / 1 WARNING / 2 CRITICAL / 3 UNKNOWN.
- **Mail queue**: browse, filter and page the queues of every MTA; hold, release, requeue,
  delete and flush only in write mode, after a confirmation listing every message, with
  dry run and a local audit log.
- **Accounts**: look up, create, modify, lock/unlock, aliases, distribution lists, password
  reset, automatic reply with dates, forwarding (also hidden), "send as" / "send on behalf
  of" rights and an **offboarding wizard** (lock, hide from the GAL, forwarding, automatic
  reply, removal from lists and aliases). Every change is a plan shown in full, with dry run,
  confirmation, write mode, per-step results and rollback notes.
- **Distribution lists**: a list card with members (paste many addresses at once to add
  or remove them), aliases, properties, owners (shown only) and every attribute; create
  and delete lists. Same plan flow as accounts: confirmation of every step, dry run,
  write mode, audit log.
- **Institutional signatures**: HTML/text templates filled from directory attributes
  (`{{displayName}}`, `{{title}}`, `{{telephoneNumber}}`…), read-only preview per account,
  then a per-mailbox diff and push through audited delegated access (write mode), never
  overwriting a user's signature unless asked.
- **Mailbox browser and export**: folders, search, preview (never marks as read); export
  each message as the original EML, a PDF summary and its attachments, with the content of
  signed `.p7m` files extracted (signature not verified). Another user's mailbox opens
  only through audited delegated access (admin profile, write mode).
- **Real-time watcher**: watches a mailbox folder (WaitSet) and runs built-in rules on new
  mail: CSV log, export, Italian certified mail (PEC) receipt register. Checkpointed, so
  no message is processed twice, also after a restart; `--once` for scheduled runs.
- **Compare** (admin profiles, read-only): two to four accounts, classes of service or
  distribution lists side by side, also from different servers (e.g. production and test):
  attributes (effective or set on the account), COS, aliases, list memberships, members and
  owners. Differences are marked in words and symbols; identity and date attributes are
  hidden unless asked for; secret attributes are only reported as same/different. Filter,
  copy and export to XLSX/PDF; `diamante compare` exits 1 when something differs.
  Calendars too: which calendars each account shares and with what rights, and the events
  of several calendars in a date range (missing, extra or moved meetings; other people's
  calendars only through audited delegated access, admin profile, write mode).
- **Snapshots**: save accounts, classes of service, lists or calendar permissions locally
  (JSON, no secrets) and later see what changed since then (`diamante snapshot diff`,
  exit 1 when something changed; also from the Compare tab).
- **Who has access** (admin profiles, read-only): for an account, a distribution list or
  a folder, every grant (also on the domain, denials marked), shared folder, owner and
  member; groups can be expanded into people, showing the chain of nested lists.
- **Find** (admin profiles, read-only): one search over accounts, lists, aliases and
  resources; whose an address is; addresses used twice and aliases pointing nowhere; the
  tree of a nested distribution list with cycles and its actual recipients.
- **Doctor** (read-only): forwarding outside or in loops, empty or ownerless lists,
  closed accounts still in lists or still holding rights and shares, forgotten
  auto-replies, never-used accounts, expiring passwords, inactive administrators, the
  server's TLS certificate, and the mail DNS of the domains (MX, SPF, DMARC, DKIM); each
  finding explained, exportable to XLSX/PDF.
- **History** (admin profiles): queues, services and mailbox quotas recorded over time on
  your computer, trend charts, and the estimated day each mailbox reaches its quota.
- **Bulk** (admin profiles, write mode): make one or more accounts, lists, classes of
  service or calendar-share sets like a model, choosing exactly what (a whole attribute,
  one value, an alias, a list, a member, a share or every difference of a section), also
  across servers; clone an account (COS, lists, attributes); bulk changes from a CSV with
  one row per account. Identity, system and secret attributes are never written; every
  change is a plan with confirmation, dry run and audit log.
- **Calendars** (read-only): free/busy of several people side by side, one row per person
  and one character per step (legend in words), and the slots in which everybody is free
  (working hours, weekends, tentative events and shortest slot configurable).
- **Audit reports** (admin profiles, read-only) to XLSX and PDF: inactive accounts,
  administrators and grants, shared folders, distribution lists, mailbox quota.

## Requirements

- Python 3.12 or newer (Windows is the primary target; Linux/macOS run from source).
- A Carbonio account; admin features need an admin account and the admin port reachable.

## Download (Windows)

Every [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contains:

- `Diamante-<version>-windows.exe`: the graphical interface (single file);
- `diamante-cli-<version>-windows.exe`: the command line (single file), same commands as
  `diamante` below;
- `Diamante-<version>-windows-onedir.zip`: both, in one folder. Single-file executables
  unpack themselves to `%TEMP%` at every start; the folder version does not, so prefer it
  where an EDR/antivirus is strict;
- `SHA256SUMS.txt`: check the download with `Get-FileHash <file>`.

The executables are not code-signed yet: Windows SmartScreen may ask for confirmation.
For portable use, create an empty `portable.flag` next to the executable.

## Install from source

```
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
```

## Usage

GUI:

```
diamante-gui
```

On first run a wizard creates a profile, tests the connection and saves it.

The interface (Qt) groups the sections in the sidebar (Monitoring, Users and groups,
Mailboxes and calendars, Administration). The Overview shows the state of the servers
at a glance; Ctrl+F searches (with an admin profile, the directory too, as you type:
accounts, lists, aliases, resources, domains), Ctrl+K opens the command palette, Ctrl+1…9 jump to a
section; every list has a right-click menu (copy, export to Excel or CSV exactly as
shown, plus the actions of the page);
favourites and recently used objects are kept per profile. Themes: light, dark, high
contrast or follow the system. Every change to Carbonio asks for confirmation, whatever
started it.

![Overview](docs/screenshots/overview.png)
![Account card](docs/screenshots/account.png)

More: [find](docs/screenshots/find.png), [Doctor](docs/screenshots/doctor.png),
[calendars](docs/screenshots/calendar.png). Screenshots use example data only.

CLI:

```
diamante profile add            # asks for name, host, account, ports, password
diamante profile list
diamante profile test NAME      # authenticate + read the server version
diamante profile export FILE    # share profiles without passwords
diamante profile import FILE
```

Monitoring (admin profile; thresholds from the profile unless `--warn/--crit` are given):

```
diamante check health   --profile NAME          # CheckHealth
diamante check services --profile NAME          # stopped services (default 1/1)
diamante check queue    --profile NAME          # messages per MTA (default 100/500)
diamante check quota    --profile NAME --warn 80 --crit 90   # % of mailbox quota
diamante check quota    --profile NAME --json   # machine-readable
```

Example output:

```
QUOTA WARNING - 2 account(s) >= 85% (max 91.3% user@example.org) | over_warn=2;; over_crit=0;; max_pct=91.3%;85;95
```

Any error (unreachable server, wrong password, missing rights, missing profile) gives
`UNKNOWN` and exit code 3. Passwords live in the keyring of the OS user that stored them:
run `diamante profile set-password NAME` as the same user your monitoring agent runs as.

Audit reports (admin profile; files go to `--output`, the profile's report folder, or
`Documents/Diamante reports`):

```
diamante report inactive --profile NAME --days 180            # no login for 180 days
diamante report grants   --profile NAME --include-mailboxes   # slow: one request per mailbox
diamante report shares   --profile NAME --domain example.org
diamante report dl       --profile NAME --format xlsx
diamante report quota    --profile NAME --output ./reports
```

Reports contain personal data (names, addresses, activity): store and share them according
to your privacy policy, and never commit them.

Mail queue (admin profile):

```
diamante queue list  --profile NAME                       # messages per queue and MTA
diamante queue show  --profile NAME --server MTA --queue deferred --filter todomain=example.org
diamante queue action hold --profile NAME --server MTA --queue deferred --id ID --dry-run
diamante queue action delete --profile NAME --server MTA --queue deferred --id ID1 --id ID2
diamante queue flush --profile NAME --server MTA          # postqueue -f
```

Actions refuse to run unless write mode is enabled in the profile (`--dry-run` always
works and sends nothing), ask for confirmation unless `--yes` is given, and are written to
`audit.jsonl` in the config folder.

Accounts (admin profile; changes need write mode, `--dry-run` always works):

```
diamante account show  user@example.org --profile NAME
diamante account lock  user@example.org --profile NAME --dry-run
diamante account alias user@example.org --profile NAME --add u2@example.org
diamante account lists user@example.org --profile NAME --remove staff@example.org
diamante account password user@example.org --profile NAME --generate
diamante account offboard user@example.org --profile NAME     --forward-to manager@example.org --auto-reply "I have left the company." --dry-run
```

Signatures (admin profile; `push` opens delegated access to each mailbox, so it needs write
mode even with `--dry-run`, which reads the mailboxes and shows the diff without changing
anything):

```
diamante signature placeholders
diamante signature preview --profile NAME --html sig.html --text sig.txt --domain example.org --out preview
diamante signature push --profile NAME --name Institutional --html sig.html --domain example.org --set-default --dry-run
```

Mailbox (user profile: own mailbox; admin profile: `--account` through delegated access,
write mode and confirmation; every open and export goes to the audit log):

```
diamante mailbox folders --profile NAME --account user@example.org
diamante mailbox search  --profile NAME --account user@example.org --folder /Inbox --query "has:attachment"
diamante mailbox export  --profile NAME --account user@example.org --folder /Inbox --query "from:pec@example.org" --out exports
```

Watcher (same access rules as the mailbox; Ctrl+C stops it):

```
diamante watch rules
diamante watch run    --profile NAME --account pec@example.org --folder /Inbox --rule pec --rule export --out watch-output
diamante watch run    --profile NAME --account pec@example.org --rule log --out watch-output --once
diamante watch status --profile NAME --account pec@example.org
```

Compare (read-only; exit code 0 = identical, 1 = differences, 2 = error):

```
diamante compare account alice@example.org bob@example.org --profile NAME
diamante compare account alice@example.org bob@example.org --profile NAME --set-only --all
diamante compare account alice@example.org --profile prod --other-profile test
diamante compare cos default vip --profile NAME --json
diamante compare dl staff@example.org team@example.org --profile NAME --export reports --format xlsx,pdf
diamante compare calendar alice@example.org bob@example.org --profile NAME
diamante compare events alice@example.org bob@example.org --profile NAME --from 2026-12-01 --to 2027-01-01
```

Who has access and snapshots (read-only on the server):

```
diamante access account alice@example.org --profile NAME --expand
diamante access dl staff@example.org --profile NAME --no-members
diamante access folder alice@example.org /Calendar --profile NAME
diamante snapshot save account alice@example.org bob@example.org --profile NAME
diamante snapshot list --profile NAME
diamante snapshot diff account alice@example.org --profile NAME
```

Find (read-only; `owner`, `conflicts` and `tree` exit 1 when they find a problem):

```
diamante find text alice --profile NAME --kind account --kind alias
diamante find owner info@example.org --profile NAME
diamante find conflicts --profile NAME --domain example.org
diamante find tree staff@example.org --profile NAME --recipients
```

Doctor (read-only; `doctor run` exits 1 when it finds a warning or a critical problem):

```
diamante doctor run --profile NAME --problems --explain
diamante doctor run --profile NAME --section dns --domain example.org --dkim-selector sel1
diamante doctor run --profile NAME --export reports --format xlsx,pdf
diamante doctor selectors sel1 example.org:sel2 --profile NAME   # saved in the profile
diamante check doctor --profile NAME
diamante check cert   --profile NAME --warn 30 --crit 7          # days left
diamante check dns    --profile NAME --domain example.org
```

DKIM keys can only be found with their selector (it is not discoverable from DNS):
give the selectors your server signs with. DNS questions go to the resolver configured
on this computer.

History (the server is only read; readings stay in a local file per profile):

```
diamante history record   --profile NAME          # schedule it, e.g. every 30 minutes
diamante history show     queue mta.example.org --profile NAME --days 7
diamante history forecast --profile NAME --within 60
diamante check forecast   --profile NAME --warn 30 --crit 7   # days before a mailbox is full
```

On Windows, schedule `diamante-cli.exe history record --profile NAME --quiet` with Task
Scheduler, as the user who owns the profile (the password is read from that user's
keyring).

Bulk changes (write mode in the receiving profile; `--dry-run` sends nothing):

```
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

Calendars (read-only; exit code 0 = at least one common free slot, 1 = none):

```
diamante calendar freebusy alice@example.org bob@example.org --profile NAME --from 2026-12-07 --days 5 --start 09:00 --end 18:00 --min 60
```

Configuration lives in the user config folder (`%LOCALAPPDATA%\Diamante` on Windows).
Portable mode: put an empty `portable.flag` file next to the executable and data goes to
`diamante-data\` beside it.

## Development

```
ruff check .
ruff format --check .
pytest
```

Build the Windows executables (output in `dist/`):

```
pip install -e .[build]
python tools/build.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

---

## Italiano

*Suite di gestione e controllo dello stato per Carbonio.*

Diamante è una suite open source, con interfaccia grafica e riga di comando, per gestire e
controllare i server di posta Carbonio tramite le API SOAP ufficiali. Funziona con qualsiasi
installazione: nulla del tuo ambiente è scritto nel codice, tutto arriva dai profili di
connessione che crei.

**Stato: sviluppo iniziale (v0.13.0, milestone M12).** Sono pronti profili, salvataggio sicuro
delle credenziali, autenticazione, interfaccia grafica, CLI e il modulo **Salute** (sola lettura):
cruscotto con stato del server, servizi fermi, code di posta e caselle più piene, più i controlli
`diamante check ...` per gli strumenti di monitoraggio (codici di uscita 0/1/2/3), e il modulo
**Report** (sola lettura, XLSX/PDF): account inattivi, amministratori e permessi, cartelle
condivise, liste di distribuzione, quota delle caselle (`diamante report ...` o scheda Report).
I report contengono dati personali: conservali secondo la vostra policy privacy.
Il modulo **Code di posta** mostra e filtra le code degli MTA; blocca, rilascia, rimetti in
coda, elimina e flush funzionano solo con la modalità scrittura del profilo, dopo una conferma
che elenca ogni messaggio, con simulazione e registrazione nel log di audit
(`diamante queue ...` o scheda Code di posta).
Il modulo **Account** permette di cercare, creare e modificare account, bloccarli, gestire
alias, liste di distribuzione e reset password, la risposta automatica con date, l'inoltro
(anche nascosto) e le deleghe "invia come" / "invia per conto di", e offre una procedura di **offboarding**
(blocco, rubrica, inoltro, risposta automatica, rimozione da liste e alias): ogni modifica è
un piano mostrato per intero, con simulazione, conferma e note per annullarla
(`diamante account ...` o scheda Account).
Il modulo **Liste di distribuzione** apre la scheda di una lista: membri (incollando molti
indirizzi insieme per aggiungerli o toglierli), alias, proprietà, proprietari (solo
mostrati) e tutti gli attributi; crea ed elimina liste. Ogni modifica è un piano confermato
passo per passo, con simulazione, modalità scrittura e log di audit.
Il modulo **Firme** genera firme istituzionali da un modello HTML e/o testo con segnaposto
presi dagli attributi dell'account (`{{displayName}}`, `{{title}}`…): l'anteprima legge solo
la directory; il controllo delle caselle e l'invio usano l'accesso delegato (modalità
scrittura, conferma, una voce di audit per casella) e non sovrascrivono la firma di un
utente senza una scelta esplicita (`diamante signature ...` o scheda Firme).
Il modulo **Casella** sfoglia le cartelle, cerca e mostra i messaggi (senza mai segnarli
come letti) e li esporta: EML originale, PDF riassuntivo e allegati, con il contenuto dei
file firmati `.p7m` estratto (la firma non viene verificata). La casella di un altro utente
si apre solo con accesso delegato registrato (profilo admin, modalità scrittura)
(`diamante mailbox ...` o scheda Casella).
Il modulo **Sorveglianza** controlla in tempo reale una cartella (WaitSet) ed esegue regole
sui nuovi messaggi: registro CSV, esportazione, registro delle ricevute PEC (con
`daticert.xml` e `postacert.eml`). Un checkpoint garantisce che nessun messaggio venga
elaborato due volte, anche dopo un riavvio; `--once` per le esecuzioni pianificate
(`diamante watch ...` o scheda Sorveglianza).
Il modulo **Confronta** (sola lettura) mette affiancati da due a quattro account, classi di
servizio o liste di distribuzione, anche presi da server diversi (per esempio produzione e
test): attributi (effettivi o solo quelli impostati sull'account), COS, alias, liste di cui
fanno parte, membri e proprietari. Le differenze sono indicate a parole e con simboli, non
solo con il colore; attributi di identità e date sono nascosti salvo richiesta; degli
attributi segreti si dice solo se sono uguali o diversi. Filtro, copia ed esportazione in
XLSX/PDF (`diamante compare ...` o scheda Confronta; codice di uscita 1 se ci sono differenze).
Confronta anche le agende: quali calendari condivide ogni account, con chi e con quali
permessi, e gli eventi di più agende in un periodo (riunioni mancanti, in più o spostate;
le agende di altri solo con accesso delegato registrato, profilo admin, modalità scrittura).
Il modulo **Agende** (sola lettura) mostra il libero/occupato di più persone affiancato, una
riga per persona e un carattere per intervallo (con legenda a parole), e gli orari in cui
sono tutti liberi; orario di lavoro, fine settimana, impegni provvisori e durata minima si
impostano (`diamante calendar freebusy ...` o scheda Agende).
Le **istantanee** salvano in locale account, COS, liste o permessi delle agende (JSON,
senza segreti) per vedere più avanti cosa è cambiato (`diamante snapshot ...` o pulsanti
della scheda Confronta). Il modulo **Chi ha accesso** (sola lettura) mostra, per un
account, una lista o una cartella, ogni permesso (anche sul dominio, con i divieti
indicati), cartella condivisa, proprietario e membro; i gruppi si possono espandere nelle
singole persone, con la catena delle liste annidate (`diamante access ...` o scheda Chi ha
accesso). Il modulo **Trova** (sola lettura) cerca in un colpo solo tra account, liste,
alias e risorse, dice di chi è un indirizzo, segnala indirizzi usati due volte e alias
orfani e mostra l'albero di una lista annidata con i cicli e i destinatari effettivi
(`diamante find ...` o scheda Trova). Il **Doctor** (sola lettura) segnala inoltri verso
l'esterno o in ciclo, liste vuote o senza proprietari, account chiusi ancora in liste o con
permessi e condivisioni, risposte automatiche dimenticate, account mai usati, password in
scadenza, amministratori inattivi, il certificato TLS del server e il DNS di posta dei
domini (MX, SPF, DMARC, DKIM con i selettori che indichi); ogni risultato ha la sua
spiegazione ed è esportabile in XLSX/PDF (`diamante doctor ...`, `diamante check
doctor|cert|dns` o scheda Doctor). Lo **Storico** registra nel tempo, sul tuo PC, code,
servizi e quote delle caselle, mostra i grafici dell'andamento e stima il giorno in cui
ogni casella raggiungerà la quota (`diamante history ...` da pianificare, ad esempio con
l'Utilità di pianificazione di Windows, `diamante check forecast` o scheda Storico).
Le **Operazioni massive** (profilo amministratore, modalità scrittura) rendono uno o più
account, liste, classi di servizio o condivisioni di agenda uguali a un modello scegliendo
esattamente cosa (un attributo intero, un solo valore, un alias, una lista, un membro, una
condivisione o tutte le differenze di una sezione), anche tra server diversi; clonano un
account (COS, liste, attributi) e applicano modifiche da un CSV con una riga per account
(cella vuota = invariato, `(empty)` = rimuove). Attributi di identità, di sistema e
segreti non vengono mai scritti; ogni modifica è un piano con conferma, simulazione e log
di audit (`diamante bulk ...` o scheda Operazioni massive).
Ogni [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contiene
`Diamante-<versione>-windows.exe` (interfaccia grafica), `diamante-cli-<versione>-windows.exe`
(riga di comando) e uno zip "onedir" con entrambi in una cartella, da preferire dove un
EDR/antivirus è severo (non estrae nulla in `%TEMP%` all'avvio); `SHA256SUMS.txt` per
verificare i download. Gli eseguibili non sono ancora firmati: SmartScreen può chiedere
conferma. Per l'uso portable crea un file vuoto `portable.flag` accanto all'eseguibile.
Gli altri moduli arrivano per milestone: vedi [docs/ROADMAP.md](docs/ROADMAP.md).

- Le password stanno solo nel portachiavi del sistema operativo; i token solo in memoria.
- I profili si esportano e importano in JSON **senza segreti**.
- Verifica TLS attiva per impostazione predefinita; la modalità non sicura mostra un avviso rosso.
- Sola lettura per impostazione predefinita: la modalità scrittura va attivata per profilo e
  ogni modifica chiederà conferma, offrirà la simulazione e verrà registrata nel log di audit.
- Interfaccia in italiano (predefinito) o inglese; temi chiaro, scuro e alto contrasto.

Avvio: `diamante-gui` (interfaccia grafica) oppure `diamante --help` (riga di comando).
L'interfaccia (Qt) raggruppa le sezioni nella barra laterale (Monitoraggio, Utenti e
gruppi, Caselle e calendari, Amministrazione). La Panoramica mostra a colpo d'occhio lo
stato dei server; Ctrl+F cerca (con un profilo amministratore anche nella directory,
mentre scrivi: account, liste, alias, risorse, domini), Ctrl+K apre la palette dei comandi, Ctrl+1…9 salta a
una sezione; ogni elenco ha il menu del tasto destro (copia, esporta in Excel o CSV
esattamente come lo vedi, più le azioni della pagina); preferiti e oggetti recenti sono
salvati per profilo. Temi chiaro, scuro, alto contrasto o come il sistema. Ogni modifica
a Carbonio chiede conferma, da qualunque punto parta.

---

License: [MIT](LICENSE) — Copyright (c) 2026 Diamante contributors.

Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of Zextras s.r.l.
