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

Le modifiche importanti di ogni versione, in italiano dalla 1.3.0; le versioni precedenti
sono solo nel [changelog inglese](CHANGELOG.md). Il progetto usa il
[versionamento semantico](https://semver.org/lang/it/).

## [Unreleased]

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
