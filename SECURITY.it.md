<p align="center"><img src="diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Sicurezza</h1>

<p align="center"><em>Come sono protetti i tuoi dati, e come segnalare un problema</em></p>

<p align="center"><a href="SECURITY.md">English</a> · <b>Italiano</b></p>

<p align="center">
  <a href="README.it.md">Inizio</a> ·
  <a href="CHANGELOG.it.md">Novità</a> ·
  <a href="docs/REAL_SERVER_CHECKS.it.md">Controlli su un server reale</a> ·
  <a href="docs/SOURCES.it.md">Fonti ufficiali</a> ·
  <b>Sicurezza</b> ·
  <a href="CONTRIBUTING.it.md">Contribuire</a>
</p>

---

## Segnalare una vulnerabilità

> [!IMPORTANT]
> **Non aprire una issue pubblica** per un problema di sicurezza.

Usa il pulsante "Report a
vulnerability" di GitHub (avviso di sicurezza privato) in questo repository. Indica la versione
interessata, i passi per riprodurre il problema e le conseguenze. Cerchiamo di confermare la ricezione
entro 7 giorni.

Non inserire mai in una segnalazione nomi host, credenziali, token o contenuti di caselle reali:
riproduci il problema con segnaposto `example.org`.

## Versioni supportate

Solo l'ultima release riceve correzioni di sicurezza.

## Modello di sicurezza

### Password, token e chiavi

- **Solo nel portachiavi.** Le password stanno solo nel portachiavi del sistema operativo; i file dei profili e le esportazioni
  non contengono mai segreti, e l'importazione di un file con campi segreti viene rifiutata.
- **Password non salvata.** Un profilo può non salvare affatto la password: viene chiesta una volta (finestra di dialogo o
  terminale, su stderr) e tenuta solo nella memoria del processo, mai nel portachiavi o su disco;
  l'interfaccia grafica la dimentica quando diventa attivo un altro profilo, e sparisce alla chiusura di
  Diamante. Senza un terminale non si può chiedere: il comando fallisce (i comandi `check` danno
  UNKNOWN).
- **Token in memoria.** I token di accesso stanno solo in memoria e vengono oscurati (insieme a password, token CSRF, cookie
  e intestazioni `Authorization`) nei log e nell'output di debug.
- **Segreti della directory.** I segreti conservati nella directory di Carbonio (la password di collegamento a un LDAP esterno,
  le chiavi di preautenticazione) non si modificano mai, sono mascherati in *Tutti gli attributi* e
  nei log, e una password scritta per provare l'autenticazione esterna o la rubrica di un dominio
  serve per quella sola richiesta e poi viene dimenticata.
- **Chiavi dei certificati.** Il certificato di un dominio si carica da file PEM sul tuo computer: la chiave privata viene letta
  in memoria, mandata al server solo dopo la tua conferma, e mai mostrata, registrata nei log, scritta
  nel registro delle azioni o salvata da Diamante. Una chiave protetta da password viene rifiutata.
- **Password degli account.** Le password impostate o generate per gli account viaggiano solo nel corpo della richiesta (oscurate nei
  log), non vengono mai salvate, e una password generata è mostrata una volta sola all'operatore.

### Connessione e programma

- **TLS verificato.** La verifica dei certificati TLS è attiva per impostazione predefinita. La modalità "non sicura" esiste
  solo per i laboratori ed è sempre segnalata da un avviso rosso.
- **Riconoscimento del ruolo.** Il riconoscimento del ruolo accede con la password del profilo, prima sulla porta admin
  (`AuthRequest` di amministrazione) e, se rifiutata, sulla porta utente: la password di un account
  utente viene quindi inviata anche alla porta admin dello stesso host (con il TLS configurato nel
  profilo). Legge solo l'account stesso e i suoi diritti effettivi, non cambia nulla, tiene i token in
  memoria e li elimina subito; `diamante whoami` non stampa token né password. Il ruolo decide quali
  pagine sono offerte, mai cosa permette il server, che controlla comunque ogni richiesta. Allo stesso
  modo, limitare gli elenchi di domini di un amministratore delegato ai suoi è una vista di Diamante, non
  una protezione.
- **Nessun codice generato.** Nessun codice viene generato o compilato durante l'esecuzione; non viene avviata nessuna shell né
  PowerShell.

### Modifiche al server

- **Sola lettura predefinita.** L'applicazione è in sola lettura per impostazione predefinita. Le azioni di scrittura richiedono la
  modalità scrittura attivata nel profilo, una conferma con l'elenco esatto delle modifiche e la
  possibilità di simulare, e finiscono in un registro di audit locale a cui si può solo aggiungere.
- **Creazione ed eliminazione.** Anche creare, rinominare ed eliminare domini e classi di servizio, i volumi di archiviazione, la
  manutenzione delle caselle e dare o togliere l'amministrazione globale sono passi confermati e registrati.
  L'eliminazione chiede di scrivere il nome ed è rifiutata se l'oggetto è in uso; l'amministrazione globale non
  viene mai tolta all'account con cui Diamante è collegato, né all'ultimo amministratore globale.
