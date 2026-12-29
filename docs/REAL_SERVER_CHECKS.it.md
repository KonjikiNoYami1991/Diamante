<p align="center"><img src="../diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Controlli su un server Carbonio reale</h1>

<p align="center"><em>Prova Diamante sul tuo Carbonio, solo leggendo</em></p>

<p align="center"><a href="REAL_SERVER_CHECKS.md">English</a> · <b>Italiano</b></p>

<p align="center">
  <a href="../README.it.md">Inizio</a> ·
  <a href="../CHANGELOG.it.md">Novità</a> ·
  <b>Controlli su un server reale</b> ·
  <a href="SOURCES.it.md">Fonti ufficiali</a> ·
  <a href="../SECURITY.it.md">Sicurezza</a> ·
  <a href="../CONTRIBUTING.it.md">Contribuire</a>
</p>

---

Ogni richiesta di Diamante è scritta dalla documentazione ufficiale delle API e provata solo con
risposte simulate. Questo elenco controlla, su un server reale, i punti aperti della
[ROADMAP](ROADMAP.it.md) segnati "→ verificare su un server reale" che si possono
verificare **leggendo**. Tutti i comandi qui sotto sono in sola lettura: su Carbonio non cambia
nulla. Tieni la **modalità scrittura spenta** nel profilo per tutta la prova; Diamante rifiuta
comunque ogni comando che scrive.

`NAME` è il nome del profilo. `user@example.org`, `list@example.org` ed `example.org` stanno per
oggetti reali del tuo server: scegli un utente normale con almeno una lista, un alias e una
cartella condivisa.

## Come riportare i risultati

- Incolla l'output comando per comando (in una issue, o nella sessione con cui stai lavorando).
  Se preferisci, maschera nomi e indirizzi reali (es. `jane.doe@…` → `user1@…`): contano la forma
  e i valori, non le persone. Non mettere mai nel repository output reali, esportazioni o
  schermate con dati reali.
- Se un comando fallisce, rilancialo con `-v` subito dopo `diamante`
  (es. `diamante -v whoami --profile NAME`). Mostra le richieste e le risposte SOAP con token e
  password oscurati, ma con nomi e indirizzi reali: mascherali prima di condividerli.
- Per ogni punto, annota nei "Punti aperti" della ROADMAP cosa è stato trovato e la versione di
  Carbonio su cui è stato trovato.

## 0. Preparazione

Scarica dalla pagina Releases di GitHub la riga di comando della release da controllare e
verificala con `SHA256SUMS.txt` (vedi "Scaricare" nel README):

- Windows: `diamante-cli-<versione>-windows.exe` (SmartScreen può chiedere conferma).
- Linux: l'AppImage con `--cli` come primo argomento
  (`./Diamante-<versione>-linux-x86_64.AppImage --cli`).
- macOS: `Diamante.app/Contents/MacOS/diamante-cli` dallo zip dell'app.

Qui sotto `diamante` sta per quel comando. Per prima cosa:

```
diamante version
```

Deve mostrare la versione della release. Per controllare modifiche non ancora rilasciate, usa
invece i sorgenti: clona il repository e lancia `pip install -e .` in un ambiente virtuale.

I profili salvati da una versione precedente vengono letti così come sono. Altrimenti:

```
diamante profile add --name NAME --host mail.example.org --username admin@example.org
```

## 1. Connessione e ruolo (punto aperto 5)

```
diamante profile test NAME
diamante whoami --profile NAME --json
```

Anche con un account **amministratore delegato** (o uno di prova), in un secondo profilo:

```
diamante whoami --profile NAME-DELEGATED --json
diamante domains list --profile NAME-DELEGATED
diamante -v domains list --profile NAME-DELEGATED
diamante check quota --profile NAME-DELEGATED
```

