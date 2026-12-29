<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.it.svg">
    <img src="docs/assets/banner-light.it.svg" width="100%" alt="Diamante: applicazione desktop e riga di comando per chi amministra la posta">
  </picture>
</p>

<h1 align="center">Diamante</h1>

<p align="center"><em>Suite di gestione e controllo dello stato per Carbonio</em></p>

<p align="center"><a href="README.md">English</a> · <b>Italiano</b></p>

<p align="center">
  <a href="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml"><img src="https://github.com/KonjikiNoYami1991/Diamante/actions/workflows/ci.yml/badge.svg" alt="Stato della CI"></a>
  <a href="https://github.com/KonjikiNoYami1991/Diamante/releases"><img src="https://img.shields.io/github/v/release/KonjikiNoYami1991/Diamante?include_prereleases&amp;label=release" alt="Ultima release"></a>
  <img src="https://img.shields.io/badge/python-3.12%20%E2%86%92%203.15-1a5fb4" alt="Python dalla 3.12 alla 3.15">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-1a5fb4" alt="Windows, Linux, macOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a5fb4" alt="Licenza MIT"></a>
</p>

<p align="center">
  <a href="#scaricare"><b>Scaricare</b></a> ·
  <a href="#funzioni">Funzioni</a> ·
  <a href="#schermate">Schermate</a> ·
  <a href="#primi-passi">Primi passi</a> ·
  <a href="#riga-di-comando">Riga di comando</a> ·
  <a href="#versioni-di-carbonio-e-limiti-noti">Limiti noti</a> ·
  <a href="#guide">Guide</a>
</p>

Diamante è un'**applicazione desktop e a riga di comando, open source, per chi amministra
server di posta Carbonio**. Punta a sostituire la console web di amministrazione e aggiunge gli
strumenti che la console non ha: chi ha accesso a cosa, confronti affiancati, modifiche in blocco
da un modello, un "Doctor" che trova i problemi dimenticati, andamenti e previsioni delle quote.

<p align="center">
  <img src="docs/screenshots/it/overview.png" width="85%" alt="Panoramica: stato dei server a colpo d'occhio e azioni più usate">
</p>

| 🖥️ Un vero programma desktop | 🎛️ Ogni impostazione al suo posto | 🔎 Le risposte che la console non dà | 🤖 Pronto per il monitoraggio |
|---|---|---|---|
| Windows, Linux e macOS; italiano e inglese; tema chiaro, scuro e ad alto contrasto. | 583 impostazioni per gli account, 223 per i domini, 730 per server e configurazione globale, in parole. | Chi può aprire questa casella? Chi inoltra la posta a chi? Quando sarà piena? | `diamante check …` con i codici di uscita che Nagios, Icinga e gli strumenti RMM si aspettano. |

