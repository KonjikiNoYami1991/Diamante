<p align="center"><img src="diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Novità di Diamante</h1>

<p align="center"><em>Cosa c'è di nuovo in ogni versione</em></p>

<p align="center"><a href="CHANGELOG.md">English</a> · <b>Italiano</b></p>

<p align="center">
  <a href="README.it.md">Inizio</a> ·
  <b>Novità</b> ·
  <a href="docs/REAL_SERVER_CHECKS.it.md">Controlli su un server reale</a> ·
  <a href="docs/SOURCES.it.md">Fonti ufficiali</a> ·
  <a href="SECURITY.it.md">Sicurezza</a> ·
  <a href="CONTRIBUTING.it.md">Contribuire</a>
</p>

---

Le modifiche importanti di ogni versione. Il progetto usa il
[versionamento semantico](https://semver.org/lang/it/).

## [Unreleased]

## [1.5.0] - 2026-12-29 — trovare, confrontare e copiare da ovunque

### Prima di usarla
- **Duplicare non è mai stato provato su un server Carbonio reale**, come ogni altra modifica che fa
  Diamante. Comincia con **Simulazione** attiva e leggi il piano, poi prova su un account, una lista e
  un dominio di test, e controlla il nuovo oggetto nella console di Carbonio.
- Dopo aver duplicato un dominio imposta tu ciò che resta al modello: nomi host, indirizzi di accesso,
  certificato, chiavi e password. Il piano li nomina uno per uno.
- `diamante compare` ora scrive etichette e valori a parole. Uno script che ne legge il testo deve
  usare `--json`, che non è cambiato.

### Aggiunto
- **Confronta… e Duplica… su ogni oggetto**: i primi due pulsanti di ogni scheda (account, lista,
  risorsa, dominio, classe di servizio) e il menu del clic destro degli elenchi. Confronta chiede
  l'altro oggetto cercandolo mentre scrivi, oppure prende le righe (da due a quattro) selezionate
  nell'elenco. Ora si confrontano anche risorse e domini (GetCalendarResource, GetDomain: le
  chiavi private sono confrontate per impronta, mai mostrate).
- **Duplicare un account, una lista, una risorsa**: un oggetto nuovo uguale a un modello. Account:
  classe di servizio, impostazioni proprie e (se vuoi) le stesse liste; mai password, alias o posta.
  Lista: proprietà e membri, oppure la regola di una lista dinamica. Risorsa: tipo, regole di
  prenotazione, luogo e contatto. Ogni copia è un piano mostrato per intero e confermato, con
  simulazione e registro. Non ancora verificato su un server reale.
- **Duplicare un dominio**: un dominio nuovo con le impostazioni di un modello (classe di servizio
  predefinita, limiti di account, condivisione, posta, aspetto, filtri), con una sola CreateDomain.
  Mai copiati: stato, nomi host e indirizzi di accesso, certificato, chiavi e password, account e
  liste; i collegamenti a una directory esterna (autenticazione, GAL, creazione automatica degli
  account) solo se lo chiedi, e senza password. Il piano elenca ogni impostazione copiata e nomina,
  una per una, quelle che restano al modello. Non ancora verificato su un server reale.
- **Una sola casella di ricerca**: la casella in alto trova insieme oggetti, pagine e azioni; Invio
  apre il primo risultato, oppure cerca in tutta la directory con Trova.
- **Panoramica «Cosa vuoi fare?»**: riquadri da cui partire (trova, confronta, duplica un utente,
  nuovo dipendente, chi ha accesso, account bloccati…) al posto di un muro di pulsanti; le azioni
  rapide sono un elenco ordinato per sezione.
- Sezione **Cerca e confronta** nella barra a sinistra: Trova, Confronta, Chi ha accesso e Ricerche
  inverse insieme.

### Cambiato
- **Nuova grafica**: pannelli più leggeri, barra in alto scura con una casella di ricerca larga,
  pulsanti, elenchi e menu più chiari; frecce dei menu e delle caselle numeriche disegnate bene.
  Contrasto sempre WCAG AA, verificato dai test.
- **Confronta a parole**: la tabella, l'uscita di testo di `diamante compare` e il report XLSX / PDF
  mostrano l'etichetta di ogni impostazione e il significato dei valori (Sì / No, stati, dimensioni,
  durate) come le schede, al posto dei nomi degli attributi e dei codici. Il nome tecnico è il
  suggerimento della riga, una colonna del report e ciò che anche il filtro cerca; «Nomi tecnici»
  mostra tutto come lo tiene il server. `--json` e istantanee non cambiano.
- **Sezioni di ogni scheda in un elenco a sinistra**: le schede di account, dominio, classe di
  servizio, lista e risorsa mostrano tutte le sezioni sul lato sinistro, sotto dei titoli dove sono
  tante (account: Account, Indirizzi e liste, Posta, Chi può usarla, Dettagli), al posto di righe
  di pulsanti. Se la scheda è stretta le etichette di un modulo vanno sopra i campi, così nulla
  viene tagliato e nulla scorre di lato.
- **Elenchi accanto a una scheda senza scorrimento laterale**: gli elenchi di account, liste di
  distribuzione, risorse, domini e classi di servizio tengono le colonne dentro la propria larghezza.
  Il nome resta intero, le colonne corte anche; i testi più lunghi sono accorciati con «…» e
  mostrati per intero in un suggerimento.
- **Sezioni di una scheda mai tagliate**: vanno a capo su più righe invece di nascondersi dietro
  le frecce di scorrimento, e le colonne di un modulo si mettono una sotto l'altra se la scheda è stretta.
- **Pagine Account e Liste**: una sola casella sopra l'elenco (un indirizzo intero apre la scheda),
  l'elenco si riempie da solo all'apertura (se la password è salvata), «Nuovo…» accanto al titolo,
  Ricarica accanto a Chiudi. Anche la pagina Domini legge da sola i suoi elenchi.

### Corretto
- Il suggerimento nella casella di ricerca in alto era quasi invisibile nel tema chiaro quando la
  casella è attiva, come all'apertura della finestra.

## [1.4.1] - 2026-12-28 — italiano e inglese ovunque

### Aggiunto
- **La riga di comando in italiano e in inglese**: la guida di ogni comando, i titoli, gli errori di
  utilizzo, i messaggi di errore e la riga di riassunto dei controlli seguono la lingua scelta nelle
  impostazioni (italiano in partenza). Prima erano solo in inglese.
- Anche i menu delle caselle di testo e gli altri testi propri di Qt sono nella lingua scelta, come il
  motto e la nota sui marchi nella finestra e nei report.

### Cambiato
- **Monitoraggio**: le parole dopo lo stato in `diamante check …` ora sono nella lingua scelta. Stati
  (`OK`, `WARNING`, `CRITICAL`, `UNKNOWN`), codici di uscita, perfdata e nomi in `--json` non
  cambiano. Se il tuo sistema di monitoraggio cerca le parole inglesi, usa quelli, oppure imposta
  l'inglese per l'utente che esegue i controlli (il README dice come).

### Documentazione
- Il changelog è in italiano dalla prima versione, e la roadmap e l'elenco delle cose da fare hanno
  anche una pagina italiana. I test controllano che nessun testo esista in una sola lingua.

## [1.4.0] - 2026-12-28 — quello che fa la console web, sul tuo desktop

### Prima di usarlo
Diamante ora copre le funzioni del pannello di amministrazione di Carbonio che hanno un'API
documentata: ogni impostazione di domini, classi di servizio e account, la loro creazione ed
eliminazione, certificati dei domini, amministratori, volumi di archiviazione, manutenzione
delle caselle.

- Ogni richiesta segue la documentazione ufficiale (API SOAP 4.36.3, tabella degli attributi
  5.5.0, ricontrollate il 28/12/2026) ed è provata con risposte simulate. **Nessuna modifica è
  mai stata provata su un server reale**, comprese quelle di questa versione. Comincia con la
  modalità scrittura spenta, usa la simulazione, poi prova su un account e un dominio di test.
- **Certificato del dominio**: provalo prima su un dominio di test. Il certificato viene salvato
  seguito dalla catena delle autorità, un ordine che la documentazione non indica, e viene usato
  solo dopo che riavvii il Proxy di Carbonio sul server.
- Le **liste dinamiche** vengono create come liste che non si possono usare per dare diritti
  (`zimbraIsACLGroup` FALSE): è un'ipotesi, non confermata dalla documentazione.
- Un amministratore con l'autenticazione a due fattori **non può accedere** su Carbonio 26.6 o
  successivo: come inviare il codice non è documentato.
- La quota unificata è in **sola lettura**; l'indirizzo della sua API e l'unità dei suoi numeri
  non sono confermati.
- Non presenti in Diamante, perché manca un'API documentata o non è abbastanza completa: SAML,
  ruoli degli amministratori delegati, backup e ripristino, notifiche, abbonamenti, legal hold,
  HSM e S3, criteri per i due fattori, caricamento dei loghi.
- Il pacchetto per macOS richiede **macOS 14** o successivo.