- **Impostazioni.** Domini e classi di servizio, e Server e configurazione, cambiano solo le impostazioni modificate in una
  maschera (`ModifyDomain`, `ModifyCos`, `ModifyServer`, `ModifyConfig`), dentro un passo confermato e
  registrato; il resto è solo letto. Segreti, chiavi e certificati di server e configurazione globale sono
  esclusi. Su disco non resta nulla salvo il registro di audit e ciò che l'operatore esporta.
- **Operazioni massive.** Le Operazioni massive scrivono solo dopo la modalità scrittura e una conferma con ogni passo di ogni piano, e
  registrano ogni passo nel registro di audit (anche le simulazioni). Non scrivono mai attributi di identità, di
  sistema o segreti (elenco di divieti, ricontrollato alla costruzione di ogni richiesta) e non copiano mai
  segreti: non vengono nemmeno letti in un allineamento. Allineare le condivisioni dei calendari apre la casella
  del destinatario con l'accesso delegato, dentro il passo registrato. Le password degli account clonati sono
  scritte o generate, mai salvate, e una password generata è mostrata una volta sola.
- **Liste eliminate.** Diamante non può annullare l'eliminazione di una lista di distribuzione: la voce di audit conserva
  membri, alias e proprietari della lista (dati personali, stesse regole dei report) per poterla ricreare a
  mano.
- **Diritti di invio.** I diritti "invia come" / "invia per conto di" permettono a un'altra persona di inviare posta con
  l'indirizzo dell'account: si danno solo per nome a un singolo utente, dopo la solita conferma, e ogni
  concessione e rimozione è nel registro di audit. L'inoltro nascosto (`zimbraMailForwardingAddress`) non è
  mostrato all'utente: la scheda account lo mostra.
- **Accessi e blocchi.** Accessi e blocchi legge i dati di accesso (ultimo accesso, accessi falliti, ora del blocco, data di cambio
  password, sessioni aperte) solo per mostrarli; su disco non resta nulla salvo ciò che l'operatore esporta.
  Sbloccare un account cambia solo il suo stato e svuota i due attributi di blocco, dentro un passo confermato e
  registrato. Chiudere le sessioni web di un utente apre l'accesso delegato a quella casella solo per inviare
  `EndSession`, dentro il passo confermato e registrato.
- **Risorse.** Le risorse (sale, attrezzature) vengono create senza password: Diamante non ne invia mai una. Eliminare una
  risorsa ne conserva tipo, proprietà e alias nel registro di audit (mai l'hash della password).

### Funzioni che leggono soltanto

- **Ricerche inverse.** Le ricerche inverse sono in sola lettura. Per trovare le cartelle condivise con una persona si chiedono
  le condivisioni a ogni casella del suo dominio (a tutti i domini solo se scelto) con la richiesta di
  amministrazione `GetShareInfo`, una per casella, senza accesso delegato e senza aprire nessuna casella; i
  risultati (chi può aprire cosa) sono mostrati, non salvati. Nella scheda account questo giro parte solo su
  richiesta. "Apri casella" nella scheda porta solo alla pagina Casella, il cui accesso delegato conserva
  modalità scrittura, conferma e voce di audit; le sessioni aperte si leggono (`GetSessions`) solo su
  richiesta.
- **Confronti.** I confronti leggono gli oggetti della directory con chiamate in sola lettura. I valori degli attributi
  segreti (hash delle password, chiavi, segreti a due fattori) sono sostituiti da un'impronta con chiave
  appena letti: non sono mai mostrati, registrati o esportati, ma solo indicati come "uguali" / "diversi". La
  chiave dell'impronta è casuale e sta nel portachiavi del sistema, mai su disco.
- **Trova.** Il modulo Trova legge solo la directory. Il testo scritto dall'utente è protetto prima di entrare in un
  filtro LDAP, quindi non può cambiare il filtro (nessuna iniezione di caratteri jolly o di filtri).
- **Doctor.** Il Doctor legge soltanto. Il controllo del certificato apre una connessione TLS all'host e alle porte del
  profilo senza verifica, solo per leggere il certificato, non vi invia nulla e controlla l'attendibilità a
  parte con le impostazioni TLS del profilo. I controlli DNS inviano i nomi dei tuoi domini (e i selettori
  DKIM) al resolver DNS configurato su questo computer, o ai server DNS impostati nel profilo o con
  `--dns-server`; nessun resolver pubblico è incluso. Un resolver pubblico scelto lì viene a sapere quali
  domini e selettori sono richiesti.
- **Eventi di calendario.** Il confronto degli eventi di calendario legge calendari altrui: come il modulo Casella richiede un profilo
  amministratore in modalità scrittura, una conferma con l'elenco dei calendari e l'intervallo di date, e
  lascia una voce di audit per calendario. Libero/occupato non usa l'accesso delegato.

### Dati conservati sul tuo computer

- **Report di audit.** I report di audit (XLSX/PDF) contengono dati personali e vengono scritti solo nella cartella scelta
  dall'utente. I valori letti dal server sono salvati come celle di testo (mai come formule).
- **Esportazione delle tabelle.** Le esportazioni delle tabelle (tasto destro → Excel / CSV) seguono le stesse regole: scritte solo dove
  sceglie l'utente, ogni cella testo semplice (le celle CSV che potrebbero iniziare una formula sono
  precedute da `'`); contengono ciò che mostra la tabella, quindi trattale come i report.