> [!TIP]
> **Da scoprire.** Il ruolo è giusto? I domini dell'amministratore delegato sono giusti?
> `domains list` mostra solo i suoi domini? Il server filtra già `GetAllDomains` per un
> amministratore delegato (si vede nell'output di `-v`, prima del filtro di Diamante)?
> 
## 2. Controlli di monitoraggio (punti aperti 6, 30)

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

Se `check dns` segnala come mancanti SPF/DMARC che su Internet esistono, il DNS di questo computer
può essere un server aziendale con copie interne delle zone (lo dice un avviso "DNS interno"):
interroga un server DNS pubblico per quella esecuzione, es.
`diamante check dns --profile NAME --dns-server <IP di un resolver pubblico>`, oppure salvalo nel
profilo con `diamante doctor dns-servers <IP> --profile NAME`.

> [!TIP]
> **Da scoprire.** La versione di Carbonio (mostrata da `profile test`; per la quota unificata, punto
> aperto 30, conta se è 26.06, 26.09 o successiva). I servizi segnalati come fermi lo sono davvero
> (punto aperto 6)?
> 
## 3. Directory: domini, classi di servizio, ricerche (punto aperto 31)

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
> **Da scoprire.** I numeri (account per dominio e per classe di servizio, limiti) corrispondono alla
> console di amministrazione di Carbonio?
> 
## 4. Accessi e blocchi (punti aperti 7, 28, 29)

```
diamante logins locked   --profile NAME
diamante logins expiring --profile NAME
diamante logins inactive --profile NAME --days 90
diamante logins sessions --profile NAME --json
```

> [!TIP]
> **Da scoprire.** L'ultimo accesso di qualcuno che conosci è plausibile? Qualcuno che usa la posta
> risulta "mai entrato"? Le date di inizio e di ultimo uso delle sessioni sono giuste (quest'anno, non
> il 1970 o un lontano futuro)?
> 
## 5. Code di posta (punti aperti 9, 10)

```
diamante queue list --profile NAME
```

Se una coda contiene messaggi (di solito `deferred`), con il nome dell'MTA mostrato da `queue list`:

```
diamante queue show --server MTA-NAME --queue deferred --profile NAME --json
diamante queue show --server MTA-NAME --queue deferred --filter todomain=example.net --profile NAME
```

> [!TIP]
> **Da scoprire.** Le date dei messaggi sono giuste? Il filtro restringe l'elenco?
> 
## 6. Ricerche inverse e chi ha accesso (punti aperti 18, 22, 24)

```
diamante reverse all user@example.org --profile NAME --no-shares
diamante reverse access user@example.org --profile NAME
diamante access account user@example.org --profile NAME
diamante access dl list@example.org --profile NAME
diamante access folder user@example.org /Calendar --profile NAME
```

`reverse access` senza `--no-shares` interroga ogni casella del dominio: su domini grandi ci vuole un
po' (Ctrl+C lo ferma; nell'interfaccia grafica, il pulsante Stop delle Ricerche inverse conserva i
risultati parziali).

> [!TIP]
> **Da scoprire.** Trova le condivisioni, i diritti "invia come" / "invia per conto di" e gli inoltri verso
> quella persona che conosci già (anche gli inoltri con più indirizzi)?
> 
## 7. Doctor e report

```
diamante doctor run --profile NAME --problems --explain
diamante report inactive --profile NAME --format xlsx --output FOLDER
diamante report dl --profile NAME --format xlsx --output FOLDER
```

> [!TIP]
> **Da scoprire.** Ci sono falsi allarmi nel Doctor? I report si aprono in Excel? (Tieni i file in locale;
> descrivi cosa non va invece di condividerli.)
> 
### Quota unificata (punto aperto 30, Carbonio 26.06+)

Apri la scheda di un account (pagina Account), poi *Quota unificata*; fai lo stesso su una classe di
servizio e su un dominio. Confronta con *Storage Usage* dell'account nel pannello di amministrazione.

> [!TIP]
> **Da scoprire.** Risponde sulla porta admin, o con quale errore? Se il pannello di amministrazione chiama
> un altro indirizzo (strumenti di sviluppo del browser, Rete, "quota"), scrivi nel profilo la parte
> prima di `/admin/quota` (Indirizzo della Storage Quota API) e riprova. La dimensione "se in byte" è
> quella mostrata dal pannello di amministrazione?
> 
### Funzioni della console che leggono soltanto (nuove nella 1.4.0)

Nell'interfaccia grafica, sempre con la modalità scrittura spenta:

- **Domini e classi di servizio**, un dominio, *Tutte le impostazioni*: i valori corrispondono al
  pannello di amministrazione, e la loro provenienza sembra giusta? Lo stesso su una classe di servizio.
- *Verifiche e rubrica*: leggi il certificato; elenca gli account di sincronizzazione; se il dominio usa
  LDAP o Active Directory, prova l'autenticazione con il tuo utente.
- **Server e configurazione**, *Volumi di archiviazione*: i volumi, i loro tipi e quelli correnti sono
  giusti?
- **Amministratori**: manca qualcuno, o ha il tipo sbagliato?
- La scheda di un account, menu *Casella*: la dimensione della casella è giusta?

## 8. Facoltativo: la tua casella (punti aperti 13, 14, 17)

Solo con un profilo **utente** (il tuo account, `profile add … --user`), che legge la tua casella e
non apre quella di nessun altro:

```
diamante mailbox folders --profile NAME-USER
diamante mailbox search --profile NAME-USER --query "in:inbox" --limit 5 --json
diamante calendar freebusy user@example.org colleague@example.org --profile NAME
```

> [!TIP]
> **Da scoprire.** Le date dei messaggi sono giuste? Libero/occupato corrisponde ai calendari?
> 
## Esclusi di proposito

I punti aperti 8, 11, 12, 20, 25, 26 e 27 si possono controllare solo **scrivendo** sul server (azioni
sulle code, offboarding, accesso delegato, condivisioni, sblocco, chiusura delle sessioni), come ogni
creazione, eliminazione, rinomina, caricamento di certificati e modifica dei volumi della 1.4.0, e ogni
duplicazione della 1.5.0 (account, lista, risorsa, dominio).
Controllali in un secondo giro, su un account di test, quando la lettura funziona.