### Aggiunto
- **Ogni impostazione di un dominio**: la scheda del dominio ha la scheda *Tutte le impostazioni*
  con 223 impostazioni in gruppi (autenticazione con LDAP o Active Directory, pagine di accesso,
  rubrica globale e sua sincronizzazione, creazione automatica degli account, disclaimer,
  condivisione, aspetto delle interfacce web, filtri dell'amministratore…), ognuna con il suo
  controllo e da dove viene il valore (il dominio o la configurazione globale).
- **Ogni impostazione di una classe di servizio**: la stessa scheda nella scheda della classe, con
  le funzioni, le preferenze e i criteri che una classe dà ai suoi account (regole delle password,
  sessioni, conservazione, limiti, dispositivi mobili…).
- **Account**: la scheda *Funzioni e preferenze* diventa *Impostazioni e criteri*, 583
  impostazioni invece di 260: recapiti e dati aziendali, consegna, IMAP e POP3, regole di
  password e blocco, sessioni, conservazione, limiti, condivisione, criteri dei dispositivi mobili.
- **Crea ed elimina domini; crea, copia, rinomina ed elimina classi di servizio**, dalla pagina
  Domini e classi di servizio e dal menu *Nuovo*. L'eliminazione chiede di scrivere il nome, e
  Diamante la rifiuta prima di chiedere al server se il dominio ha ancora account o se la classe è
  ancora usata da account o domini; le classi di servizio che ogni server ha non si rinominano né
  si eliminano mai.
- Scheda **Verifiche e rubrica** nella scheda del dominio: prova l'autenticazione LDAP o Active
  Directory con un nome utente e una password, prova la rubrica esterna con una ricerca, leggi il
  certificato del dominio, e crea, sincronizza di nuovo o elimina gli account di sincronizzazione
  della rubrica (GAL).
- Scheda **Volumi di archiviazione** nella pagina Server e configurazione: i volumi del server di
  posta a cui Diamante è collegato; crea, modifica, rendi corrente, elimina.
- Pagina **Amministratori**: ogni amministratore globale e delegato con stato e ultimo accesso;
  dai o togli l'amministrazione globale (mai all'account con cui Diamante è collegato, mai
  all'ultimo amministratore globale).
- **Certificato del dominio**: caricamento di certificato, catena delle autorità e chiave
  privata da file PEM (il server li verifica prima) o rimozione del certificato proprio del
  dominio. Il nuovo certificato viene usato dopo il riavvio del Proxy di Carbonio sul server.
- **Liste di distribuzione dinamiche**: creazione con la regola dei membri (una ricerca
  LDAP) e modifica della regola dalla scheda della lista.
- Menu **Casella** nella scheda dell'account: dimensione della casella, ricalcolo di spazio e
  conteggi delle cartelle, ricostruzione dell'indice di ricerca (avvio, stato, arresto).
- **Rinomina** di una lista di distribuzione o di una risorsa di calendario dalla sua scheda.
- Le impostazioni con più valori, gli script e i testi dei messaggi si aprono in una finestra (il
  pulsante *…*), un valore per riga.
- Le password e le chiavi conservate nella directory (per esempio la password con cui Carbonio
  raggiunge un LDAP esterno) non sono mai mostrate e non si cambiano da queste schede.

### Modificato
- I pacchetti contengono le versioni attuali delle librerie (typer 0.30.1; le altre come nella
  1.3.0).

### Corretto
- Domini e classi di servizio: in una finestra larga 1280 pixel l'elenco accanto alla scheda si
  stringeva fino a tagliare i nomi dei domini; i pulsanti di *Verifiche e rubrica* ora occupano
  due righe corte.

### Documentazione
- **Italiano e inglese ovunque**: guida alla sicurezza, come contribuire, fonti ufficiali, controlli
  su un server reale e novità ora esistono anche in italiano; la parte italiana del README ha tutti
  gli esempi della riga di comando; la descrizione delle release è nelle due lingue. Un test ne
  confronta la struttura.
- **README e guide con un nuovo aspetto**: il README italiano ora è una pagina a sé
  ([README.it.md](README.it.md)); tabelle brevi con i dettagli a un clic, link tra le guide,
  avvisi ben visibili, schermate in inglese e in italiano.
- README, fonti ufficiali, guida alla sicurezza e controlli su un server reale coprono tutte le
  novità di questa versione; nuove schermate (tutte le impostazioni di un dominio,
  amministratori).

### Sicurezza
- La password di collegamento a un LDAP esterno e gli altri segreti conservati nella directory
  sono mascherati nelle schede *Tutti gli attributi* e nei log di debug.

## [1.3.0] - 2026-12-24 — una console desktop per ogni impostazione

### Prima di usarlo
La prima release pensata per sostituire la console web di amministrazione di Carbonio: una
nuova finestra, e maschere per account, domini, classi di servizio, server e configurazione
globale.

- Ogni richiesta segue la documentazione ufficiale (API SOAP 4.36.3, tabella degli
  attributi 5.5.0, Carbonio dalla 26.3 alla 26.9) ed è provata con risposte simulate. Solo
  alcune letture sono state provate su un server reale (Carbonio 26.9); **nessuna modifica è
  mai stata provata su un server reale**. Comincia con la modalità scrittura spenta, usa la
  simulazione, poi prova su un account di test.
- Un amministratore con l'autenticazione a due fattori **non può accedere** su Carbonio 26.6
  o successivo: come inviare il codice non è documentato.
- La quota unificata è in **sola lettura**; l'indirizzo della sua API e l'unità dei suoi
  numeri non sono confermati.
- Il pacchetto per macOS richiede **macOS 14** o successivo.

### Aggiunto
- **Quota unificata (Carbonio 26.06+), sola lettura**: una scheda *Quota unificata* per
  l'account (limite in vigore e da dove viene, spazio totale usato, stato, spazio usato da
  posta, Files e chat), per il dominio (il tetto del dominio) e per la classe di servizio
  (il suo limite), letta quando si apre la scheda dalla "Storage Quota API" REST
  (1.0.0-BETA). La documentazione non indica né la porta e il percorso dell'API né l'unità
  dei numeri: la scheda lo dice, mostra i numeri come sono con la dimensione "se in byte", e
  un profilo può indicare un altro indirizzo sul proprio host (`quota_api_url`; vuoto = la
  porta admin). Una risposta inattesa è un errore, mai "nessun limite". La modifica della
  quota non è offerta. Non ancora verificato su un server reale.
- **Elenco a sinistra, scheda a destra**: le pagine Account e Liste di distribuzione hanno un
  elenco accanto alla scheda, come Domini e Risorse: un filtro (vuoto = tutti), "Elenca" e
  gli oggetti trovati con indirizzo, stato in parole e nome (i primi 500, SearchDirectory);
  un clic o Invio apre la scheda, e l'oggetto aperto è evidenziato nell'elenco.
- **Pagina Server e configurazione**: la configurazione globale e ogni server in un elenco a
  sinistra, le impostazioni a destra (730 impostazioni: quelle in parole in 17 gruppi come
  MTA e relay, antispam, antivirus, allegati, IMAP, POP3, LMTP, web e porte, sicurezza,
  calendario, GAL, backup, log, aspetto delle interfacce web; le altre, per lo più valori di
  Postfix e del proxy, con il loro nome in Avanzate). Ogni riga dice da dove viene il valore
  (impostato sul server, dalla configurazione globale o predefinito del prodotto) e quali
  servizi riavviare; segreti, chiavi, certificati e valori che il server tiene per sé sono
  esclusi. Tasto destro su una riga per toglierne il valore. Le modifiche sono piani con
  conferma, simulazione e registro (GetAllConfig, GetServer, ModifyConfig, ModifyServer).
  `tools/attr_catalog.py` ora genera entrambi i cataloghi; l'albero delle impostazioni è
  condiviso (`qt/attrtree.py`, `core/attrcat.py`). Numeri e durate non impostati mostrano
  "(non impostato)". Non ancora verificato su un server reale.
- **Funzioni e preferenze di un account**: una nuova scheda dell'account elenca 260 funzioni
  e preferenze (servizi come calendario, contatti, file e chat; posta, scrittura, identità,
  notifiche, pulizia, filtri, calendario, contatti, sicurezza, aspetto) in 13 gruppi, con un
  controllo ciascuna (casella di spunta, scelta in parole, numero con i suoi limiti, durata
  con unità, testo), da dove viene ogni valore (l'account stesso o la sua classe di
  servizio), una casella di ricerca e "Solo quelle impostate sull'account". Tasto destro su
  una riga per tornare al valore della classe di servizio. Vengono inviate solo le righe
  cambiate (ModifyAccount). Nomi, tipi, valori ammessi e limiti vengono dalla tabella
  ufficiale degli attributi (`tools/attr_catalog.py` genera `accounts/features.json`); non
  ancora verificato su un server reale.
- **Domini e classi di servizio si possono modificare**: la scheda Impostazioni del dominio è
  una maschera (descrizione, stato, classe di servizio predefinita, modalità GAL, fuso
  orario, note, limite di account del dominio e per classe di servizio, nomi host virtuali,
  nome host pubblico del servizio; il tipo è solo mostrato), e lo è anche la scheda Regole
  della classe di servizio (descrizione, lunghezza e durata delle password, blocco,
  conservazione di messaggi, cestino e posta indesiderata con numero e unità,
  sincronizzazione mobile, gruppo di server di caselle a caselle di spunta, note). Vengono
  inviati solo i campi che cambiano (ModifyDomain / ModifyCos), a parole nella conferma; la
  vecchia vista in sola lettura resta come Riepilogo. Non ancora verificato su un server
  reale.
- **Rinominare ed eliminare un account** dalla sua scheda (menu Altro): RenameAccount e
  DeleteAccount, ognuno un piano con la solita conferma, simulazione e registro;
  l'eliminazione chiede prima di scrivere l'indirizzo e avvisa che non si può annullare
  (suggerendo invece Offboarding o lo stato Chiuso). Non ancora verificato su un server reale.
- **I dati generali dell'account si possono modificare**: la scheda Generale dell'account è
  una maschera (nome, cognome, nome visualizzato, descrizione, classe di servizio, nascosto
  dalla GAL, note degli amministratori; "Salva i dati generali" mostra la solita conferma con
  le classi di servizio per nome), con le altre informazioni generali in sola lettura accanto.
- **Server DNS del Doctor**: un profilo può indicare i server DNS (indirizzi IP) da
  interrogare nei controlli DNS, per un computer il cui DNS è un server aziendale con copie
  interne delle zone (split DNS). Vuoto = il DNS di questo computer, come prima. Si imposta
  nella maschera del profilo, nella pagina Doctor ("Server DNS", Salva nel profilo) o con
  `diamante doctor dns-servers IP... --profile NOME` (`--clear` per svuotarlo); per una sola
  esecuzione, `--dns-server IP` su `doctor run` e `check dns`.