- **Istantanee.** Le istantanee sono scritte nella cartella di configurazione locale. Contengono dati della directory
  (attributi, membri, condivisioni) ma nessun valore segreto e nessun contenuto di casella: conservale con le
  stesse regole dei report.
- **Oggetti recenti.** L'interfaccia Qt conserva, per profilo, i nomi degli oggetti usati di recente e dei preferiti in
  `<config>/recents/<id profilo>.json` (es. indirizzi di account): nessun attributo, segreto o contenuto di
  posta; l'elenco si può svuotare dalla palette dei comandi.
- **Storico.** Il modulo Storico salva in `<config>/history/<id profilo>.sqlite3` le dimensioni delle code, il conteggio dei
  servizi e i byte usati / di quota di ogni casella (nomi degli account compresi): nessun segreto e nessun
  contenuto di posta, ma dati personali, conservati con le stesse regole dei report ed eliminati dopo il periodo
  di conservazione del profilo.
- **Modelli di onboarding.** I modelli di onboarding sono salvati per profilo in `<config>/onboarding/<id profilo>.json` e nei file JSON
  esportati dall'utente: dominio, schemi, classe di servizio, liste, attributi, firma e caselle condivise, mai
  una password o un attributo segreto (rifiutati quando un modello viene salvato o importato). La password del
  nuovo dipendente è generata, inviata solo in `CreateAccount`, mostrata una volta e mai salvata o registrata (il
  registro di audit dice solo che è stata impostata). La firma viene scritta e le caselle condivise vengono
  aperte con l'accesso delegato, dentro i passi confermati e registrati.

## Integrità delle release

I file delle release (Windows, AppImage Linux, app macOS) sono costruiti dal workflow pubblico di GitHub Actions a
partire dal commit con il tag, ognuno provato sul suo sistema; insieme a loro è pubblicato un unico
`SHA256SUMS.txt` che li copre tutti. Non sono firmati (scelta del manutentore): controlla le impronte e scaricali
solo dalla pagina Releases del progetto su GitHub. Gli strumenti AppImage scaricati dal workflow sono fissati a
release precise e verificati con impronte SHA-256 scritte nel workflow prima di essere eseguiti.

## Ambito dell'accesso delegato

Alcune funzioni (firme, consultazione ed esportazione delle caselle, sorveglianza, allineamento delle condivisioni
dei calendari, la scheda Accesso dell'account, la firma e le caselle condivise dell'onboarding, la chiusura delle
sessioni web di un utente) usano l'accesso delegato degli amministratori alle caselle. È una capacità potente:

- è disponibile solo con un profilo amministratore **e** la modalità scrittura attiva;
- ogni sessione delegata è annotata nel registro di audit (chi, quando, quale casella, perché), anche quando legge
  soltanto (es. la lettura delle firme prima di un invio);
- le sessioni delegate non usano mai la password dell'utente e il loro token resta solo in memoria;
- le esportazioni delle caselle copiano dati personali su disco: ognuna è annotata nel registro di audit (account,
  cartella, id dei messaggi) e scritta solo dentro la cartella scelta dall'operatore;
- la sorveglianza tiene aperta la sua sessione delegata mentre è in funzione (rinnovata quando il token scade); la
  voce di audit è scritta all'avvio. Le sue regole non cambiano mai la casella e scrivono solo nella cartella di
  output scelta; le celle CSV sono protette dall'iniezione di formule e l'XML con una DTD non viene elaborato;
- la scheda Accesso legge le condivisioni delle cartelle senza accesso delegato (`GetShareInfo`); dare o togliere
  l'accesso apre la casella del proprietario solo dentro il passo confermato e registrato che cambia la condivisione
  (`FolderAction` grant / !grant), mai solo per leggere;
- gli scaricamenti autenticati (cookie `ZM_AUTH_TOKEN`) vanno solo all'host del profilo, in https, senza seguire
  reindirizzamenti;
- usala solo dove le regole della tua organizzazione e la legge (es. GDPR e norme sulla riservatezza sul lavoro) lo
  permettono. Diamante non concede diritti che l'account non ha già sul server.

I problemi di Carbonio stesso vanno segnalati a Zextras, non qui.