> [!WARNING]
> **Nessuna modifica è mai stata provata su un server Carbonio reale**, e solo poche letture lo
> sono state. Ogni richiesta segue la [documentazione ufficiale](docs/SOURCES.it.md) ed è provata
> con risposte simulate. Comincia con la modalità scrittura spenta, usa la simulazione, poi prova su
> un account di test. Vedi i [limiti noti](#versioni-di-carbonio-e-limiti-noti).

> [!NOTE]
> Questa pagina descrive la **v1.5.0**. Le novità sono nel [changelog](CHANGELOG.it.md).

## Sicuro per progetto

| | |
|---|---|
| 🔒 **Nessun segreto su disco** | Le password stanno solo nel portachiavi del sistema operativo (Gestione credenziali di Windows, Portachiavi di macOS, Secret Service); i token solo in memoria. Un profilo può anche **non salvare** la password: viene chiesta una volta e tenuta in memoria finché Diamante resta aperto (nei controlli di monitoraggio senza terminale il risultato è UNKNOWN). I profili si esportano **senza segreti**. |
| 👀 **Sola lettura per impostazione predefinita** | La modalità scrittura si attiva per profilo. Ogni modifica a Carbonio — da un pulsante, un menu, una scorciatoia o la palette — è un piano mostrato per intero, con **conferma, simulazione e log di audit locale**. |
| 🕵️ **Accesso delegato registrato** | Aprire o modificare la casella di un altro (condivisioni, firme, esportazione) richiede un profilo amministratore e la modalità scrittura, e ogni accesso finisce nel log di audit. |
| 🛡️ **TLS verificato** | Verifica (predefinita), bundle CA personalizzato oppure non sicuro solo per laboratorio, con un avviso rosso fisso. |
| 🧹 **Log puliti** | Token, password, cookie e intestazioni `Authorization` vengono oscurati in ogni riga di log. |
| 🧩 **Amico degli EDR** | Niente PowerShell, nessun codice generato durante l'esecuzione; una versione "onedir" che non estrae mai nulla in `%TEMP%`. |

## Funzioni

Le pagine sono raccolte in sezioni, come nella barra a sinistra della finestra. Quelle di
amministrazione richiedono un profilo amministratore, e una pagina compare solo se è attiva nel
profilo: un profilo nuovo parte solo con Salute, le altre si attivano in **Menu → Profili**.

### 📈 Monitoraggio

| Pagina | In breve |
|---|---|
| **Salute** | Stato del server, servizi fermi, code di posta, caselle più piene. |
| **Storico** | Code, servizi e quote nel tempo, con il giorno in cui ogni casella si riempie. |
| **Code di posta** | Scorri e filtra ogni coda; blocca, rilascia, rimetti in coda, elimina, flush. |
| **Doctor** | Trova i problemi dimenticati e li spiega, DNS e certificato compresi. |

<details>
<summary>Altro sul monitoraggio</summary>

- **Salute**: aggiornamento manuale o automatico, soglie per profilo. Dove il server non indica limiti di
  quota, mostra le caselle più grandi per spazio usato.
- **Storico**: registrato solo sul tuo computer, con grafici dell'andamento e previsioni.
- **Code di posta**: ogni messaggio toccato da un'azione è elencato nella conferma.
- **Doctor**: inoltri verso l'esterno o in ciclo, liste vuote o senza proprietari, account chiusi ancora in
  liste o con permessi, risposte automatiche dimenticate, account mai usati, password in scadenza,
  amministratori inattivi, il certificato TLS, e MX, SPF, DMARC e DKIM dei domini. Indica i server DNS
  interrogati (impostabili per profilo) e avvisa delle copie interne di una zona. I risultati si esportano
  in XLSX e PDF.
- **Controlli da riga di comando**: `health`, `services`, `queue`, `quota`, `doctor`, `cert`, `dns`,
  `forecast`, `lockouts`, `domain-limits`; una riga con perfdata, codici di uscita 0 OK, 1 WARNING,
  2 CRITICAL, 3 UNKNOWN.
</details>

### 👥 Utenti e gruppi

| Pagina | In breve |
|---|---|
| **Account** | Tutto di un account in una scheda, dalla creazione all'offboarding. |
| **Onboarding** | Un nuovo dipendente da un modello, in un solo piano da confermare. |
| **Accessi e blocchi** | Chi è bloccato, in scadenza o inattivo; sblocca e chiudi le sessioni. |
| **Liste di distribuzione** | Membri, alias, proprietà, proprietari; anche liste dinamiche. |
| **Risorse** | Sale e attrezzature con le loro regole di prenotazione. |
| **Trova** | Una sola ricerca tra account, liste, alias e risorse; conflitti di indirizzi. |
| **Chi ha accesso** | Ogni permesso, condivisione, proprietario e membro di account, lista o cartella. |
| **Ricerche inverse** | Da una persona: cosa può aprire, per chi invia, cosa riceve e dove compare. |

<details>
<summary>Altro su utenti e gruppi</summary>

- **Account, lavoro quotidiano**: crea, duplica, modifica, rinomina, elimina (scrivendo l'indirizzo per conferma),
  blocca e sblocca, alias, liste, reset della password, **risposta automatica** con date, **inoltro** (anche
  nascosto), "invia come" e "invia per conto di", accesso alla casella e alle sue cartelle, e una **procedura
  di offboarding**.
- **Account, impostazioni**: **583 impostazioni e criteri** in gruppi (funzioni, preferenze, recapiti, regole di
  password, sessioni, conservazione e dispositivi mobili), ereditati o impostati sull'account.
- **Account, scheda persona**: *Dall'altra parte* mostra cosa la persona può aprire, per chi può inviare, chi le
  inoltra la posta e dove compare; le sessioni aperte su richiesta.
- **Account, casella**: dimensione, ricalcolo di spazio e conteggi, ricostruzione dell'indice di ricerca, e la
  **quota unificata** (sola lettura, Carbonio 26.06+).
- **Onboarding**: indirizzo da nome e cognome (es. `{given}.{surname}`), alias, classe di servizio, liste,
  attributi, firma e caselle condivise. La password è generata, mostrata una volta e cambiata al primo accesso. I
  modelli si possono esportare e condividere.
- **Accessi e blocchi**: fino a quando un account è bloccato, accessi falliti, password scadute o in scadenza,
  account mai usati o fermi da N giorni, sessioni web, IMAP e amministrative aperte.
- **Liste di distribuzione**: incolla molti indirizzi insieme; crea, duplica, rinomina ed elimina; liste dinamiche con la
  regola dei membri (una ricerca LDAP).
- **Risorse**: accettazione automatica, rifiuto se occupata, riunioni ricorrenti, conflitti ammessi, capienza, luogo
  e contatto; crea, duplica, rinomina ed elimina.
- **Trova**: di chi è un indirizzo, indirizzi usati due volte, alias orfani, l'albero di una lista annidata con i
  cicli e i destinatari effettivi.
- **Chi ha accesso**: anche i permessi sul dominio e i divieti, con i gruppi espansi nelle persone e la catena delle
  liste annidate.
- **Ricerche inverse**: le cartelle condivise si trovano chiedendo a ogni casella del dominio, con avanzamento e
  Stop.
</details>

### 📬 Caselle e calendari

| Pagina | In breve |
|---|---|
| **Casella** | Cartelle, ricerca e anteprima; esportazione di messaggi e allegati. |
| **Agende** | Libero/occupato di più persone affiancato, e gli orari liberi per tutti. |
| **Firme** | Firme istituzionali riempite dalla directory, con anteprima e invio. |
| **Sorveglianza** | Regole in tempo reale sulla posta che arriva in una cartella. |

<details>
<summary>Altro su caselle e calendari</summary>

- **Casella**: non segna mai come letto; esporta l'EML originale, un PDF riassuntivo e gli allegati, con il contenuto
  dei file firmati `.p7m` estratto.
- **Firme**: HTML e testo con segnaposto (`{{displayName}}`, `{{title}}`…), differenze per casella; la firma di un
  utente non viene mai sovrascritta se non lo chiedi.
- **Sorveglianza**: registro CSV, esportazione, registro delle ricevute PEC; nessun messaggio elaborato due volte.
</details>

### 🛠️ Amministrazione

| Pagina | In breve |
|---|---|
| **Domini e classi di servizio** | Ogni impostazione, limiti e posti, certificati, rubrica. |
| **Server e configurazione** | Configurazione globale, ogni server, volumi di archiviazione. |
| **Amministratori** | Chi amministra cosa; dai o togli l'amministrazione globale. |
| **Operazioni massive** | Rendi molti oggetti uguali a un modello, o modificali da un CSV. |
| **Confronta** | Da due a quattro oggetti affiancati (account, liste, risorse, domini, classi di servizio…), anche tra server e nel tempo; si parte da qualunque scheda o elenco con **Confronta…**. |
| **Report** | Report di audit in XLSX e PDF. |

<details>
<summary>Altro sull'amministrazione</summary>

- **Domini**: crea, duplica (solo le impostazioni) ed elimina; **223 impostazioni** (autenticazione LDAP o Active Directory, rubrica globale, creazione
  automatica degli account, disclaimer, aspetto delle interfacce web…); account confrontati con i **limiti di account**;
  **posti per taglia**, che i fornitori vendono spesso come licenze; le caselle più piene.
- **Domini, verifiche e rubrica**: prova l'autenticazione LDAP o Active Directory e la rubrica esterna, gestisci gli
  account di sincronizzazione della rubrica (GAL), leggi il certificato, caricane uno da file PEM (verificati prima dal
  server) o rimuovilo.
- **Classi di servizio**: crea, copia, rinomina ed elimina; tutto ciò che una classe dà ai suoi account, e **chi la
  usa**.
- **Le eliminazioni** chiedono di scrivere il nome e sono rifiutate se l'oggetto è in uso.
- **Server e configurazione**: 730 impostazioni (MTA e relay, antispam, antivirus, IMAP, POP3, web e porte, sicurezza,
  backup, log…), ognuna con la provenienza del valore e i servizi da riavviare. Segreti, chiavi e certificati non sono
  mai mostrati.
- **Volumi di archiviazione**: elenca, crea, modifica, rendi correnti ed elimina quelli del server di posta collegato.
- **Amministratori**: l'amministrazione globale non viene mai tolta all'account con cui sei collegato, né all'ultimo
  amministratore globale.
- **Operazioni massive**: account, liste, classi di servizio e condivisioni di calendari, scegliendo esattamente cosa
  copiare; clona un account. Attributi di identità, di sistema e segreti non vengono mai scritti.
- **Confronta**: differenze a parole e con simboli, impostazioni con la loro etichetta e valori con il loro significato (nomi tecnici su richiesta); le **istantanee** salvate in locale mostrano più avanti cosa è
  cambiato.
- **Report**: account inattivi, amministratori e permessi, cartelle condivise, liste, quota delle caselle.
</details>

### ✨ Ovunque

| | |
|---|---|
| ⌨️ **Veloce** | Una sola casella di ricerca per oggetti, pagine e azioni (Ctrl+F), **Confronta…** e **Duplica…** su ogni scheda e nel menu del clic destro, palette dei comandi (Ctrl+K), Ctrl+1…9 per le sezioni, preferiti e oggetti recenti. |
| 🗂️ **Organizzato** | Un elenco accanto a ogni scheda, il menu *Nuovo* in ogni pagina, valori in parole invece dei nomi degli attributi. |
| 🛟 **Indulgente** | Le modifiche non salvate chiedono prima di perdersi; gli errori dicono cosa fare, a parole. |
| ♿ **Accessibile** | Contrasto verificato WCAG AA, stato sempre con icona e parole, tastiera e lettori di schermo, testo dall'80 % al 200 %. |
| 📤 **Esportabile** | Tasto destro su una tabella per copiarla o salvarla in Excel o CSV, sempre come testo e mai come formule. |
| 🪪 **Sa chi sei** | Riconosce amministratori globali, amministratori delegati e utenti, e mostra solo ciò che possono usare. |

## Schermate

| | |
|:---:|:---:|
| <img src="docs/screenshots/it/account.png" alt="Account: l'elenco a sinistra, la scheda con la maschera a destra"><br>**Account**: elenco e scheda | <img src="docs/screenshots/it/domain-settings.png" alt="Ogni impostazione di un dominio, con il valore e la sua provenienza"><br>**Domini**: ogni impostazione |
| <img src="docs/screenshots/it/servers.png" alt="Configurazione globale e server, un controllo per impostazione"><br>**Server e configurazione** | <img src="docs/screenshots/it/administrators.png" alt="Amministratori con tipo, stato e ultimo accesso"><br>**Amministratori** |
| <img src="docs/screenshots/it/doctor.png" alt="Doctor: risultati per gravità, ognuno spiegato"><br>**Doctor** | <img src="docs/screenshots/it/calendar.png" alt="Libero/occupato di tre persone affiancate"><br>**Agende** |

<p align="center">
  <img src="docs/screenshots/it/compare.png" width="85%" alt="Confronta: due account affiancati, impostazioni a parole, solo le differenze"><br>
  <b>Confronta</b>: due account affiancati, a parole
</p>

<p align="center"><sub>Dati di esempio inventati. L'interfaccia è anche in inglese.</sub></p>

## Scaricare

> [!TIP]
> Su un PC Windows con antivirus o EDR severo scegli lo **zip onedir**: non estrae mai nulla in
> `%TEMP%`.

Ogni [release](https://github.com/KonjikiNoYami1991/Diamante/releases) contiene, per
Windows (x86_64), Linux (x86_64) e macOS (Apple Silicon), l'interfaccia grafica e la riga
di comando:

| File | Cos'è |
|---|---|
| 🪟 `Diamante-<versione>-windows.exe` | Windows: l'interfaccia grafica (file singolo). |
| 🪟 `diamante-cli-<versione>-windows.exe` | Windows: la riga di comando (file singolo), stessi comandi di `diamante`. |
| 🪟 `Diamante-<versione>-windows-onedir.zip` | Windows: entrambi in una cartella. Gli eseguibili a file singolo si estraggono in `%TEMP%` a ogni avvio; questa versione no, quindi preferiscila dove un EDR/antivirus è severo. |
| 🐧 `Diamante-<versione>-linux-x86_64.AppImage` | Linux: un solo file con entrambi (glibc 2.35 o più recente, es. Ubuntu 22.04+, Debian 12+). |
| 🍎 `Diamante-<versione>-macos-arm64.zip` | macOS 14 o successivo su Apple Silicon: `Diamante.app`, con dentro la riga di comando. |
| 🔑 `SHA256SUMS.txt` | Impronte di ogni file: `Get-FileHash <file>` (Windows), `sha256sum -c SHA256SUMS.txt --ignore-missing` (Linux), `shasum -a 256 <file>` (macOS). |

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

## Primi passi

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

## Riga di comando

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

```text
QUOTA WARNING - 2 account >= 85% (massimo 91.3% user@example.org) | over_warn=2;; over_crit=0;; max_pct=91.3%;85;95
```

Qualsiasi errore (server irraggiungibile, password sbagliata, diritti mancanti, profilo assente) dà
`UNKNOWN` e codice di uscita 3. Le password stanno nel portachiavi dell'utente di sistema che le ha
salvate: esegui `diamante profile set-password NAME` con lo stesso utente del tuo agente di
monitoraggio. Senza terminale una password non salvata non si può chiedere: il controllo è `UNKNOWN`.

Il testo dopo lo stato segue la lingua delle impostazioni (italiano in partenza); stati, codici di
uscita, perfdata e nomi in `--json` non cambiano mai. Si sceglie da Menu → Impostazioni oppure, senza
finestra, con `{"language": "en"}` nel `settings.json` dell'utente dell'agente: `%LOCALAPPDATA%\Diamante`
(Windows), `~/.config/Diamante` (Linux), `~/Library/Application Support/Diamante` (macOS), oppure
`diamante-data` in modalità portatile.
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

## Versioni di Carbonio e limiti noti

| | |
|---|---|
| 📘 **Scritto per** | La documentazione delle API SOAP 4.36.3, la tabella degli attributi 5.5.0 e i changelog di Carbonio 26.3, 26.6 e 26.9 (controllati il 29/12/2026). |
| 👁️ **Visto su un server reale** | Carbonio 26.9, solo in lettura: ruolo dell'account, domini e classi di servizio visibili, `GetQuotaUsage`. |
| ⚠️ **Mai provato su un server reale** | Tutto il resto, **comprese tutte le modifiche** e tutte le duplicazioni. Comincia con la modalità scrittura spenta, usa la simulazione, poi prova su un account di test. L'elenco dei controlli è in [docs/REAL_SERVER_CHECKS.it.md](docs/REAL_SERVER_CHECKS.it.md): i risultati sono benvenuti. |
| 🕰️ **Versioni precedenti** | Potrebbero funzionare, ma nessuna è stata provata, quindi non è promessa una versione minima. La quota unificata richiede la 26.6 o successiva. |

### Limiti noti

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
- **Riavvio dei servizi**: alcune modifiche a server e configurazione globale richiedono il riavvio di un servizio:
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

## Sviluppo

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

## Guide

| Guida | A cosa serve |
|---|---|
| 📝 [Novità](CHANGELOG.it.md) | Cosa c'è di nuovo in ogni versione. |
| 🧪 [Controlli su un server reale](docs/REAL_SERVER_CHECKS.it.md) | Comandi in sola lettura per provare Diamante sul tuo Carbonio. |
| 📚 [Fonti ufficiali](docs/SOURCES.it.md) | Ogni richiesta, attributo e standard, con il link alla sua pagina. |
| 🔐 [Sicurezza](SECURITY.it.md) | Come sono protetti i dati, e come segnalare una vulnerabilità. |
| 🤝 [Contribuire](CONTRIBUTING.it.md) | Regole, modo di lavorare e release. |
| 🗺️ [Roadmap](docs/ROADMAP.it.md) | Decisioni e punti aperti (appunti di lavoro). |

---

<p align="center">
  Licenza: <a href="LICENSE">MIT</a> — Copyright (c) 2026 Diamante contributors.<br>
  <sub>Non affiliato a Zextras né approvato da Zextras. Carbonio e Zextras sono marchi di Zextras s.r.l.</sub><br>
  <sub>Not affiliated with or endorsed by Zextras. Carbonio and Zextras are trademarks of Zextras s.r.l.</sub>
</p>