- Il Doctor dice quali server DNS hanno risposto ("Risposte DNS dal DNS di questo
  computer (…)" oppure "… dai server DNS del profilo (…)"), nella pagina, nell'esportazione,
  in `doctor run` e come `dns` in `check dns|doctor --json`.
- Avviso **DNS interno**: quando il server dei nomi primario della zona di un dominio (SOA)
  ha un nome interno (senza punto, `.local`, `.lan`, `.internal`, `.corp`, `home.arpa`…) o un
  indirizzo interno (RFC 1918, RFC 6598, RFC 4193, loopback, link-local), le risposte vengono
  da una copia aziendale della zona, e i risultati SPF, DMARC e DKIM possono non essere quelli
  che vedono gli altri server di posta. Non ancora verificato su un server reale.
- **Posti per taglia** (nome scelto dal manutentore il 15/12/2026): i limiti di account per
  classe di servizio di un dominio (`zimbraDomainCOSMaxAccounts`), che i fornitori vendono
  spesso come licenze per taglia di casella, ora mostrano la taglia della casella della classe
  di servizio (la sua `zimbraMailQuota`, deprecata dalla 26.9), i posti, quelli liberi o
  quanti account sono oltre il limite (a parole). Nella scheda del dominio ("Account e posti
  per taglia"), nella scheda della classe di servizio (taglia nell'intestazione, posti totali
  e liberi per dominio), in `domains show` ("Posti per taglia") e in `check domain-limits`
  (`example.org [mail-25gb, 25 GB] 3/1 (2 over)`; `--json` aggiunge `size`, `free`, `over`).
  Stato e perfdata invariati.

### Modificato
- **Allineato alla tabella ufficiale degli attributi 5.5.0** (docs.zextras.com/attr,
  controllata il 22/12/2026; prima era un vecchio attrs.xml dei sorgenti mailbox):
  `tools/attr_catalog.py` ora legge i dati di quella tabella. Nuove impostazioni: Carbonio
  Storages, formato dell'ora 12/24, procedura guidata OTP e periodo di tolleranza OTP con la
  data di fine (account), libero/occupato visibile senza accesso (dominio e configurazione
  globale, 26.9), `carbonioMemcachedEndpoint` (26.3). Non più offerte perché deprecate: le
  vecchie impostazioni della chat (26.3: usa *Chat e videochiamate (WSC)*), indirizzo e porta
  di Memcached (26.3), impostazioni di quota del dominio e `zimbraReverseProxySNIEnabled`
  (26.9); un vecchio valore si vede ancora in *Tutti gli attributi* di un account. Non ancora
  verificato su un server reale.
- **Un aspetto più moderno e accessibile**: controlli arrotondati e più spaziosi, l'azione
  principale di ogni pagina riempita con il colore d'accento, tabelle con intestazioni chiare
  e riga evidenziata al passaggio del mouse, schede con sottolineatura d'accento, pannelli
  come riquadri, barre di scorrimento sottili e menu nello stesso stile. Bordi, focus e
  accento ora raggiungono il contrasto WCAG per gli elementi non testuali (3:1) in ogni tema,
  verificato da un test (`theme.UI_PAIRS`), come già faceva il testo (4,5:1).
- **Una sola gerarchia per ogni finestra di dialogo** (`qt/dialogs.py`): ogni finestra
  appartiene a quella da cui è stata aperta (una finestra aperta da un'altra appartiene a
  quest'ultima), blocca solo quella, si apre centrata su di essa, si annulla con Esc e
  restituisce il focus della tastiera al controllo da cui è partita. Domande, messaggi e
  richieste di una riga usano gli stessi strumenti: pulsanti nella lingua dell'interfaccia
  (prima mostravano "Yes/No/Discard/OK" in inglese) e, dove si può perdere del lavoro, la
  risposta sicura come predefinita e per Esc. Un test verifica che ogni finestra usi la base
  comune.
- **Dimensione del testo**: Ctrl + / Ctrl - / Ctrl 0 e tre voci del Menu ingrandiscono o
  riducono il testo di tutta la finestra, dall'80 % al 200 % della dimensione di sistema
  (WCAG 1.4.4), titoli e barra laterale compresi; la scelta resta nelle impostazioni. Il
  cambio è istantaneo (le dimensioni fisse sono impostate sui controlli, non dal foglio di
  stile).
- **Lettori di schermo**: ogni tabella ha un nome (le sue colonne, finché la pagina non ne dà
  uno migliore), e risultati ed errori nella riga di stato vengono annunciati (Qt 6.8+). Un
  test percorre ogni pagina e verifica che ogni controllo abbia un nome e riceva il focus
  della tastiera.
- **Gli errori dicono cosa fare**: accanto al dettaglio tecnico, una riga a parole per un
  server irraggiungibile (rete, VPN, nome host), un tempo scaduto (riprova o aumenta il
  timeout del profilo), un certificato rifiutato, un accesso rifiutato, una sessione scaduta,
  diritti mancanti e verifica in due passaggi.
- **Le tabelle vuote dicono cosa fare** (per esempio scegliere le sezioni e avviare i
  controlli) invece di restare bianche.
- **Doppio clic o Invio su una riga la apre**: nelle tabelle con menu del tasto destro e senza
  un'azione propria (es. Accessi e blocchi, Trova) parte la prima voce che legge soltanto, come
  "Apri la scheda dell'account"; le voci che cambiano qualcosa non partono mai così.
- **Le modifiche non salvate non si perdono in silenzio**: aprire un altro account, dominio,
  classe di servizio, server o la configurazione globale mentre una maschera ha modifiche
  chiede prima conferma (Scarta le modifiche / Annulla); ricaricare lo stesso oggetto dopo il
  salvataggio non chiede nulla.
- **Finestra come una console di amministrazione desktop**: una barra colorata in alto (nome,
  profilo, stato, ricerca, menu "Nuovo" per creare account, dipendente, lista o risorsa), una
  barra principale a sinistra con un pulsante per sezione (icona + parole), una barra
  secondaria con le sole pagine di quella sezione (ricorda l'ultima aperta) e il percorso sopra
  la pagina. La Panoramica non ha barra secondaria. Le icone sono semplici disegni a linee
  nostri (`diamante/qt/icons.py`).
- **Viste organizzate invece di riquadri di testo**: la finestra di conferma e i "Risultati" di
  ogni pagina mostrano il piano come un albero (una riga per passo, sotto i dettagli, righe di
  annullamento attenuate, esito con icona, parole e colore); le operazioni massive mostrano i
  piani allo stesso modo; la pagina Salute mostra servizi, code di posta e quote delle caselle
  come tabelle (righe con problemi segnalate, livelli a parole); il riepilogo delle code di
  posta è una tabella raggruppata (voce, messaggi). Nuovi componenti condivisi in
  `diamante/qt/outline.py`.
- Agende: libero/occupato è una tabella (una riga per persona sotto ogni giorno, una colonna
  per intervallo, le ore nell'intestazione); ogni cella ha il suo simbolo, una tinta e un
  suggerimento a parole.
- Il registro delle attività della Panoramica e gli eventi della Sorveglianza sono elenchi con
  l'ora di ogni riga; Firme mostra i dettagli come albero e la firma in una nuova scheda
  Anteprima.
- **Scheda account in parole**: le schede Generale e Stato e accesso e il testo di
  `diamante account show` mostrano etichette invece dei nomi degli attributi, lo stato
  dell'account e la classe di servizio per nome (`GetAllCos`; nella riga di comando, l'id
  quando non si può leggere), Sì/No invece di TRUE/FALSE e date locali invece dei formati
  tecnici; l'ultimo accesso compare una volta sola. Una nuova scheda **Tutti gli attributi**
  conserva gli attributi grezzi; `--json` resta grezzo.
- **Conferme e risultati in parole** per ogni modifica fatta da Diamante (account, accessi e
  sessioni, liste di distribuzione, risorse, accesso alle caselle, code di posta, firme,
  onboarding, operazioni massive, accesso delegato a una casella): la finestra di conferma, il
  riquadro dei risultati e la riga di comando mostrano il piano nella lingua scelta, con
  etichette e valori in parole ("Stato: Attivo → Bloccato", il diritto "Invia come", il livello
  "Lettura" su una cartella) invece di `zimbraAccountStatus: active -> locked`,
  `GrantRight sendAs …` o `FolderAction grant … perm r`; gli esiti dei passi, "annulla" e
  "nota" sono tradotti, come i messaggi delle maschere e dei controlli sui CSV delle operazioni
  massive. Gli attributi senza etichetta (le operazioni massive possono copiarne qualunque)
  mantengono il loro nome. Il registro conserva attributi e diritti grezzi in `details`.
- Revisione delle pagine, valori in parole: le Code di posta mostrano a parole la coda e il
  campo del filtro (il nome Postfix resta tra parentesi) e le dimensioni in KB/MB invece che in
  byte (anche in `diamante queue show`, con i tipi di riepilogo a parole); Chi ha accesso e
  Ricerche inverse mostrano a parole il tipo di beneficiario ("Persona", "Gruppo (lista)",
  "Tutti gli utenti autenticati"…), i diritti sulle cartelle come livello ("Lettura", "Lettura
  e modifica"…), i diritti noti per nome ("Invia come") e segnalano a parole un diritto negato,
  invece di `usr`, `r`, `DENY sendAs`, anche in `diamante access` e `diamante reverse`.
- `check quota`: quando nessun account letto ha un limite di quota (`GetQuotaUsage` restituisce
  `limit` 0), la riga dice "no quota limit from GetQuotaUsage in N domain(s), M account(s):
  unlimited, or the unified quota of Carbonio 26.9+" invece di "max 0.0%"; `--json` aggiunge
  `unlimited`. Stato e perfdata invariati (OK, `max_pct=0%`). Visto su un server reale con
  Carbonio 26.9, dove `GetQuotaUsage` restituisce `limit` 0 per ogni account anche se la classe
  di servizio ha ancora una `zimbraMailQuota` (deprecata).
- Pagina Salute, quote delle caselle: lo stesso caso dice che il server non indica limiti di
  quota: le caselle sono illimitate, oppure il server usa la quota unificata, mostrata nelle
  schede; niente elenco vuoto di "Caselle più piene".
- Quando il server non indica limiti di quota (scelta del manutentore del 15/12/2026: mostrare
  lo spazio usato), la pagina Salute elenca le **caselle più grandi per spazio usato**
  (`GetQuotaUsage` `sortBy` `totalUsed`, solo posta), e "Caselle più piene" nella scheda del
  dominio mostra le più grandi per spazio usato, senza le colonne di quota e percentuale.
  `check quota` è invariato (nessuna richiesta in più); il suo `--json` ha `largest` (vuoto lì,
  compilato per la pagina Salute).
- **Valori in parole** nelle schede di domini e classi di servizio e nel testo di
  `diamante domains show` e `diamante cos show`: impostazioni con il loro nome invece di quello
  dell'attributo, classi di servizio per nome nei limiti di account per classe
  (`zimbraDomainCOSMaxAccounts`), Sì/No, dimensioni in GB, quota 0 come "illimitata", durate
  come "30 giorni" (durata 0 per cestino e posta indesiderata = conservati, blocco 0 = finché un
  amministratore non sblocca, come dice la documentazione degli attributi), modalità GAL e tipo
  di dominio a parole, e i server di caselle di una classe di servizio per nome
  (`GetAllServers`; gli id quando non si possono leggere). Gli attributi di quota deprecati
  restano segnalati. `--json` e la scheda con tutti gli attributi restano grezzi.
- **Pacchetti costruiti con Python 3.14** invece di 3.12: per Windows e macOS il servizio di
  build non ha una 3.12 più recente della 3.12.10 (aprile 2025), quindi ai pacchetti mancavano
  le correzioni di sicurezza uscite dopo. Contengono anche le versioni attuali delle librerie
  (PySide6 6.12.1, requests 2.34.2, pydantic 2.14.4, dnspython 2.9.2, reportlab 5.2.0…). Questa
  versione di Qt richiede macOS 14 o successivo.
- **Python 3.14 e 3.15** supportati e provati (dai sorgenti: dalla 3.12 alla 3.15).
- GitHub Actions aggiornate: `checkout` 7, `setup-python` 7.

### Corretto
- **Due etichette sbagliate** in Funzioni e preferenze: la dimensione massima dei file della
  chat e dell'immagine del gruppo è in **MB**, non in byte, e il promemoria del calendario è
  disattivato con **0** (-1 significa all'ora dell'evento).
- Operazioni massive: un passo fallito non veniva segnalato come tale dopo la traduzione dei
  risultati (il controllo cercava la parola inglese); ora usa gli esiti dei passi.
- Pagina Salute: il badge di stato di una sezione viene sostituito subito all'aggiornamento
  (prima quello vecchio poteva restare accanto al nuovo fino all'evento successivo).
- Riga di comando su Windows: l'output passato a un altro programma (es.
  `diamante compare account … | findstr quota`) si interrompeva con `UnicodeEncodeError` su
  simboli come `≠`, assenti dalla tabella codici della console (cp850/cp1252). Ora quei
  caratteri sono sostituiti con `?` (visto su un computer reale, 15/12/2026).

### Documentazione
- **Fonti ufficiali** ([docs/SOURCES.it.md](docs/SOURCES.it.md)): versioni controllate e
  quando, un link per ogni richiesta SOAP, la tabella degli attributi, l'API delle quote, le
  guide all'accesso, la guida di amministrazione e gli standard DNS della posta; cosa non è
  documentato e cosa fa Diamante; come ricontrollare. Un test la tiene uguale al codice.
- **README** aggiornato alla nuova interfaccia, con le versioni di Carbonio per cui Diamante è
  scritto e i limiti noti (2FA, quota unificata in sola lettura, poco provato su un server
  reale); nuove schermate, create da `tools/screenshots.py`.
- Salute e `check quota` non dicono più che la quota unificata non si può leggere: rimandano
  alle schede che la mostrano.

## [1.2.0] - 2026-12-15 — M19 ruoli, ricerche inverse e un'interfaccia più chiara

### Aggiunto
- `docs/REAL_SERVER_CHECKS.md`: comandi in sola lettura per controllare, fase per fase, i
  punti aperti della ROADMAP su un server Carbonio reale.
- **Password non salvata** (M19, come "Chiedi la password" di FileZilla): un profilo può
  tenere la password fuori dal portachiavi del sistema. Viene chiesta una volta, quando
  serve, e resta in memoria solo finché Diamante è aperto. Non ancora verificato su un
  server reale.
  - Interfaccia: la finestra si apre da qualunque pagina, anche per il lavoro in sottofondo;
    all'avvio non si chiede nulla (la Panoramica dice di premere Aggiorna) e il ruolo si
    trova dopo aver scritto la password; le password scritte vengono dimenticate quando
    diventa attivo un altro profilo.
  - Modulo del profilo: "Salva la password nel portachiavi di sistema" (attivo in partenza);
    se tolto, la voce del portachiavi viene eliminata e la password vale per la sessione.
  - Riga di comando: chiesta nel terminale (su stderr); senza un terminale i comandi `check`
    escono con UNKNOWN (3) e dicono che la password va salvata;
    `diamante profile forget-password NOME`; `profile add --no-password` ora indica un
    profilo che non la salva.
- **Elenchi di domini di un amministratore delegato** (M19): Diamante mostra solo i domini
  su cui l'amministratore delegato ha diritti (trovati con `GetAllEffectiveRights`), e lo
  dice. Non ancora verificato su un server reale.
  - Domini e classi di servizio, Doctor e Report mostrano la riga "Amministratore delegato:
    sono mostrati solo i domini che gestisci (…)".
  - `diamante check quota|doctor|dns|domain-limits|forecast`: la stessa nota come seconda
    riga e come `scope` in `--json`; si controllano solo quei domini.
  - Nessun filtro per un amministratore globale, per un delegato con diritti su ogni dominio
    (lo dice `whoami`) o quando non si sono potuti leggere i diritti (allora la riga dice che
    l'elenco è completo).
- **Chi è collegato** (M19): Diamante capisce se l'account del profilo è un amministratore
  globale, un amministratore delegato (di dominio) o un utente, all'avvio, a ogni cambio di
  profilo e con "Test connessione" (accesso di amministrazione; `GetAccount` su se stesso per
  `zimbraIsAdminAccount` / `zimbraIsDelegatedAdminAccount`; `GetAllEffectiveRights` per i
  domini di un delegato; accesso utente se quello di amministrazione è rifiutato). Non ancora
  verificato su un server reale.
  - Badge del ruolo nella barra in alto, con i domini e l'ora del controllo nel suggerimento.
  - Il profilo conserva il ruolo trovato; "Accesso amministratore" non si spunta più a mano:
    il modulo mostra il ruolo, in sola lettura.
  - A un amministratore delegato Salute, Code di posta e Storico spiegano perché sono
    riservate agli amministratori globali, e lo dicono anche i riquadri della Panoramica.
  - `diamante whoami --profile NOME [--json]`: ruolo, diritti per tipo di oggetto e passi
    con cui sono stati trovati, senza segreti; anche `profile test` salva il ruolo e
    `profile list` lo mostra.
- **Ricerche inverse** (M19), una nuova pagina in Utenti e gruppi e `diamante reverse`:
  partendo da una persona, quattro risposte in quattro schede, in sola lettura. Non ancora
  verificato su un server reale.
  - *Può aprire*: i diritti della persona o delle liste di cui fa parte (`GetGrants`,
    beneficiario con `all=1`) e le cartelle condivise con lei. Nessuna richiesta elenca le
    condivisioni ricevute da un account, quindi si interrogano una per una le caselle del suo
    dominio (o di tutti i domini, su richiesta) (`GetShareInfo` con `owner`), tenendo le
    condivisioni per la persona, un alias, una delle sue liste, il suo dominio, tutti gli
    utenti o il pubblico. Avanzamento e Ferma: un giro fermato conserva ciò che ha trovato e
    dice che l'elenco è parziale; le caselle illeggibili vengono contate.
  - *Può inviare per*: le concessioni `sendAs` / `sendOnBehalfOf` tra quei diritti.
  - *Inoltrata da*: account e risorse il cui inoltro (impostato dall'utente, o nascosto e
    impostato da un amministratore) punta alla persona o a un alias (`SearchDirectory`).
  - *Compare in*: liste (anche annidate, con la lista da cui passa), alias, liste di cui la
    persona è proprietaria, risorse di cui è il contatto.
  - Il tasto destro apre la scheda dell'account, della lista o della risorsa, oppure ripete
    le ricerche su un'altra persona; Trova e Chi ha accesso offrono "Ricerche inverse su
    questa persona".
  - `diamante reverse all|access|send|forward|appear NOME --profile P [--all-domains]
    [--no-shares] [--json]`.

- **Scheda persona** (M19): la scheda dell'account, aperta anche dalla ricerca in alto, ora
  mostra la persona anche dall'altro lato. Non ancora verificato su un server reale.
  - Nuova scheda *Vista dall'altro lato*: cosa può aprire la persona, per chi può inviare,
    chi le inoltra la posta e dove compare (le ricerche inverse), letta insieme alla scheda.
    Le cartelle condivise con lei si cercano solo con "Trova le cartelle condivise con questa
    persona" (ogni casella del dominio, o di ogni dominio), con avanzamento e Ferma.
  - *Apri casella* nella barra delle azioni porta alla pagina Casella, che chiede modalità
    scrittura e conferma come prima (accesso delegato).
  - *Mostra le sessioni aperte* in Stato e accesso: lette su richiesta (`GetSessions` elenca
    ogni sessione del server che risponde; si tengono quelle della persona); solo per
    amministratori globali, a un delegato viene spiegato perché.

### Cambiato
- **Scelta del profilo** (M19): il profilo attivo si cambia solo da Menu → Profili. La barra
  in alto ne mostra il nome (account e server nel suggerimento) al posto di una tendina;
  Menu → Profili segna quello attivo (✔ e "attivo") e ha "Usa questo profilo"; modificare un
  profilo non lo rende più attivo; un profilo nella palette dei comandi apre Menu → Profili
  su di esso. Operazioni massive e Confronta mostrano la scelta del profilo solo se ne è
  salvato più di uno.
- Revisione delle pagine (M19), una alla volta con schermate prima/dopo:
  - Panoramica: le azioni rapide sono raggruppate per sezione della barra laterale
    (Monitoraggio, Utenti e gruppi, Caselle e calendari, Amministrazione), con il nome della
    sezione prima dei pulsanti; i titoli di Preferiti, Usati di recente e Attività sono su
    una riga.
  - Account: una pagina vuota mostra come iniziare e gli account aperti di recente (prima i
    preferiti, ★; doppio clic o Invio ne apre uno) invece di una scheda vuota con i pulsanti
    a mezz'aria; le azioni compaiono con l'account. "Simulazione" e un breve avviso di sola
    lettura (testo completo nel suggerimento) sono in fondo alla pagina; i Risultati
    compaiono solo dopo l'esecuzione di un piano, con Svuota.
  - Liste di distribuzione e Risorse: lo stesso pannello iniziale (liste / risorse recenti),
    barra di scrittura in fondo e risultati su richiesta; le intestazioni della tabella delle
    risorse si leggono anche prima di elencare qualcosa.
  - Code di posta: le azioni sui messaggi selezionati stanno su una riga con le pagine, sotto
    "Sui messaggi selezionati:", e Flush (l'intera coda) è a parte; la barra di scrittura è in
    fondo.
  - Accessi e blocchi: Simulazione e l'avviso di sola lettura passano dall'alto alla barra di
    scrittura in fondo; i Risultati compaiono su richiesta; il filtro dice cosa filtra.
  - Salute: prima della prima lettura ogni riquadro dice "Non ancora letto." nel carattere
    normale e il suggerimento "premi Aggiorna" è nella riga di stato (sparisce dopo la prima
    lettura).
  - Storico: i comandi sono su due righe, "Mostra: … Periodo: …" e registrazione.
  - Doctor: la spiegazione del risultato selezionato è in un riquadro "Spiegazione", nel
    carattere normale, con un segnaposto se non è selezionato nulla.
  - Onboarding: Simulazione e l'avviso di sola lettura passano dal modulo alla barra di
    scrittura in fondo; i Risultati compaiono su richiesta.
  - Operazioni massive: il piano di ogni scheda è in un riquadro "Piani da applicare" che dice
    cosa vi comparirà, con Simulazione e Applica sotto; i campi di Clona account sono
    allineati in un modulo.
  - Firme: Simulazione e l'avviso di sola lettura passano alla barra di scrittura in fondo; il
    suggerimento per iniziare è nella riga di stato e come segnaposto dei Dettagli.
  - Casella: l'avviso di sola lettura è breve e accanto ad Apri (testo completo nel
    suggerimento), una riga in meno; la ricerca si attiva quando una casella è aperta; il
    suggerimento per iniziare è il segnaposto dell'anteprima.
  - Sorveglianza: Avvia, Ferma, lo stato e il breve avviso di sola lettura sono su una riga
    (testo completo nel suggerimento); il suggerimento per iniziare è il segnaposto
    dell'elenco eventi, non più un finto primo evento.
  - Agende: "Indirizzi separati da virgole, spazi o a capo" è il segnaposto (e suggerimento)
    di Persone, non una nota accanto al pulsante; le colonne degli "Orari liberi comuni" sono
    larghe quanto le intestazioni.
  - Confronta: il periodo degli eventi (Da, A, calendari) è su una riga propria, mostrata solo
    per "Eventi di calendario"; le date non sono più tagliate.
  - Domini e classi di servizio: le colonne sono larghe quanto le intestazioni, l'elenco è più
    largo della scheda, e una scheda vuota parte dall'alto con i domini / le classi di
    servizio aperti di recente (il pannello iniziale di ogni scheda resta in alto quando
    l'elenco è vuoto).
  - Chi ha accesso, Ricerche inverse, Trova: il filtro dei risultati è a destra delle opzioni
    di ricerca (o della ricerca), non più su una riga propria. Chi ha accesso mostra
    "Cartella:" solo per la cartella di un account e "Mostra i membri delle liste" solo per
    una lista (nascosto, non più solo disattivato). Anche la scheda "Ricerche inverse" della
    persona ha il filtro a destra.
  - Report: le caselle dominio e giorni sono corte; "Giorni senza accesso" e "Anche i permessi
    su ogni casella" compaiono solo per il report a cui servono; la nota sulla privacy è sulla
    riga dei pulsanti; la barra di avanzamento compare con il primo Genera e il riquadro
    "Ultimo report generato" quando ce n'è uno.

### Corretto
- I badge della barra in alto ("Ruolo da controllare", "SOLA LETTURA"…) erano tagliati nelle
  finestre larghe circa 1200 pixel: ora restano interi e si restringe la casella di ricerca.

## [1.1.0] - 2026-12-10 — M18 release per ogni sistema operativo

### Aggiunto
- Release per **Linux** e **macOS** accanto a Windows, costruite dal workflow pubblico sui tag
  di versione, ognuna con interfaccia grafica e riga di comando:
  - Linux x86_64: `Diamante-<versione>-linux-x86_64.AppImage` (glibc 2.35+). La riga di
    comando è lo stesso file avviato da un link chiamato `diamante-cli` o con `--cli`.
  - macOS Apple Silicon: `Diamante-<versione>-macos-arm64.zip` con `Diamante.app`; la riga di
    comando è `Diamante.app/Contents/MacOS/diamante-cli`.
  - Un solo `SHA256SUMS.txt` per tutti i file della release.
  - Niente è firmato (scelta del manutentore): il README spiega come aprire i file su ogni
    sistema.
- Modalità portable su Linux e macOS: `portable.flag` accanto all'`.AppImage` o a
  `Diamante.app`.
- "Run workflow" del workflow di release: una build di prova dei tre sistemi che non pubblica
  nulla.
- Chiudere e svuotare (chiesto dopo le prime prove su un server reale):
  - Casella: **Chiudi casella** termina la sessione delegata in Diamante (il token viene
    dimenticato) e svuota cartelle, messaggi, anteprima e la casella dell'account; il registro
    attività lo annota. Anche chiudere la finestra o cambiare profilo la termina.
  - Schede degli oggetti (account, lista, risorsa, dominio, classe di servizio): un pulsante
    **✕ Chiudi** svuota la scheda e la casella del nome.
  - Panoramica: tasto destro su Preferiti o Usati di recente per aprire o togliere un oggetto
    (anche con il tasto Canc); pulsanti **Svuota** per Usati di recente e per il registro
    attività (il log di audit non viene mai toccato). Sul server non cambia nulla.

### Cambiato
- Gli strumenti AppImage si scaricano a versioni fisse (appimagetool 1.9.1, runtime 20251108)
  e si controllano con le impronte SHA-256 prima dell'uso.
- Controllo della documentazione (10/12/2026) rispetto ai changelog ufficiali di Carbonio
  26.06.0 e 26.09.0: nessuna modifica al codice, perché nulla di ciò che annunciano è
  documentato nel riferimento delle API SOAP, ancora 4.36.3 (generato il 17/09/2026).
  Registrati come punti aperti:
  - Quota: la 26.09 toglie "the legacy V1 quota APIs" e gli attributi di quota aggregata a
    favore di un modello V2 unificato; la 26.06 toglie le impostazioni di quota della classe di
    servizio (CO-3478) e allinea le risposte delle API di quota (CO-3179). Il riferimento
    elenca ancora `GetQuotaUsage`, invariata e non deprecata, e non documenta richieste di quota
    V2. Diamante regge già un suo errore: `check quota` diventa UNKNOWN con i domini non
    leggibili (coperto da un nuovo test), lo Storico registra l'errore, il report delle quote
    lo elenca, la scheda del dominio lo mostra (punto aperto 30).
  - Autenticazione a due fattori: dalla 26.06 `AuthRequest` non può più saltare il secondo
    fattore (CO-3809). Un account con la 2FA attiva non può accedere a Diamante; l'errore è
    mostrato come "autenticazione a due fattori, non ancora supportata" (punto aperto 2).
  - Il libero/occupato senza autenticazione è spento dalla 26.09: Diamante lo chiede sempre da
    collegato, quindi non cambia nulla.
- Workflow di release: `actions/upload-artifact` v4 → v7 e `actions/download-artifact`
  v4 → v8, che girano su Node.js 24 (GitHub abbandona Node.js 20 sui suoi runner; la build di
  prova della 1.1.0 lo segnalava). Stessi parametri; checkout v5 e setup-python v6 girano già
  su Node.js 24.
- Workflow di release: a una release scritta e pubblicata dal sito di GitHub (che crea il tag)
  ora vengono aggiunti i file costruiti, con "Diamante <tag>" come titolo se manca; prima il
  workflow cercava di creare di nuovo la stessa release e falliva.
- Le note di release vengono solo da questo file (`tools/release_notes.py`), mai da quelle
  generate da GitHub, e il workflow rifiuta note che contengono un link a una sessione di
  Claude; anche i messaggi di commit non portano più quel link.
  Le note sono scritte in UTF-8 su ogni sistema (la tabella codici della console del runner
  Windows non riusciva a stamparle e aveva fermato il primo tentativo).

## [1.0.0] - 2026-12-10 — M17 strumenti quotidiani per il servizio IT

### Aggiunto
- M17, passo 17a — ricerca mentre scrivi: la casella in alto cerca account, liste, alias,
  risorse e domini nella directory (profili amministratore) dopo tre caratteri, accanto agli
  oggetti recenti corrispondenti; scegliere un risultato lo apre (la scheda dell'account, la
  destinazione di un alias; liste, domini e risorse per ora in Trova). La ricerca di un
  amministratore di dominio lascia fuori i domini da sola. Sola lettura; non ancora verificato
  su un server reale.
- M17, passo 17b — ogni tabella si può esportare dal menu del tasto destro in Excel (XLSX) o
  CSV, esattamente come mostrata: solo le righe che passano il filtro, gruppi conservati
  (richiudibili in Excel). Le celle sono sempre testo, quindi i dati del server non possono mai
  essere eseguiti come formule. Solo in locale.
- M17, passo 17c — nuova pagina **Liste di distribuzione**: una scheda con membri (filtro;
  incolla molti indirizzi insieme per aggiungerli o toglierli), alias, proprietà (nome
  visualizzato, descrizione, note, Rispondi a, messaggio di condivisione ai nuovi membri),
  proprietari (solo mostrati) e ogni attributo; crea ed elimina liste. Ogni modifica è
  confermata passo per passo, con simulazione, modalità scrittura e log di audit (membri e
  alias di una lista eliminata restano nel log). Le liste aperte ovunque in Diamante si aprono
  nella loro scheda. Va attivata nel profilo. Non ancora verificato su un server reale.
- M17, passo 17d — tre nuove schede nella scheda account: **Risposta automatica** (sì/no, date
  di inizio e fine facoltative, risposta diversa per i mittenti esterni), **Inoltro** (quello
  dell'utente, copia locale, inoltro nascosto impostato dagli amministratori) e **Diritti di
  invio** (chi può inviare come / per conto dell'account; concedi e togli). Nuove richieste
  `GrantRight` e `RevokeRight`. Un badge dice quando la risposta automatica è attiva. Ogni
  modifica è un piano con conferma, simulazione, modalità scrittura e log di audit. I nomi dei
  diritti seguono Zimbra e non sono ancora verificati su un server reale (punto aperto 22).
- M17, passo 17e — nuova pagina **Risorse**: una scheda per sale e attrezzature con regole di
  prenotazione (accettazione automatica, rifiuto se occupata, rifiuto delle riunioni
  ricorrenti, conflitti ammessi), luogo (capienza, sede, edificio, piano, stanza), contatto e
  ogni attributo; elenca le risorse di un dominio, creale (mai con una password) ed eliminale
  (tipo, proprietà e alias conservati nel log di audit). Chi può prenotare è solo mostrato
  (punto aperto 23). Nuove richieste `GetAllCalendarResources`, `GetCalendarResource`,
  `CreateCalendarResource`, `ModifyCalendarResource`, `DeleteCalendarResource`.
- M17, passo 17e — nuova scheda **Accesso** nella scheda account (es. caselle condivise come
  office@): chi può aprire la casella o quali cartelle, con il livello in parole (legge, legge
  e modifica, gestisce); dai accesso a un utente o a un gruppo su tutta la casella o su una
  cartella e toglilo, con l'accesso delegato registrato. Se le sottocartelle seguano una
  concessione non è documentato (punto aperto 24).
- Ogni modifica di 17e è un piano con conferma, simulazione, modalità scrittura e log di audit;
  risorse e liste si aprono nelle loro schede dalla ricerca, dai recenti e da Trova. Richieste
  controllate sul riferimento API 4.36.3; non ancora verificato su un server reale.
- M17, passo 17f — nuova pagina **Onboarding** (gruppo "Utenti e gruppi") e comando
  `diamante onboard`: un nuovo dipendente da un modello, in un solo piano da confermare. Un
  modello contiene il dominio, lo schema dell'indirizzo da nome e cognome (minuscole, senza
  accenti né apostrofi, es. `{given}.{surname}`, `{g}{surname}`), gli schemi degli alias, la
  classe di servizio, le liste, attributi fissi (stesse regole delle Operazioni massive: mai
  attributi segreti, di sistema o di identità personale), se serve una nuova password al primo
  accesso, una firma istituzionale (scritta con l'accesso delegato registrato alla nuova
  casella) e l'accesso a caselle condivise (es. office@, con il livello). Il piano: crea
  l'account, aggiunge gli alias, lo mette nelle liste, crea la firma, dà accesso alle caselle
  condivise; prima di pianificare si controlla che indirizzo e alias siano liberi. La password
  è generata, mostrata una volta e mai salvata. I modelli si salvano su questo computer per
  profilo (`<config>/onboarding/<id profilo>.json`, mai segreti) e si possono esportare e
  importare in JSON per condividerli con i colleghi. Nessuna nuova richiesta; non ancora
  verificato su un server reale (una casella aperta con l'accesso delegato appena creata, punto
  aperto 25).
- M17, passo 17g — nuova pagina **Accessi e blocchi** (gruppo "Utenti e gruppi") e comando
  `diamante logins locked|expiring|inactive|sessions|end-sessions`: account bloccati per
  accessi falliti (ancora bloccati, fino a quando, o blocco già finito), accessi falliti
  registrati, password scadute o in scadenza, account mai usati e senza accessi da N giorni
  (nuova soglia "giorni di inattività", 90) e le sessioni aperte (web/SOAP, IMAP,
  amministrazione) del server che risponde (`GetSessions`). Tasto destro su un account per
  aprirne la scheda, sbloccarlo o chiudere le sue sessioni web.
- 17g — **Sblocca** (pagina, scheda account, `diamante account unlock`) ora riporta lo stato ad
  attivo *e* cancella gli accessi falliti e l'ora del blocco
  (`zimbraPasswordLockoutFailureTime`, `zimbraPasswordLockoutLockedTime`), riletti subito prima
  di pianificare; non si pianifica nulla se l'account è già attivo e senza accessi falliti. Non
  ancora verificato su un server reale (punto aperto 26).
- 17g — **Chiudi le sessioni web** di un utente con l'accesso delegato registrato (`EndSession`
  con `all=1`); i client IMAP/POP possono restare collegati; non ancora verificato su un server
  reale (punto aperto 27). Ogni modifica è un piano con conferma, simulazione, modalità
  scrittura e log di audit.
- 17g — la scheda "Stato e accesso" dell'account comincia con gli accessi in parole: ultimo
  accesso (stima approssimativa), cambio e scadenza della password, regola sugli accessi
  falliti (dalla classe di servizio), accessi falliti registrati e blocco.
- 17g — nuovo controllo di monitoraggio `diamante check lockouts [--warn N --crit N]`: numero
  di account con un blocco ancora in corso (soglie del profilo `lockout_warn` 1 e
  `lockout_crit` 10). Nuove richieste `GetSessions` (urn:zimbraAdmin) e `EndSession`
  (urn:zimbraAccount).
- 17g, controllo della documentazione: il riferimento delle API SOAP è ancora 4.36.3 e ogni
  richiesta usata da Diamante c'è ancora; il riferimento degli attributi (dati 5.5.0) segna
  `zimbraLastLogonTimestamp` come effimero e "a rough estimate"; con Carbonio 26.03 "Ultimo
  accesso" del pannello mostra il vero ultimo accesso, la 26.06 tiene separate le sessioni web
  e di amministrazione. Nessun cambiamento rompe una funzione esistente.
- M17, passo 17h — nuova pagina **Domini e classi di servizio** (gruppo "Amministrazione"), in
  sola lettura, con due schede. **Domini**: ogni dominio con il suo stato (in parole), gli
  account per classe di servizio rispetto ai limiti (`zimbraDomainMaxAccounts` e
  `zimbraDomainCOSMaxAccounts`, "vicino al limite" / "al limite" in parole), la classe di
  servizio predefinita (del dominio o del server), i domini alias, e una scheda con
  impostazioni, account e limiti, caselle più piene e ogni attributo. **Classi di servizio**:
  ognuna con quanti account la usano e di quali domini è la predefinita; una scheda con le sue
  regole (password, blocco, durate, sincronizzazione mobile), chi la usa (account per dominio e,
  su richiesta, gli account stessi, anche quelli che la ricevono dal dominio) e ogni attributo.
  Domini e classi di servizio aperti dalla ricerca, dai recenti o da Trova ora si aprono nella
  loro scheda (Trova resta il ripiego se la pagina è spenta).
- 17h — comandi `diamante domains list|show` e `diamante cos list|show|usage` (`--json`;
  `cos usage --accounts` elenca gli account) e il controllo di monitoraggio
  `diamante check domain-limits [--warn N --crit N]`: la percentuale più alta di un limite di
  account in uso (nuove soglie del profilo `domain_limit_warn_pct` 85 e
  `domain_limit_crit_pct` 95; UNKNOWN se non si è potuto contare un dominio con un limite).
  Nuove richieste `CountAccount` e `GetDomain`.
  Non ancora verificato su un server reale (punti aperti 30–31).
- 17h, controllo della documentazione: il riferimento delle API SOAP è ancora 4.36.3. Il
  riferimento degli attributi segna `zimbraMailQuota`, `zimbraMailDomainQuota`, gli attributi di
  quota aggregata del dominio e `zimbraDomainAdminMaxMailQuota` come deprecati dalla 26.9.0, "in
  favor of the new unified quota management system": Carbonio 26.06 ha introdotto una quota
  unica per posta, file e chat, e la 26.09 ha tolto le API di quota "V1". Diamante non scrive
  mai questi attributi; le schede li segnano "deprecato" se impostati. Se `GetQuotaUsage`
  (Salute, `check quota`, Storico e previsione, il report delle quote) risponda ancora sulla
  26.09 non è documentato: non è cambiato nulla, la scheda del dominio ne mostra l'errore
  invece di fallire (punto aperto 30).

### Corretto
- La password generata di un nuovo account (o di un reset) ora è mostrata appena riesce il passo
  dell'account, anche se un passo successivo dello stesso piano fallisce (interfaccia e riga di
  comando); prima andava persa.

### Cambiato
- README (inglese e italiano) riorganizzato: funzioni raggruppate come nella barra laterale, un
  riassunto "sicuro per progetto", esempi della riga di comando in sezioni richiudibili, e la
  parte italiana riportata al pari di quella inglese.

## [0.17.0] - 2026-12-09 — M16 interfaccia moderna e accessibile (Qt)

### Cambiato
- `diamante-gui` (e `Diamante.exe`) ora aprono la nuova interfaccia Qt (PySide6-Essentials):
  barra laterale a gruppi, Panoramica, schede degli oggetti, menu del tasto destro, ricerca
  globale, palette dei comandi, temi WCAG AA. Ogni sezione vi funziona con lo stesso percorso
  sicuro di prima (modalità scrittura, conferma di ogni modifica, simulazione, log di audit).
  Non ancora verificato su un server reale.
- La build Windows contiene Qt invece di Tk; quella della riga di comando non contiene ancora
  codice grafico. `tools/build.py` avvia anche l'eseguibile grafico in una prova rapida
  (`Diamante --smoke-test`: fuori schermo, configurazione vuota, nessun server contattato).
- Panoramica: le azioni rapide vanno a capo in una griglia, quindi le etichette non sono mai
  tagliate quando ogni modulo è attivo.

### Rimosso
- L'interfaccia CustomTkinter (`diamante/gui/`, i `gui.py` dei moduli) e la dipendenza
  `customtkinter`; il comando di anteprima `diamante-qt` (usa `diamante-gui`).

### Aggiunto
- M16, primo passo: nuova interfaccia Qt (PySide6-Essentials). Navigazione laterale, scelta del
  profilo, badge TLS e modalità scrittura con icona e parole, temi chiaro / scuro / alto
  contrasto / come il sistema (l'alto contrasto del sistema vince sempre; contrasto WCAG AA di
  ogni coppia di testo controllato da un test), focus da tastiera visibile, nomi accessibili,
  modulo del profilo e procedura del primo avvio, finestra di conferma, impostazioni e
  informazioni. Palette dei comandi (Ctrl+K), Ctrl+1…9 per saltare a una sezione, sezioni
  preferite (mostrate per prime) e oggetti usati di recente per profilo (solo nomi,
  `<config>/recents/<id profilo>.json`).
- Tema "sistema" (segue il sistema operativo) per profili e impostazioni.
- M16, passo 16c1 — struttura professionale dell'interfaccia Qt: barra laterale a gruppi
  richiudibili (Monitoraggio, Utenti e gruppi, Caselle e calendari, Amministrazione; lo stato
  aperto/chiuso è ricordato, i preferiti hanno un gruppo proprio); pagina Panoramica con
  riquadri di stato (server, servizi, code, quote), azioni rapide, preferiti, oggetti recenti e
  attività; ricerca globale (Ctrl+F); menu per profili, impostazioni e informazioni. Gli account
  sono mostrati come scheda: badge di stato, menu Stato, reset password e offboarding, schede
  Generale (attributi filtrabili), Alias, Liste e Stato e accesso. Ogni tabella ha un menu del
  tasto destro (copia le righe, copia tutta la tabella, più le azioni della pagina; quelle che
  cambiano Carbonio chiedono sempre conferma) e Ctrl+C.
- M16, passo 16c2 — firme, casella, sorveglianza e agende nell'interfaccia Qt. Firme: editor
  HTML e testo in schede, i tre passi (anteprima, controlla le caselle, applica) su una barra,
  risultati per account in una tabella. Casella: cartelle, messaggi e anteprima affiancati,
  esportazione dal menu del tasto destro, caselle delegate in "usati di recente". Sorveglianza:
  badge di stato e registro eventi; si ferma quando la finestra si chiude o cambia il profilo.
  Agende: selettori di data e ora, la griglia libero/occupato accanto a una tabella copiabile
  degli orari liberi comuni. Aprire la casella di un altro e ogni modifica alle firme chiedono
  sempre conferma e sono registrate.
- M16, passo 16c3 — chi ha accesso, trova, Doctor e report di audit nell'interfaccia Qt: ora vi
  funziona ogni sezione. I risultati sono raggruppati in righe espandibili; i problemi (diritti
  negati, conflitti, cicli, risultati critici) sono scritti a parole e colorati. Il tasto destro
  collega le sezioni: apri la scheda di una persona, vedi chi ha accesso, mostra l'albero di una
  lista. I report mostrano l'avanzamento, si possono annullare, elencano i file scritti e ne
  aprono la cartella.
- M16, secondo passo: salute, code di posta, account, operazioni massive, confronto e storico ora
  funzionano nell'interfaccia Qt, con lo stesso percorso sicuro della vecchia (modalità
  scrittura, conferma con ogni modifica, simulazione forzata sui profili in sola lettura, log di
  audit, segreti oscurati dagli errori). I grafici dello storico sono disegnati con QPainter: le
  serie si distinguono per colore e tratteggio, sono nominate in una legenda, e gli stessi numeri
  sono nella tabella e nella descrizione accessibile del grafico. Gli account aperti e gli
  oggetti confrontati finiscono in "usati di recente".

## [0.16.0] - 2026-12-07 — M15 operazioni massive

### Aggiunto
- Modulo Operazioni massive (profili amministratore, modalità scrittura). Ogni modifica è un
  piano mostrato per intero, con conferma, simulazione, modalità scrittura sul profilo che
  riceve e log di audit.
  - Allineamento granulare: un'origine e uno o più destinatari (account, classi di servizio,
    liste di distribuzione, condivisioni di calendari), anche su un altro profilo. Scegli
    attributi interi, singoli valori di attributi multipli, singoli alias, appartenenze a liste,
    membri di liste, singole condivisioni, o tutte le differenze di una sezione. Gli account sono
    letti solo con i valori propri (`applyCos=0`): ciò che viene dalla classe di servizio non è
    mai copiato; la classe si abbina per nome sul server del destinatario. Gli alias vengono
    spostati sullo stesso server (un indirizzo non può essere di due account). Le condivisioni di
    calendari si danno o tolgono sulla cartella del destinatario con lo stesso percorso, con
    l'accesso delegato registrato.
  - Clona un account: un nuovo account con classe di servizio, liste e attributi di un modello
    (tutti o quelli scelti), più i nomi propri; password generata facoltativa, mostrata una volta.
  - CSV massivo: una riga per account (`account`, colonne di attributi, `nome[]` per più valori,
    `cos`, `+alias`/`-alias`, `+liste`/`-liste`); cella vuota = invariato, `(empty)` = togli;
    anteprima riga per riga, una riga che fallisce non ferma le altre.
  - Elenco di divieti invece di un elenco di permessi: gli attributi di identità, di sistema e
    segreti non si scrivono mai; quelli di identità personale (nomi, identità del mittente) non si
    copiano mai.
- `diamante bulk align|clone|csv|template`; scheda "Operazioni massive" (Allinea, Clona account,
  CSV).
- Richieste: `ModifyCos`, `ModifyDistributionList` (urn:zimbraAdmin), `FolderAction` `grant` /
  `!grant` (urn:zimbraMail); ora si leggono `folderId` / `granteeId` di `GetShareInfo`.

### Non fatto
- I proprietari delle liste si confrontano ma non si cambiano: nessuna richiesta di
  amministrazione documentata lo fa (punto aperto 19).

## [0.15.0] - 2026-12-07 — M14 storico

### Aggiunto
- Modulo Storico (profili amministratore; il server viene solo letto): servizi, code di posta (per
  MTA e per coda) e quota di ogni casella con quota finita, registrati in un file SQLite locale per
  profilo (`<config>/history/<id profilo>.sqlite3`; quota una volta al giorno per casella),
  ripulito dopo il periodo di conservazione del profilo (400 giorni in partenza).
  `GetServiceStatus`, `GetAllServers`, `GetMailQueueInfo`, `GetAllDomains`, `GetQuotaUsage` (ogni
  pagina, `sortBy=totalUsed`).
- Previsione della quota: una retta ai minimi quadrati sulle letture recenti (almeno 3 in 2 giorni)
  dà la crescita al giorno e il giorno stimato in cui ogni casella raggiunge la quota.
- `diamante history record|show|forecast|prune|info` (`record` è pensato per un'attività
  pianificata) e `diamante check forecast` (caselle piene entro N giorni, dallo storico locale;
  `--record` legge prima il server; uno storico vecchio dà UNKNOWN).
- Scheda "Storico": code, servizi e quote su 1–365 giorni, grafici a linee disegnati sul canvas
  (serie distinte da tratteggio e legenda, non solo dal colore), gli stessi numeri in tabella,
  "Registra ora" e registrazione automatica mentre la scheda è aperta.
- Profilo: conservazione dello storico e soglie della previsione (giorni), anche nel modulo.

## [0.14.0] - 2026-12-07 — M13 Doctor

### Aggiunto
- Modulo Doctor (sola lettura): ogni risultato ha una gravità in parole (OK, INFO, WARNING,
  CRITICAL), un dettaglio di una riga e una spiegazione del perché conta.
  - Directory (amministratore): inoltri a domini che non sono sul server (e senza copia locale),
    cicli di inoltro, inoltri a indirizzi che nessuno usa, liste vuote, liste senza proprietari,
    account chiusi o bloccati ancora nelle liste, risposte automatiche attive da molto, account mai
    usati, password in scadenza o scadute (`zimbraPasswordMaxAge` ereditato dalla classe di
    servizio), amministratori che non accedono da molto.
  - Accesso (amministratore): diritti posseduti da account chiusi / bloccati o concessi su di essi,
    e cartelle che ancora condividono.
  - Certificato TLS sulle porte utente e amministratore del profilo: giorni alla scadenza e
    attendibilità con le impostazioni TLS del profilo (letto con un breve handshake, senza inviare
    nulla).
  - DNS della posta dei domini con il resolver del computer: MX (e i loro indirizzi), SPF (un solo
    record, `all` finale, limite di ricerche DNS), DMARC (criterio, report), DKIM per i selettori
    salvati nel profilo o dati sulla riga di comando.
  - `diamante doctor run` (`--section`, `--domain`, `--dkim-selector`, `--problems`, `--explain`,
    `--json`, `--export` XLSX/PDF), `diamante doctor selectors` e i controlli di monitoraggio
    `diamante check doctor|cert|dns`.
  - Scheda "Doctor": sezioni, domini, selettori DKIM (salvati nel profilo), solo problemi,
    spiegazione del risultato selezionato, esportazione.
- Profilo: soglie del Doctor in giorni (certificato attenzione/critico, scadenza password, risposta
  automatica, account mai usati, amministratori inattivi) e selettori DKIM, anche nel modulo.
- Dipendenza: `dnspython` (licenza ISC) per i controlli DNS.

## [0.13.0] - 2026-12-07 — M12 ricerca ovunque + liste annidate

### Aggiunto
- Modulo Trova (sola lettura, profili amministratore), riga di comando `diamante find`:
  - `text`: una sola ricerca tra account, liste di distribuzione, alias e risorse (indirizzo, alias,
    nome, nome visualizzato, uid), anche di un solo dominio, fino a 1000 risultati. Il testo è
    protetto (RFC 2254) prima di entrare nel filtro LDAP.
  - `owner`: di chi è questo indirizzo: gli account, le liste o le risorse che lo usano e le voci
    alias con quel nome; un conflitto (più di un oggetto) e gli alias che non puntano a nulla sono
    segnalati a parole (uscita 1).
  - `conflicts`: indirizzi usati da più di un oggetto e alias orfani, per tutti i domini o uno
    (uscita 1 se trova qualcosa).
  - `tree`: i membri di una lista con le liste annidate aperte, i cicli segnalati e i destinatari
    effettivi (`--recipients`); profondità e dimensione sono limitate.
  - `SearchDirectory`, `GetAllDistributionLists`, `GetDistributionList`.
- Scheda "Trova" con le stesse quattro domande, un filtro e i problemi segnati a parole.

### Cambiato
- CLAUDE.md elenca le fonti ufficiali e le richieste in uso, da ricontrollare a ogni aggiornamento.

## [0.12.0] - 2026-12-07 — M11 chi ha accesso + istantanee

### Aggiunto
- Modulo Chi ha accesso (sola lettura, profili amministratore): per un account (concessioni su di
  esso e sul suo dominio, cartelle che condivide), una lista di distribuzione (concessioni,
  proprietari, membri) o una cartella e le sue sottocartelle (condivisioni): chi, quale diritto o
  permesso di condivisione, su cosa; i diritti negati sono segnati a parole. I gruppi si possono
  espandere in persone, in modo ricorsivo e protetto dai cicli, mostrando la catena delle liste
  annidate ("tramite staff → it"). `GetGrants`, `GetShareInfo`, `GetDistributionList`,
  `GetAllDistributionLists`. `diamante access account|dl|folder`.
- Istantanee: account, classi di servizio, liste e permessi dei calendari salvati in JSON nella
  cartella di configurazione (nessun segreto; gli eventi di calendario non si salvano mai) e
  confrontati in seguito con lo stato attuale: `diamante snapshot save|list|diff` (diff esce con 0
  se invariato, 1 se cambiato), "Salva istantanee" e "Confronta con l'ultima istantanea" nella
  scheda Confronta.

### Cambiato
- La chiave delle impronte dei segreti sta nel portachiavi del sistema (creata al primo uso), così le
  impronte restano confrontabili tra esecuzioni e nelle istantanee; se nessun portachiavi funziona se
  ne usa una valida per il solo processo.

## [0.11.0] - 2026-12-07 — M10 calendari

### Aggiunto
- Modulo Agende (sola lettura): libero/occupato di più persone affiancate (`GetFreeBusy`), una riga
  per persona e un carattere per intervallo con una legenda a parole, e gli orari in cui tutti sono
  liberi; orario di lavoro, intervallo (15/30/60 min), fine settimana, eventi provvisori e durata
  minima sono configurabili. Il tempo senza dati non conta mai come libero. Un profilo amministratore
  legge il libero/occupato con il proprio account sull'endpoint utente (senza accesso delegato).
  `diamante calendar freebusy` (uscita 0 = esiste un orario libero comune, 1 = nessuno).
- Confronta: permessi dei calendari (`GetShareInfo`: quali calendari condivide ogni account, con chi e
  con quali diritti) ed eventi in un intervallo di date (`Search` `types=appointment` con occorrenze
  espanse; riunioni mancanti, in più, spostate o rinominate, abbinate con il loro UID iCalendar). I
  calendari altrui si aprono solo con l'accesso delegato: modalità scrittura, una conferma con ogni
  calendario, una voce di audit ciascuno. `diamante compare calendar|events`.
- Roadmap: allineamento granulare di due o più oggetti confrontati (M15).

## [0.10.0] - 2026-12-07 — M9 confronto

### Aggiunto
- Modulo Confronta (sola lettura, profili amministratore): da due a quattro account, classi di servizio
  o liste di distribuzione affiancati, ognuno letto da qualunque profilo salvato, così lo stesso oggetto
  si può confrontare tra server (`GetAccount`, `GetAccountMembership`, `GetAllCos`, `GetCos`,
  `GetDistributionList`).
- Account: ogni attributo, effettivo (ereditato dalla classe di servizio) o impostato solo sull'account;
  classe di servizio mostrata per nome; alias e appartenenza alle liste (diretta o tramite un'altra
  lista). Liste: impostazioni, membri (a pagine) e proprietari. Classi di servizio: ogni impostazione; i
  valori negati dal server per motivi di permessi sono segnati.
- Attributi di identità e di servizio (ID, nomi, `...Timestamp`) nascosti se non richiesti; gli attributi
  segreti (`userPassword`, chiavi, segreti a due fattori…) sono sostituiti da un'impronta con chiave,
  diversa a ogni esecuzione, appena letti, quindi sono indicati solo come "uguali" / "diversi".
- Scheda grafica: un profilo per oggetto, solo differenze, filtro, copia (Ctrl+C), stato in parole e
  simboli; esportazione in XLSX/PDF.
- `diamante compare account|cos|dl` con `--other-profile`, `--set-only`, `--all`, `--show-hidden`,
  `--json`, `--export`; codice di uscita 0 identici, 1 differenze, 2 errore.
- Roadmap: M10 calendari, M11 "chi ha accesso" e istantanee, M12 interfaccia PySide6.

### Cambiato
- Le colonne dei report accettano un'intestazione letterale (usata per i nomi degli oggetti confrontati).

## [0.9.0] - 2026-12-07 — M8 pacchetti e release

### Aggiunto
- Eseguibili Windows costruiti con PyInstaller da `packaging/diamante.spec`: `Diamante.exe` (interfaccia,
  senza console) e `diamante-cli.exe` (console; stessi comandi di `diamante`), ognuno come file singolo e,
  insieme, in uno zip "onedir" che non estrae nulla in `%TEMP%` all'avvio (preferito dove gira un EDR).
  UPX non è mai usato.
- Risorse di versione Windows generate da `diamante.__version__` (azienda e copyright "Diamante
  contributors", nota sui marchi) da `tools/version_info.py`.
- `tools/build.py`: costruisce entrambe le forme, prova `diamante-cli version`, scrive `SHA256SUMS.txt`.
- Workflow di release: un tag `v*` uguale a `__version__` esegue i test, costruisce e prova gli eseguibili
  e li pubblica con `SHA256SUMS.txt` in una release di GitHub.
- CI: un job Windows costruisce la forma onedir e la prova a ogni push.
- Gruppo di dipendenze facoltativo `build` (`pip install -e .[build]`).

## [0.8.0] - 2026-12-04 — M7 sorveglianza della casella in tempo reale

### Aggiunto
- Modulo Sorveglianza: segue una cartella di una casella con `CreateWaitSet` / `WaitSet` (long-poll) /
  `DestroyWaitSet`; ogni notifica, riconnessione o 5 minuti senza notifiche avviano una ricerca di recupero
  nella cartella per ID decrescente.
- Punto di ripresa per ogni sorveglianza (ultimo ID elaborato + messaggio in corso, scritture atomiche):
  nessun messaggio è elaborato due volte, anche dopo un crash (un messaggio interrotto è segnalato, non
  rielaborato). La prima esecuzione parte dal messaggio più recente (`--backlog N` per includere i
  precedenti).
- Riconnessione con attesa crescente (da 2 s a 5 min); un long-poll scaduto non è un errore.
- Regole incluse (semplici classi nel pacchetto; nulla si carica dall'esterno): `log` (`messages.csv`),
  `export` (EML + PDF + allegati, come il modulo casella) e `pec` (buste e ricevute di posta certificata
  riconosciute da `X-Trasporto` / `X-Ricevuta`; salvati `daticert.xml` e `postacert.eml`;
  `pec-register.csv`). Le regole leggono soltanto la casella e girano isolate: una che fallisce non ferma le
  altre.
- Le celle CSV che un foglio di calcolo eseguirebbe come formule sono neutralizzate; `daticert.xml` con una
  DTD non viene elaborato.
- La casella di un altro utente si sorveglia con l'accesso delegato (profilo amministratore, modalità
  scrittura, conferma, voce di audit).
- Riga di comando: `diamante watch rules|run|status` (`run --once` per le attività pianificate). Scheda
  grafica Sorveglianza.
- `SoapClient.call(timeout=...)` per i long-poll; `RequestTimeout` per i timeout di lettura.

## [0.7.0] - 2026-12-04 — M6 consultazione ed esportazione della casella

### Aggiunto
- Modulo Casella: albero delle cartelle con i conteggi (`GetFolder`), ricerca a pagine con il linguaggio del
  server (`Search`, solo messaggi), anteprima dal MIME originale (`GetMsg raw=1`). Nulla viene mai segnato
  come letto.
- Un profilo utente apre la propria casella. Un profilo amministratore apre quella di un altro solo con
  l'accesso delegato: modalità scrittura, conferma, una voce di audit per ogni apertura.
- Esportazione per messaggio, solo nella cartella scelta: `message.eml` originale, `message.pdf`
  (intestazioni, testo, allegati con dimensione e SHA-256; byte riproducibili) e `attachments/`. I nomi dei
  file sono ripuliti (nomi di dispositivo di Windows, parti di percorso, caratteri riservati) e ogni percorso
  è controllato rispetto alla cartella di esportazione. Ogni esportazione è nel log di audit (account,
  cartella, ID dei messaggi).
- File firmati `.p7m` (CMS SignedData, DER/BER/Base64, firme annidate) e messaggi S/MIME `smime.p7m`:
  l'originale è conservato e il contenuto firmato estratto con un piccolo lettore in puro Python. La firma
  **non** è verificata (il PDF lo dice).
- `SoapClient.fetch`: scaricamento autenticato (cookie `ZM_AUTH_TOKEN`) dell'URL che il server restituisce per
  messaggi grandi o non ASCII; solo https sull'host del profilo, senza reindirizzamenti, con limite di
  dimensione.
- Riga di comando: `diamante mailbox folders|search|export`. Scheda grafica Casella.

## [0.6.0] - 2026-12-04 — M5 firme istituzionali

### Aggiunto
- Modulo Firme (profili amministratore): modelli HTML e/o testo con segnaposto `{{attributo}}` da un elenco
  fisso di attributi documentati (quelli sconosciuti sono rifiutati; i valori sono protetti nei modelli HTML;
  una riga con tutti i segnaposto vuoti viene tolta). Pura sostituzione: nulla viene eseguito.
- Anteprima in sola lettura per account o per dominio (`GetAccount` / `SearchDirectory`; account chiusi
  saltati), salvabile in file. L'anteprima è esattamente ciò che viene inviato.
- Sessioni delegate (`DelegateAuthRequest`) sull'endpoint utente, rinnovate quando il token scade, senza mai
  usare una password. Aprirne una è accesso delegato: modalità scrittura, conferma e una voce di audit per
  casella, anche quando si legge soltanto.
- Decisione e differenze per account (`GetSignatures`, `GetPrefs`): crea, aggiorna, invariata, o *esiste* (una
  firma diversa con lo stesso nome non è mai sovrascritta se non richiesto). A scelta la imposta come
  predefinita per nuovi messaggi e risposte (`ModifyPrefs`).
- Invio con `CreateSignature` / `ModifySignature`, simulazione, una voce di audit per account; un errore su un
  account non ferma gli altri.
- Riga di comando: `diamante signature placeholders|preview|push`. Scheda grafica Firme.

## [0.5.0] - 2026-12-04 — M4 ciclo di vita degli account e offboarding

### Aggiunto
- Modulo Account (profili amministratore): consulta un account (attributi, alias, classe di servizio, liste di
  distribuzione anche indirette) con `GetAccount`, `GetAccountMembership`, `GetAllCos`.
- Modifiche agli account come **piani** costruiti dallo stato attuale, ogni passo con una nota su come tornare
  indietro: crea (`CreateAccount`), modifica un elenco documentato di attributi (`ModifyAccount`),
  blocca/sblocca (`zimbraAccountStatus`), alias (`Add/RemoveAccountAlias`), liste di distribuzione
  (`Add/RemoveDistributionListMember`), reset password (`SetPassword`, con gli avvisi delle regole del server).
- Procedura di offboarding: blocco (locked/closed/maintenance), nascondi dalla GAL, inoltro con o senza copia
  locale, risposta automatica, nota dell'amministratore, rimozione da ogni lista diretta (si cerca l'indirizzo
  esatto del membro, alias compreso) e degli alias. Le appartenenze indirette e dinamiche sono segnalate, non
  cambiate.
- I piani girano passo per passo attraverso il controllo di scrittura: la simulazione percorre gli stessi passi
  senza alcuna richiesta di scrittura; l'esecuzione si ferma al primo errore e segnala i passi successivi come
  non eseguiti; una voce di audit per passo.
- Le password generate (modulo `secrets`) sono mostrate una volta e mai scritte nei log o nel log di audit.
- Riga di comando: `diamante account show|cos|create|set|lock|unlock|alias|lists|password|offboard`.
- Scheda grafica Account con le finestre di offboarding e nuovo account.

### Corretto
- Interfaccia: chiudere una finestra entro circa 200 ms dall'apertura poteva far cadere Tk 9 (Python 3.15 su
  Windows); le finestre ora hanno una classe base comune che rimanda la vera distruzione.

## [0.4.0] - 2026-12-04 — M3 code di posta

### Aggiunto
- Modulo Code di posta (profili amministratore): consulta ogni coda di ogni MTA (`GetMailQueue`) con riassunti
  (motivi, mittenti, domini dei destinatari...), filtri, pagine e riletture forzate.
- Azioni sulla coda **blocca / rilascia / rimetti in coda / elimina** per ID del messaggio (`MailQueueAction`) e
  **flush** di un MTA (`MailQueueFlush`), solo con la modalità scrittura del profilo.
- `diamante.core.writes`: l'unico passaggio per ogni azione di scrittura — rifiuta di inviare se la modalità
  scrittura è spenta, simulazione (non invia nulla, nemmeno un accesso), una voce di audit per azione, comprese
  simulazioni ed errori; le richieste di scrittura non si ripetono mai da sole.
- Finestra di conferma con ogni oggetto che cambierà; il pulsante di conferma resta disattivato finché non si
  spunta "Ho controllato l'elenco".
- Riga di comando: `diamante queue list|show|action|flush` con `--dry-run` e conferma (`--yes` per saltarla negli
  script).

## [0.3.0] - 2026-12-04 — M2 report di audit

### Aggiunto
- Modulo Report di audit (sola lettura, profili amministratore), esportati in XLSX e PDF:
  - **Account inattivi**: nessun accesso da N giorni (90 in partenza) o mai (`SearchDirectory` con
    `zimbraLastLogonTimestamp`; il valore è una stima del server).
  - **Amministratori e concessioni**: amministratori globali e delegati, concessioni dei delegati, concessioni su
    ogni dominio e, a scelta, su ogni casella (`GetGrants`).
  - **Cartelle condivise** di ogni casella (`GetShareInfo`).
  - **Liste di distribuzione**: membri, proprietari e liste per membro (`GetAllDistributionLists`,
    `GetDistributionList`, a pagine).
  - **Quota delle caselle**: spazio usato, quota e percentuale di ogni casella (`GetQuotaUsage`).
- `diamante report inactive|grants|shares|dl|quota --profile NOME [--domain D] [--days N]
  [--include-mailboxes] [--format xlsx,pdf] [--output CARTELLA]`.
- Scheda grafica Report: parametri, formati, cartella, barra di avanzamento e annulla.
- Gli errori su singoli elementi (una casella, una lista) vanno in un foglio "Errori" invece di fermare il report;
  se mancano i diritti già sul primo elemento il report si ferma con un messaggio chiaro.
- XLSX: un foglio per tabella più un foglio "Info", celle tipizzate, filtro automatico, intestazione bloccata; i
  valori del server sono sempre scritti come testo (nessuna iniezione di formule).

### Corretto
- CI: i test grafici vengono saltati invece di fallire se la Tcl del runner non riesce a caricare `init.tcl`
  (a volte su windows-latest di GitHub con Python 3.13).
- CI: azioni aggiornate a `checkout@v5` e `setup-python@v6` (Node 24).

## [0.2.0] - 2026-12-04 — M1 salute e monitoraggio

### Aggiunto
- Modulo Salute (sola lettura, profili amministratore): `CheckHealth`, `GetServiceStatus`, `GetAllServers` (MTA),
  `GetMailQueueInfo` (tutti gli MTA interrogati in parallelo), `GetAllDomains` + `GetQuotaUsage` (per dominio, su
  tutti i server delle caselle, a pagine).
- `diamante check health|services|queue|quota`: una riga in stile Nagios con perfdata, `--json`, codici di uscita
  0/1/2/3; ogni errore è UNKNOWN (3).
- Soglie per profilo (% di quota, messaggi in coda), sostituibili con `--warn/--crit`.
- Scheda grafica Salute: quattro riquadri di stato, aggiornamento manuale e automatico (60 s), thread di lavoro.
- Modulo del profilo: scelta dei moduli e campi delle soglie.
- `SoapClient.fork()` per richieste parallele sicure tra thread che condividono un accesso.

### Cambiato
- I nuovi profili attivano in partenza il modulo `health`.
- La pagina accede una volta prima dei controlli (una password sbagliata non viene riprovata).

## [0.1.0] - 2026-12-04 — M0 struttura iniziale

### Aggiunto
- Struttura del progetto: `pyproject.toml` (hatchling), ruff, pytest, `.gitignore`, licenza MIT.
- `SoapClient`: buste SOAP in JSON, endpoint di amministrazione e utente, token nell'intestazione SOAP, rinnovo del
  token preventivo e a posteriori (un nuovo accesso, un nuovo tentativo), nuovi tentativi sugli errori di connessione
  per le chiamate ripetibili, eccezioni tipizzate dagli errori SOAP.
- `AuthRequest` di account e amministratore; "Test connessione" con `GetVersionInfo` (ripiega su `GetInfo` per gli
  accessi utente se la versione non è esposta).
- Profili di connessione (pydantic) con creazione, modifica, eliminazione, importazione/esportazione senza segreti;
  le importazioni che contengono segreti sono rifiutate.
- Password nel portachiavi del sistema; segreti oscurati nei log e nell'output di debug.
- Modalità TLS per profilo: verifica, bundle CA personalizzato, non sicura (con badge rosso di avviso).
- Log di audit JSONL a cui si può solo aggiungere (pronto per le azioni di scrittura da M3 in poi).
- i18n (italiano predefinito, inglese) e tre temi (chiaro, scuro, alto contrasto).
- Finestra grafica (CustomTkinter): procedura del primo avvio, gestione dei profili, impostazioni, finestra
  Informazioni.
- Riga di comando (`diamante`): `version`, `profile list|add|remove|set-password|export|import|test`, segnaposto
  `check health|queue|quota|services` che restituiscono UNKNOWN (3).
- Aspetto: icona originale a diamante generata da `tools/make_icon.py`, motto e nota sui marchi.
- GitHub Actions: ruff e pytest su Windows e Linux, Python 3.12 e 3.13.
- Documenti: README (EN + IT), ROADMAP, CONTRIBUTING, SECURITY.
