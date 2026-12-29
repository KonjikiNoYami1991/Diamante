# Roadmap di Diamante

[English](ROADMAP.md) · **Italiano**

Ogni tappa indica l'ambito, le richieste SOAP usate (controllate sul riferimento ufficiale delle
API SOAP di Carbonio prima di scriverle), i diritti necessari, i criteri di accettazione e i test.
Una tappa è finita quando i test passano, ruff è pulito, README e CHANGELOG sono aggiornati e il
commit è approvato.

Riferimenti:
- Guida per sviluppatori / autenticazione: https://docs.zextras.com/carbonio/html/develop/toc.html
- Riferimento API SOAP (controllato: v4.36.3): https://docs.zextras.com/apidoc/api-reference/index.html

## Note dalla documentazione (verificate per M0–M1)

- Endpoint: utente/posta `https://<host>[:<user_port>]/service/soap`, amministrazione
  `https://<host>:<admin_port>/service/admin/soap`. La documentazione non indica porte
  predefinite; il modulo del profilo *suggerisce* soltanto 443 / 6071 (7071 in alternativa).
- Il token viaggia in `Header.context.authToken` (`_jsns: urn:zimbra`). L'intestazione `context`
  non ha una pagina di riferimento: Diamante invia solo `authToken` (più `targetServer` dove la
  pagina di una richiesta lo chiede).
- `AuthResponse.lifetime` è in millisecondi (lo dice la pagina di `GetInfo`).
- I diritti di ogni richiesta non sono documentati oltre "admin auth token required" (solo poche
  pagine dicono "domain admin sufficient"). Diamante quindi li controlla durante l'uso: un errore
  `service.PERM_DENIED` nasconde o disattiva la funzione con un messaggio chiaro.
- Non documentati: il procedimento a due fattori, l'uso del CSRF per client che non sono browser,
  l'uscita via API.

## Punti aperti

I punti da verificare su un server reale leggendo soltanto si controllano con i comandi in
[REAL_SERVER_CHECKS.it.md](REAL_SERVER_CHECKS.it.md).

| # | Argomento | Decisione / stato |
|---|-----------|-------------------|
| 1 | L'`AuthRequest` di amministrazione accetta `name` o `account by=…` | Usa `account by="name"` |
| 2 | 2FA / TOTP | Rimandato; l'errore diventa un chiaro "non ancora supportato" (abbinamento del codice per quanto possibile). Carbonio 26.06 (CO-3809): `AuthRequest` non può più saltare il secondo fattore, quindi un account con la 2FA attiva non può accedere a Diamante. Il riferimento 4.36.3 non documenta alcun campo 2FA in nessuna delle due `AuthRequest` → servono la decisione del manutentore e un procedimento documentato |
| 3 | CSRF | `csrfTokenSecured` non richiesto; solo token nell'intestazione |
| 4 | `targetServer` nell'intestazione JSON (GetQuotaUsage) | Evitato: la quota si legge per dominio con `allServers=1` (documentato) |
| 5 | Diritti esatti di un amministratore delegato per richiesta | Non documentati → riconoscimento durante l'uso. M19: `GetAllEffectiveRights` (beneficiario = l'account stesso) dà i domini e gli oggetti con diritti; l'`AuthResponse` di amministrazione non porta un ruolo, chi non è amministratore riceve `service.PERM_DENIED`; un delegato che non può fare `GetAccount` su se stesso è considerato delegato. Gli elenchi di domini (Domini, Doctor, Report, `check quota\|doctor\|dns\|domain-limits\|forecast`) sono filtrati da Diamante ai domini trovati, con una riga visibile; nessun filtro con diritti su ogni dominio o quando non si sono potuti leggere (allora una riga lo dice); se il server filtri già `GetAllDomains` non è documentato. Verificato su un server reale (SOAP 4.36.6, 15/12/2026): il riconoscimento funziona (`whoami`), e `GetAllDomains` / `GetAllCos` restituiscono già solo i domini e le classi di servizio del delegato; il filtro di Diamante resta come rete di sicurezza |
| 6 | Significato del testo di stato di `GetServiceStatus` ("0 \| 1") | Si assume 1 = attivo (convenzione Zimbra, approvata dal manutentore) → verificare su un server reale |
| 7 | Precisione di `zimbraLastLogonTimestamp` | Documentato come stima approssimativa (aggiornato al massimo ogni `zimbraLastLogonTimestampFrequency`); il report lo dice |
| 8 | `MailQueueAction by="id"`: forma JSON dell'elenco di ID non documentata | ID separati da virgola come testo di `action` (`_content`), approvato dal manutentore → verificare su un server reale |
| 9 | Valori di `field@name` nella ricerca delle code non documentati | I tipi di riepilogo `qs` / attributi `qi` (from, to, fromdomain, todomain, reason, host, addr), approvato dal manutentore → verificare |
| 10 | Unità di `qi@time` / `queue@time` non documentata | Letta come secondi o millisecondi epoch (riconosciuta da sola) → verificare |
| 11 | Inoltro nell'offboarding: come interagiscono `zimbraPrefMailForwardingAddress` e `zimbraPrefMailLocalDeliveryDisabled` non è descritto | Usa la coppia a livello utente (come il client web) → verificare la consegna su un server reale |
| 12 | L'unità di `lifetime` in `DelegateAuthResponse` non è documentata | Come durata del token si usa la `duration` richiesta (secondi) → verificare |
| 13 | Il formato di `content@url` in `GetMsg` raw (messaggi grandi / non ASCII) non è documentato | Scaricato con il cookie `ZM_AUTH_TOKEN`, relativo all'endpoint utente, solo stesso host, approvato dal manutentore → verificare |
| 14 | `/m@d` documentato in secondi epoch; i server derivati da Zimbra inviano millisecondi | Accettati entrambi (riconosciuti da soli) → verificare |
| 15 | L'unità di `WaitSetRequest@timeout` non è documentata | Secondi (60), timeout HTTP di 30 s più lungo; un long-poll scaduto vale "niente di nuovo", approvato dal manutentore → verificare |
| 16 | Intestazioni PEC / struttura di `daticert.xml` vengono dalle regole tecniche della PEC, non da Carbonio | Realizzato come indicato lì → verificare con messaggi veri di più gestori |
| 17 | Libero/occupato con un profilo amministratore | `GetFreeBusy` è una richiesta di posta: Diamante accede con l'account dell'amministratore stesso sull'endpoint utente (stessa password del portachiavi) invece di usare l'accesso delegato; serve un amministratore con una casella → verificare |
| 18 | `zimbraPrefMailForwardingAddress` con più indirizzi | Divisi sulle virgole oltre che come valori multipli → verificare |
| 19 | Cambiare i proprietari di una lista da amministratore | Non documentato (nessuna richiesta di amministrazione, nessun nome di diritto nel riferimento; `DistributionListAction` è per i proprietari stessi) → i proprietari sono mostrati (scheda della lista, 17c), non cambiati; chiedere prima di aggiungerlo |
| 21 | `zimbraHideInGal` / `zimbraMailStatus` sulle liste di distribuzione | Il riferimento degli attributi li elenca per `mailRecipient` e `group`, non per la classe `distributionList` → la scheda li mostra quando il server li restituisce, non li cambia; chiedere prima di aggiungerlo |
| 22 | Nomi dei diritti "invia come" / "invia per conto di" | `GrantRight` / `RevokeRight` vogliono "a system defined right name" ma il riferimento non ne elenca; `sendAs` / `SendOnBehalfOf` compaiono solo nelle note di rilascio (23.4.0) → `sendAs` / `sendOnBehalfOf` come in Zimbra su oggetto `account`, beneficiario `usr` (decisione del manutentore, 17d) → verificare |
| 20 | `FolderAction op="grant"` su un beneficiario che ha già una concessione | Non documentato se sostituisca il diritto → un diritto diverso viene revocato (`!grant`) e concesso di nuovo → verificare |
| 23 | Chi può prenotare una risorsa | Nessun attributo o richiesta del riferimento lo descrive per le risorse (le regole di prenotazione sono `zimbraCalResAutoAccept*` / `AutoDecline*`) → la scheda mostra gli attributi restituiti dal server, Diamante non cambia chi può prenotare; chiedere prima di aggiungerlo |
| 24 | Le sottocartelle seguono una concessione su una cartella (`FolderAction op="grant"`), anche sulla cartella radice (id 1) per l'accesso a "tutta la casella"? | Non documentato → la scheda Accesso concede solo sulla cartella scelta e lo dice → verificare su un server reale |
| 25 | Accesso delegato a una casella subito dopo `CreateAccount` (firma dell'onboarding) | Non documentato se la nuova casella si possa aprire subito con `DelegateAuth` → la firma è il passo dopo account, alias e liste; un errore lascia l'account creato e viene segnalato → verificare su un server reale |
| 26 | Come sbloccare un account bloccato per accessi falliti | La guida di amministrazione dice che lo stato "lockout" "can not be set" e nessuna richiesta di sblocco è documentata → `ModifyAccount` con `zimbraAccountStatus=active` e i due attributi del blocco (`…FailureTime`, `…LockedTime`, entrambi `domainAdminModifiable`) svuotati, come in Zimbra (decisione del manutentore, 17g) → verificare su un server reale |
| 27 | Chiudere le sessioni di un altro utente | Nessuna richiesta di amministrazione nel riferimento; `EndSession` (`all=1`, "clear all web sessions of the user") è inviata con l'accesso delegato, ma "has no effect if called in a <nosession> context" e il contesto SOAP di Diamante non ha un elemento session; IMAP/POP probabilmente non toccati → mostrato come non verificato; verificare su un server reale |
| 28 | `GetSessions`: unità di `cd` / `ld`, e quale server risponde | Non documentato → letti come millisecondi epoch; le sessioni sono quelle del server che risponde alla richiesta di amministrazione (uno solo in un'installazione con più server) → verificare |
| 29 | `zimbraLastLogonTimestamp` è effimero | Il riferimento degli attributi lo segna "ephemeral": con un archivio effimero diverso da LDAP può mancare da `SearchDirectory` → lì "mai entrato" può essere sbagliato; la pagina dice che è una stima → verificare |
| 30 | Quota unificata (Carbonio 26.06) e `GetQuotaUsage` | Attributi di quota (`zimbraMailQuota`, quota aggregata del dominio…) deprecati dalla 26.9.0; la 26.09 "removed the legacy V1 quota APIs" senza nominarle, e `GetQuotaUsage` è ancora nel riferimento 4.36.3. Salute, `check quota`, Storico/previsione e la scheda del dominio la usano ancora, senza modifiche; la scheda del dominio ne mostra l'errore se fallisce → verificare su 26.09+, poi chiedere al manutentore prima di adattare (l'attributo/API della nuova quota non è ancora documentato). Ricontrollato il 10/12/2026: il changelog 26.09.0 dice che le integrazioni che usano le API V1 o gli attributi di quota aggregata "must be migrated to V2"; la 26.06.0 toglie le impostazioni di quota della classe di servizio (CO-3478) e allinea le risposte delle API di quota (CO-3179); il riferimento 4.36.3 (generato il 17/09/2026) elenca ancora `GetQuotaUsage` invariata, non deprecata, senza richieste V2 → ancora nulla verso cui migrare; un errore è già mostrato come UNKNOWN / errore, mai come "nessun problema"; server reale 15/12/2026 (Carbonio 26.9, SOAP 4.36.6, un servizio in hosting): `GetQuotaUsage` risponde ancora ma dà `limit` 0 per ogni account, mentre una classe di servizio ha ancora `zimbraMailQuota` (25 GB) e il fornitore dice che ogni account mantiene lo spazio contrattuale come unica quota unificata → la quota unificata non si vede con `GetQuotaUsage`; `check quota` e Salute dicono "illimitata, o la quota unificata" e rimandano alle schede che la mostrano. In attesa di una richiesta di quota V2 documentata; chiedere al manutentore prima di adattare. **Messo da parte il 15/12/2026** (manutentore): quando non c'è un limite Diamante mostra lo spazio usato (caselle più grandi); la quota unificata si legge solo quando Zextras documenta una richiesta. **Documentata da allora (trovata il 22/12/2026)**: non SOAP ma REST, la "Storage Quota API" (https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html, versione 1.0.0-BETA): `GET /admin/quota/accounts/{accountId}` (usato, limite calcolato e sua origine, stato, uso per casella / file / wsc), `GET /admin/quota/cos/{cosId}`, `GET /admin/quota/config/domains/{domainId}`, `GET /admin/quota/domain/report/{domainName}`, e `PUT` / `DELETE /admin/quota/config/{accounts,cos,domains}/{id}`, con il cookie `ZM_ADMIN_AUTH_TOKEN`. Non documentati: la porta e il prefisso pubblici, l'unità dei limiti e il formato del report → **in sola lettura dal 22/12/2026**: scheda "Quota unificata" di account, dominio e classe di servizio (`accounts/quota.py`), indirizzo per profilo (`quota_api_url`, predefinito: porta di amministrazione + percorso documentato). Da confermare su un server reale: porta, percorso, unità, e se 404 significhi "nessun limite". Salute, `check quota` e Storico usano ancora `GetQuotaUsage` (nessun elenco JSON di account documentato). Scrivere la quota: chiedere prima al manutentore |
| 31 | Limiti di account: significato di 0 e degli account che nominano una classe di servizio eliminata | `zimbraDomainMaxAccounts` / `zimbraDomainCOSMaxAccounts` non dicono nulla su 0 → contano solo i limiti positivi (altrimenti "nessun limite"). `CountAccount` decide da sé dove contare un account con uno `zimbraCOSId` vecchio; "chi la usa" elenca solo gli account che nominano una classe esistente o nessuna → verificare su un server reale |

---

## M0 — Struttura, nucleo, aspetto ✅ (v0.1.0)

**Ambito**: struttura del repository, `pyproject.toml`, ruff, pytest, `.gitignore`, i18n (it/en),
3 temi, profili + portachiavi + procedura del primo avvio + "Test connessione", `SoapClient` con
accesso, rinnovo del token, lettura degli errori, segreti oscurati, modalità TLS, GitHub Actions
(lint + test).
**Aspetto**: README con motto e nota sui marchi, finestra Informazioni, icona originale a diamante
(nessun logo altrui).

**SOAP**: `AuthRequest` (urn:zimbraAccount, urn:zimbraAdmin), `GetVersionInfoRequest`
(urn:zimbraAdmin; urn:zimbraAccount), `GetInfoRequest` (`sections="mbox"`, ripiego quando la
versione non è esposta).

**Diritti**: qualunque account (profilo utente) o qualunque amministratore (profilo amministratore).

**Accettazione**
- Un profilo si può creare dalla procedura grafica e dalla riga di comando; la password finisce solo
  nel portachiavi.
- "Test connessione" riporta la versione o un errore preciso (accesso, TLS, rete, diritti, 2FA,
  configurazione).
- Token scaduto → un solo nuovo accesso silenzioso e un nuovo tentativo.
- Nessun segreto nei file dei profili, nelle esportazioni o nei log; le importazioni con segreti sono
  rifiutate.
- Il TLS non sicuro mostra un badge rosso permanente.
- Il percorso della riga di comando non importa moduli grafici.

**Test**: SOAP simulato (responses) per forma delle richieste, token nell'intestazione, rinnovo
preventivo/a posteriori, abbinamento degli errori, errori di trasporto/TLS, nuovi tentativi; segreti
oscurati; profili e importazione/esportazione; portachiavi; log di audit; parità dell'i18n; riga di
comando; prova rapida dell'interfaccia; igiene del repository.

## M1 — Salute e monitoraggio (sola lettura) ✅ (v0.2.0)

**Ambito**: pannello grafico (server, servizi, code, caselle più piene) e
`diamante check health|queue|quota|services --profile NOME [--warn N --crit N] [--json]`, una riga in
stile Nagios, uscita 0/1/2/3. Soglie per profilo modificabili dall'interfaccia (predefinite: quota
85/95 %, coda 100/500 messaggi). Timeout/irraggiungibile → UNKNOWN (3).

**SOAP** (urn:zimbraAdmin): `CheckHealthRequest` (`healthy`), `GetServiceStatusRequest`
(`status{server,service,t}` testo 0/1, `carbonioServicesOnly`), `GetServerStatsRequest`,
`GetAllServersRequest` (`service="mta"` per trovare gli MTA), `GetMailQueueInfoRequest`
(`server{name}` → `queue{name,n}`; server interrogati in parallelo come consiglia la documentazione),
`GetAllDomainsRequest` + `GetQuotaUsageRequest` (`domain`, `allServers=1`, `limit`, `offset`,
`sortBy=percentUsed`; a pagine, si ferma sotto la soglia di attenzione).

**Come funziona**
- health: CRITICAL se `healthy` è 0.
- services: numero di servizi fermi rispetto alle soglie (predefinite attenzione 1 / critico 1);
  nessuno stato restituito → UNKNOWN.
- queue: messaggi totali di ogni MTA rispetto alle soglie del profilo; vince il server peggiore; un MTA
  che non si legge rende UNKNOWN un risultato altrimenti OK.
- quota: account con quota finita pari o sopra la % di attenzione/critica; caselle illimitate ignorate;
  il perfdata `max_pct` riporta sempre la casella più piena.

**Diritti**: amministratore globale. Amministratori delegati: le funzioni che falliscono con
`PERM_DENIED` sono disattivate.

**Accettazione**: ogni controllo dà il codice di uscita giusto su risposte simulate OK/WARN/CRIT/UNKNOWN;
`--json` è leggibile da un programma; il pannello si aggiorna in un thread di lavoro senza bloccarsi.

**Test**: risposte registrate per ogni richiesta; casi limite delle soglie; codici di uscita; code lette in
parallelo con un server che fallisce.

## M2 — Report di audit (sola lettura) ✅ (v0.3.0)

**Ambito**: account inattivi (ultimo accesso più vecchio di N giorni), concessioni/deleghe, condivisioni,
appartenenza alle liste, uso della quota → XLSX (openpyxl) e PDF (reportlab), salvati nella cartella dei
report del profilo. Le esecuzioni lunghe mostrano l'avanzamento e si possono annullare.

**SOAP**: `SearchDirectoryRequest` / `GetAllAccountsRequest` (attributi degli account come l'ultimo accesso —
nomi esatti verificati sul riferimento), `GetGrantsRequest`, `GetShareInfoRequest`,
`GetAllDistributionListsRequest`, `GetDistributionListRequest`, `GetDistributionListMembershipRequest`,
`GetQuotaUsageRequest`.

**Diritti**: amministratore globale, o di dominio limitatamente ai suoi domini.

**Accettazione**: i report si aprono in Excel/LibreOffice e in ogni lettore PDF; nessun dato fuori
dall'ambito richiesto; funziona su directory con migliaia di account (a pagine).

**Test**: generatori con dati di prova; XLSX riletto e controllato; PDF prodotto e non vuoto.

**Fatto (note)**: `SearchDirectory` (a pagine, `applyCos=0`) sostituisce `GetAllAccounts` (senza pagine);
`GetDistributionListMembership` non è servita (le liste per membro si ricavano dai membri di ogni lista).
Concessioni = amministratori + concessioni dei delegati (`all=1`) + concessioni sui domini, a scelta su ogni
casella. Gli errori sui singoli elementi vanno in un foglio "Errori". Le tabelle PDF si fermano a 5000 righe
(l'XLSX ha tutto); il PDF usa il carattere standard Helvetica, quindi i nomi fuori da Latin-1 possono non
vedersi: da rivedere con un carattere Unicode incluso. Non ancora verificato su un server reale.

## M3 — Consultazione delle code, poi azioni ✅ (v0.4.0)

**Ambito**: consultare le code (deferred, active, hold, incoming) con filtri e pagine; poi, dietro la modalità
scrittura: blocca, rilascia, rimetti in coda, elimina, flush — ognuna con conferma, simulazione e log di audit.

**SOAP**: `GetMailQueueRequest` (`server`, `queue{name,scan,wait}`, `query{offset,limit}`, `field{match}`),
`MailQueueActionRequest`, `MailQueueFlushRequest`.

**Diritti**: amministratore globale.

**Accettazione**: la consultazione funziona in sola lettura; nessuna azione parte senza modalità scrittura +
conferma; la simulazione non invia nulla ed elenca cosa cambierebbe; ogni azione è nel log di audit.

**Test**: lettura delle code (`qs`, `qi`), forma delle richieste di azione, blocco della modalità scrittura, voci
di audit.

**Fatto (note)**: le azioni passano da `diamante.core.writes.execute` (riusato da M4 in poi): controllo della
modalità scrittura, simulazione senza alcuna richiesta, una voce di audit per chiamata (comprese simulazioni ed
errori), nessun nuovo tentativo automatico delle scritture. Si inviano solo ID espliciti e convalidati (mai
`ALL`). Dopo un'azione l'interfaccia forza una rilettura (la cache del server è vecchia). Code offerte: deferred,
active, hold, incoming, corrupt. Non ancora verificato su un server reale (punti aperti 8–10).

## M4 — Ciclo di vita degli account e offboarding (modalità scrittura) ✅ (v0.5.0)

**Ambito**: creare/modificare account, alias, classe di servizio, liste di distribuzione, blocco/sblocco, reset
password; procedura di offboarding (blocco, rimozione dalle liste, inoltro/risposta automatica, nascondi dalla
GAL…) che costruisce un piano, lo mostra, lo simula, poi lo esegue passo per passo con note su come tornare
indietro.

**SOAP**: `CreateAccountRequest`, `ModifyAccountRequest`, `GetAccountRequest`, `AddAccountAliasRequest`,
`RemoveAccountAliasRequest`, `GetAllCosRequest`, `AddDistributionListMemberRequest`,
`RemoveDistributionListMemberRequest`, `GetAccountMembershipRequest`, `SetPasswordRequest`.

**Diritti**: amministratore globale, o di dominio con i diritti corrispondenti.

**Accettazione**: nessuna modifica senza modalità scrittura, conferma e voce di audit; la simulazione è uguale al
piano eseguito; gli errori parziali sono segnalati per passo.

**Test**: costruzione dei piani, forma delle richieste, blocchi, log di audit.

**Fatto (note)**: le modifiche sono `Plan` di `Step` (un `PlannedChange` + nota di ritorno ciascuno), eseguiti con
`core.writes`; l'esecuzione si ferma al primo errore. ModifyAccount accetta solo un elenco documentato di
attributi. La quota non è modificabile (`zimbraMailQuota` è deprecato dalla 26.9). La risposta automatica imposta
solo quella interna (`zimbraPrefOutOfOfficeExternalReply*` non è modificabile dall'amministratore di dominio).
Eliminare account non è offerto di proposito. Non ancora verificato su un server reale (punto aperto 11).

## M5 — Firme istituzionali ✅ (v0.6.0)

**Ambito**: modelli di firma con segnaposto riempiti dagli attributi dell'account; anteprima per account; invio in
blocco con prima le differenze simulate.

**SOAP**: `GetAccountRequest` / `SearchDirectoryRequest` (attributi), `DelegateAuthRequest` (amministrazione), poi
urn:zimbraAccount `GetSignaturesRequest`, `CreateSignatureRequest`, `ModifySignatureRequest`,
`ModifyPrefsRequest` (firma predefinita).

**Diritti**: amministratore globale (accesso delegato). Serve la modalità scrittura.

**Accettazione**: l'anteprima è uguale al risultato; le firme esistenti non sono mai sovrascritte senza una scelta
esplicita; una voce di audit per account.

**Test**: riempimento dei modelli (protezione dei valori), differenze, forma delle richieste.

**Fatto (note)**: segnaposto limitati agli attributi documentati dell'account (nome, nome visualizzato, qualifica,
reparto, azienda, ufficio, telefoni, indirizzo…). Già leggere le firme di una casella richiede una sessione
delegata, quindi il passo "controlla le caselle" vuole modalità scrittura, conferma e una voce di audit per
account; l'anteprima legge solo la directory. Si confrontano e scrivono solo i tipi di contenuto presenti nel
modello. Firma predefinita: `zimbraPrefDefaultSignatureId` e `zimbraPrefForwardReplySignatureId`. La durata del
token delegato è presa dalla `duration` richiesta (punto aperto 12). Non ancora verificato su un server reale.

## M6 — Consultazione, ricerca, esportazione della casella ✅ (v0.7.0)

**Ambito**: sfogliare le cartelle, cercare, leggere i messaggi, esportare in PDF con gli allegati; i file firmati
`.p7m` restano com'erano e il loro contenuto viene estratto (puro Python, nessuno strumento esterno).

**SOAP**: `DelegateAuthRequest` (amministrazione) o accesso utente; urn:zimbraMail `GetFolderRequest`,
`SearchRequest`, `GetMsgRequest`; REST `/service/home/<account>/?id=<id>` per messaggi originali e allegati
(cookie `ZM_AUTH_TOKEN`, come documentato nella guida all'accesso REST).

**Diritti**: il proprietario della casella, o l'amministratore globale con l'accesso delegato (modalità scrittura +
log di audit, vedi SECURITY.it.md).

**Accettazione**: esportazioni riproducibili; nulla scritto fuori dalla cartella scelta; ogni accesso delegato
registrato.

**Test**: messaggi MIME/p7m di prova, PDF, REST simulato.

**Fatto (note)**: il messaggio originale viene da `GetMsg` con `raw=1` (documentato); quando il server risponde con
`content@url` invece del contenuto, quell'URL si scarica con il cookie `ZM_AUTH_TOKEN`, solo dall'host del
profilo (decisione del manutentore, punto aperto 13). Il MIME si legge con la libreria standard; allegati,
messaggi allegati e contenuto dei `.p7m` (lettore BER/DER minimo proprio, decisione del manutentore; firma non
verificata) sono esportati accanto all'EML originale e a un riassunto PDF. `/m@d` è letto in secondi o
millisecondi (punto aperto 14). Le cartelle condivise di altri utenti (mountpoint) non si attraversano. Non
ancora verificato su un server reale.

## M7 — Sorveglianza della casella in tempo reale ✅ (v0.8.0)

**Ambito**: sorvegliare una o più caselle ed eseguire regole di elaborazione (es. ricevute di posta certificata) con
punto di ripresa, riconnessione e attese crescenti.

**SOAP**: urn:zimbraMail `CreateWaitSetRequest`, `WaitSetRequest`, `DestroyWaitSetRequest` (o quelle di
amministrazione `AdminCreateWaitSetRequest`, `AdminWaitSetRequest`, `AdminDestroyWaitSetRequest`), poi
`SearchRequest`/`GetMsgRequest` per i nuovi elementi.

**Diritti**: proprietario della casella o amministratore globale.

**Accettazione**: nessun messaggio elaborato due volte dopo un riavvio; le regole sono semplici classi Python
registrate con entry point (nessun codice generato durante l'esecuzione).

**Test**: ciclo del wait set con numeri di sequenza simulati, ripristino del punto di ripresa, isolamento delle
regole.

**Fatto (note)**: le regole sono un registro interno di semplici classi (`log`, `export`, `pec`), non entry point:
caricare codice altrui durante l'esecuzione contrasta con la regola sugli EDR e non funziona nell'eseguibile
(decisione del manutentore). Il WaitSet è solo un segnale di sveglia; la verità è una ricerca nella cartella per ID
decrescente confrontata con il punto di ripresa (al massimo una volta per messaggio). I messaggi spostati nella
cartella con un ID più basso non sono elaborati. Una sorveglianza = un account e una cartella (niente
`AdminCreateWaitSet` / wait set su tutti gli account). `timeout` del WaitSet inviato in secondi (punto aperto 15).
Intestazioni PEC e campi di `daticert.xml` dalle regole tecniche della PEC (punto aperto 16). Non ancora verificato
su un server reale.

## M8 — Pacchetti e release ✅ (v0.9.0)

**Ambito**: interfaccia PyInstaller `--onefile --noconsole` (`Diamante.exe`) e versione da console, icona da
`diamante/assets/diamante.ico`, informazioni di versione Windows generate da
`diamante/__init__.py::__version__` (azienda/copyright: "Diamante contributors"), workflow di release di GitHub sui
tag `v*` che allega gli eseguibili.

**Accettazione**: gli eseguibili partono su un Windows pulito; informazioni di versione corrette; la modalità
`portable.flag` funziona accanto all'exe.

**Test**: test del generatore delle informazioni di versione; il job della CI prova `diamante.exe version`.

**Fatto (note)**: la versione da console è `diamante-cli.exe` (su Windows `diamante.exe` coinciderebbe con
`Diamante.exe`). Oltre ai due eseguibili a file singolo la release ha uno zip "onedir" con entrambi in una cartella
comune: i file singoli estraggono Python e DLL in `%TEMP%` a ogni avvio, cosa che gli EDR spesso segnalano
(decisione del manutentore). Niente UPX. Gli eseguibili non sono firmati, quindi SmartScreen può avvisare.
Controllati in locale: risorse di versione, `portable.flag`, accesso a Gestione credenziali di Windows
dall'eseguibile da console, avvio dell'interfaccia in entrambe le forme.

## M9 — Confronto (sola lettura) ✅ (v0.10.0)

**Ambito**: mettere affiancati due o più oggetti della directory e mostrare cosa cambia: account (attributi,
effettivi o impostati sull'account, nome della classe di servizio, alias, liste), classi di servizio e liste di
distribuzione (attributi, membri, proprietari). Gli oggetti possono venire da profili diversi (es. produzione e
test). Gli attributi variabili e di identità (ID, date, nomi) sono nascosti in partenza; quelli che sembrano segreti
si confrontano con un'impronta e non sono mai mostrati. Ogni confronto si esporta in XLSX/PDF. Scheda grafica +
`diamante compare account|cos|dl`.

**SOAP** (urn:zimbraAdmin): `GetAccountRequest` (`applyCos` 0/1, tutti gli attributi),
`GetAccountMembershipRequest`, `GetAllCosRequest`, `GetCosRequest` (`a@pd`: valore nascosto per motivi di
permessi), `GetDistributionListRequest` (membri a pagine, `owners`, `a`).

**Diritti**: amministratore globale, o di dominio (GetAccount e GetDistributionList sono "domain admin
sufficient"; diritti di GetCos non documentati → riconoscimento durante l'uso).

**Accettazione**: N ≥ 2 oggetti; differenze segnate con testo e simboli, non solo col colore; filtro "solo
differenze"; nessun valore segreto in output, esportazioni o log.

**Test**: motore delle differenze (valori multipli, mancanti, ignorati, impronte dei segreti), ogni lettura con
risposte simulate (pagine, `pd`), confronto tra profili, output e codici di uscita, esportazione.

**Fatto (note)**: fino a quattro oggetti nell'interfaccia, quanti si vuole da riga di comando. `GetAccount` e
`GetCos` sono inviate senza `attrs` (ogni attributo); l'ID della classe di servizio è sostituito dal nome, perché gli
ID cambiano tra server. L'indicatore `dynamic` di una lista è mostrato come pseudo-attributo `dynamic`. I codici di
uscita seguono `diff` (0/1/2), non il contratto di monitoraggio. Non ancora verificato su un server reale.

## M10 — Calendari ✅ (v0.11.0)

**Ambito**: confrontare i calendari di più account: condivisioni e permessi (chi vede o modifica quale calendario),
libero/occupato delle persone negli stessi giorni (trovare orari liberi comuni) e contenuto degli eventi (duplicati,
mancanti, cambiati) con l'accesso delegato come per la casella (modalità scrittura, conferma, audit). Richieste
scelte dopo averne letto la documentazione (candidate: `GetShareInfoRequest`, `GetFolderRequest` view=appointment,
`GetFreeBusyRequest`, `SearchRequest` types=appointment con le occorrenze espanse).

**Fatto (note)**: il libero/occupato è una scheda a sé (Agende); permessi ed eventi sono altri due tipi del modulo
Confronta, quindi ne condividono tabella, filtro ed esportazione. I permessi vengono dalla `GetShareInfo` di
amministrazione (nessun accesso delegato). Eventi: ogni cartella calendario della casella (o una) cercata con
`calExpandInstStart`/`End`; un'occorrenza è identificata da UID e ID di ricorrenza, quindi la stessa riunione in due
calendari è una sola riga. Il libero/occupato con un profilo amministratore usa l'account dell'amministratore
sull'endpoint utente (punto aperto 17). Non ancora verificato su un server reale.

## M11 — Chi ha accesso + istantanee ✅ (v0.12.0)

**Ambito**: ricerca inversa "chi ha accesso a …" per un account, una lista o una cartella (concessioni, diritti
delegati, condivisioni, appartenenza a liste); istantanee degli oggetti confrontati in M9 salvate in locale (JSON,
senza segreti) e confrontate in seguito con lo stato attuale ("cosa è cambiato da ieri"), dall'interfaccia e dalla riga
di comando.

**Fatto (note)**: "chi ha accesso" copre le concessioni sull'oggetto e (per gli account) sul suo dominio, le
condivisioni, proprietari e membri delle liste; i diritti dei delegati ereditati da concessioni globali o sul server
non sono elencati. Le liste annidate si riconoscono da `GetAllDistributionLists` (letta una volta). Le lettere dei
diritti di condivisione sono mostrate come le invia il server. Le istantanee stanno in
`<config>/snapshots/<id profilo>/<tipo>/<oggetto>/`; gli eventi di calendario non si salvano mai. Non ancora
verificato su un server reale.

## M12 — Ricerca ovunque + liste annidate ✅ (v0.13.0)

**Ambito**: una sola ricerca su account, alias, liste di distribuzione e risorse ("di chi è questo indirizzo?",
conflitti tra alias); albero delle liste annidate con riconoscimento dei cicli e destinatari effettivi di una lista.
Sola lettura.

**Fatto (note)**: `SearchDirectory` con un filtro LDAP protetto su `mail`, `zimbraMailAlias`,
`zimbraMailDeliveryAddress`, `cn`, `displayName`, `uid` (la ricerca a testo libero si ferma a 1000 risultati). "Di chi è
questo indirizzo" confronta anche lo `uid` della parte locale e poi tiene solo gli oggetti che usano davvero
l'indirizzo. I conflitti leggono ogni account, lista, alias e risorsa (a pagine); con un filtro sul dominio, un alias la
cui destinazione è in un altro dominio non è segnalato come orfano. Le liste si riconoscono da
`GetAllDistributionLists`; ogni lista è letta una volta, profondità massima 10, 5000 nodi. Le liste dinamiche sono
mostrate con i membri restituiti da `GetDistributionList`. Non ancora verificato su un server reale (punto aperto: se le
voci alias portino `targetName` quando la destinazione è stata eliminata).

## M13 — Doctor: coerenza, scadenze, DNS ✅ (v0.14.0)

**Ambito**: controlli in sola lettura con una spiegazione per risultato: inoltri a domini esterni o in ciclo, liste vuote
o senza proprietari, account bloccati ancora nelle liste, risposte automatiche attive da mesi, account mai usati;
password in scadenza, accessi delegati ancora attivi, certificato TLS del server vicino alla scadenza; DNS dei domini
(MX, SPF, DKIM, DMARC) letti e spiegati (serve una libreria DNS: dipendenza da concordare). Anche come voci di
`diamante check`.

**Fatto (note)**: libreria DNS concordata con il manutentore: `dnspython`, resolver di sistema. I selettori DKIM sono
dati dall'utente (profilo o riga di comando): la tabella degli attributi non ne ha uno per il selettore, e dal DNS non si
possono scoprire. "Accesso delegato ancora attivo" = diritti posseduti da account chiusi o bloccati, o concessi su di
essi, e le loro condivisioni (al massimo 200 account), più amministratori inattivi e inoltri verso l'esterno. Gli account
si leggono con `applyCos=1`, così si vede la regola sulle password ereditata dalla classe di servizio. Le liste dinamiche
non sono segnalate come vuote. Il certificato si legge con un handshake TLS (nessuna richiesta inviata) e un piccolo
lettore DER; l'attendibilità segue la modalità TLS del profilo. Le soglie (giorni) sono per profilo. Non ancora
verificato su un server reale (punto aperto 18: `zimbraPrefMailForwardingAddress` può contenere più indirizzi separati da
virgola: accettate entrambe le forme).

## M14 — Storico ✅ (v0.15.0)

**Ambito**: misure di salute (code, quote, servizi) salvate in locale nel tempo, grafici degli andamenti, stima di quando
una casella raggiungerà la quota.

**Fatto (note)**: un file SQLite per profilo (libreria standard, nessuna nuova dipendenza), quota conservata una volta al
giorno per casella, periodo di conservazione per profilo. La registrazione è esplicita: la riga di comando (`history
record`, per un'attività pianificata), "Registra ora" o la registrazione automatica mentre la scheda Storico è aperta; la
pagina Salute non registra da sola. I grafici sono disegnati sul canvas di Tk (nessuna libreria di grafici). La previsione è
lineare sugli ultimi 30 giorni in partenza e lo dice; una migrazione o una pulizia la falsano. Non ancora verificato su un
server reale.

## M15 — Operazioni massive (modalità scrittura) ✅ (v0.16.0)

**Ambito**: clonare un account (classe di servizio, liste, attributi scelti) con il confronto come anteprima; modifiche in
blocco da CSV (attributi, liste, alias) con anteprima riga per riga; allineamento dopo un confronto di due o più oggetti,
granulare (richiesta del manutentore): scegliere singoli attributi, singoli valori di attributi multipli, singoli alias,
liste o membri, e per ogni riga quale oggetto confrontato è l'origine e quali (uno, alcuni o tutti gli altri) ricevono; in
partenza nulla viene allineato in blocco. Ogni modifica è un piano con modalità scrittura, conferma, simulazione e log di
audit.

**Fatto (note)**: decisioni concordate con il manutentore: ogni attributo tranne un elenco di divieti (identità, sistema,
segreti; l'identità personale non si copia mai), account allineati solo con i valori propri (`applyCos=0`), CSV con una riga
per account, ambito account + liste + classi di servizio + condivisioni di calendari. Un'origine per allineamento,
destinatari su un profilo (`--to-profile` da riga di comando, profilo destinatario nell'interfaccia). Gli alias si spostano
sullo stesso server, si aggiungono su un altro. Le condivisioni di calendari richiedono un profilo amministratore (accesso
delegato, registrato per passo). I proprietari delle liste non si cambiano (punto aperto 19). Non ancora verificato su un
server reale.

## M16 — Interfaccia moderna e accessibile (PySide6) ✅ (v0.17.0)

**Ambito**: sostituire CustomTkinter con PySide6 (Qt, LGPL, collegamento dinamico): barra laterale, scelta del profilo con
badge TLS e modalità scrittura, temi chiaro/scuro/alto contrasto con contrasto WCAG AA controllato da un test, rispetto
dell'alto contrasto e dei DPI di Windows, uso completo da tastiera con focus visibile, nomi accessibili per i lettori di
schermo, stato mostrato con icona + testo. Ogni modulo, finestra e percorso sicuro (modalità scrittura, conferma,
simulazione, audit) portato; palette dei comandi (Ctrl+K), preferiti e cronologia; riga di comando invariata e ancora senza
interfaccia. Pacchetti e documenti aggiornati.

**Decisioni** (manutentore): più commit, CustomTkinter tolto solo alla fine così l'app funziona a ogni passo; solo
`PySide6-Essentials` (grafici disegnati con QPainter, niente QtCharts); palette dei comandi, oggetti usati di recente e
preferiti (per profilo, solo nomi); test grafici sulla piattaforma `offscreen` di Qt, nessuna nuova dipendenza di test.

**Avanzamento**:
- 16a ✅ Finestra Qt (`diamante/qt/`, comando di anteprima `diamante-qt`): barra laterale, scelta del profilo, badge con
  icona + parole, temi chiaro / scuro / alto contrasto / come il sistema (la richiesta di alto contrasto del sistema vince
  sempre; WCAG AA controllato da un test su ogni coppia di testo), focus visibile, nomi accessibili, thread di lavoro,
  finestra di conferma, modulo / procedura / gestione dei profili, impostazioni, informazioni, palette dei comandi (Ctrl+K),
  Ctrl+1…9, oggetti recenti e preferiti. I moduli non ancora portati mostrano un avviso.
- 16b ✅ Moduli, primo gruppo portato in pagine Qt (`diamante/modules/<id>/qt.py`, ognuna registrata come
  `ModuleInfo.qt_factory`): salute, code di posta, account (finestre di offboarding / nuovo account / password mostrata una
  volta), operazioni massive (allinea, clona, CSV), confronto (con istantanee ed esportazione), storico con un grafico a linee
  QPainter (`diamante/qt/charts.py`: colore + tratteggio + legenda, colori del tema con contrasto ≥ 3:1 controllato da un
  test, valori anche nella tabella e nella descrizione accessibile). Base comune delle pagine (`diamante/qt/page.py`: lavoro in
  sottofondo, errori senza segreti, un solo accesso riusato, simulazione forzata sui profili in sola lettura, conferma ed
  esecuzione) ed esecutore dei piani (`diamante/qt/plans.py`). Account aperti e oggetti confrontati vanno in "usati di
  recente".
- 16c Struttura professionale e resto dei moduli (manutentore, 09/12/2026: "non un'interfaccia spartana: una PRO, semplice da
  usare, funzioni a portata di mano, ben divisa, ben strutturata, annidata dove serve"). Un commit per passo:
  - 16c1 ✅ navigazione e cornice. Barra laterale ad albero con gruppi richiudibili — Panoramica (stato del server, code,
    quote in allarme, scorciatoie); Monitoraggio (salute, storico, code di posta, doctor); Utenti e gruppi (account, trova,
    chi ha accesso); Caselle e calendari (casella, agende, firme, sorveglianza); Amministrazione (operazioni massive,
    confronta, report). Stato di gruppi e pagine ricordato; preferiti sempre per primi; Ctrl+K e Ctrl+1…9 mantenuti. Ricerca
    globale nella barra in alto (apre la scheda dell'oggetto); struttura delle schede: una per oggetto con sotto-schede e barra
    delle azioni, usata per prima dagli account (Generale, Alias, Liste, Quota e stato). Menu del tasto destro su ogni elenco
    (copia, apri scheda, azioni). Ogni azione che cambia Carbonio passa dalla finestra di conferma — compresi menu, scorciatoie
    e palette dei comandi.
    Fatto: `diamante/qt/navigation.py` (gruppi), `home.py` (Panoramica: riquadri di stato, azioni rapide di ogni pagina,
    preferiti, recenti, attività), `card.py` (scheda dell'oggetto + tabella di attributi filtrabile), menu del tasto destro e
    Ctrl+C su ogni tabella (`page.make_tree` / `set_tree_menu`: le voci che cambiano Carbonio sono segnate "…" e seguono il
    percorso confermato della pagina), ricerca globale (Ctrl+F: oggetti recenti, gli indirizzi aprono la scheda account, il
    resto riempie la palette; la ricerca nella directory mentre scrivi arriva in 17a), scheda account (badge di stato, menu
    Stato, reset password, offboarding; schede Generale / Alias / Liste / Stato e accesso, con rimozione dei selezionati dal
    menu del tasto destro), gruppi richiusi ricordati nelle impostazioni.
  - 16c2 ✅ portate firme, casella, sorveglianza e agende. Firme: editor in schede (HTML / testo), i tre passi su una barra
    (anteprima → controlla le caselle → applica, ogni modifica confermata, simulazione), risultati per account in una tabella
    più i dettagli. Casella: cartelle | messaggi | anteprima con divisori, albero delle cartelle, esportazione dal tasto destro;
    apertura delegata sempre confermata e registrata, caselle delegate in "usati di recente". Sorveglianza: modulo delle
    impostazioni, badge di stato (icona + parole), registro eventi fino a 2000 righe; si ferma quando la finestra si chiude o si
    sceglie un altro profilo (`ModulePage.shutdown`). Agende: selettori di data/ora, griglia di testo (lettori di schermo)
    accanto a una tabella copiabile degli orari liberi comuni, persone in "usati di recente". Non ancora verificato su un server
    reale.
  - 16c3 ✅ portati chi ha accesso, trova, Doctor e report: ora ogni modulo ha una pagina Qt. Risultati raggruppati in righe
    espandibili (`page.add_group`), problemi a parole e nei colori di pericolo/avviso del tema già controllati (`page.mark`). Il
    tasto destro collega le pagine: una persona apre la sua scheda o "chi ha accesso" a lei, una lista mostra il suo albero, un
    risultato del Doctor su un account lo apre. Trova mostra l'albero della lista con il primo livello aperto; il Doctor spiega
    il risultato selezionato sotto la tabella; i report mostrano avanzamento, annulla, tabelle e file scritti e un pulsante
    "Apri cartella". Non ancora verificato su un server reale.
  - 16c4 ✅ Qt è `diamante-gui` (il comando di anteprima `diamante-qt` non c'è più); tolti CustomTkinter, `diamante/gui/`, i
    `gui.py` dei moduli e `ModuleInfo.gui_factory`. Pacchetti: quello grafico contiene PySide6 (senza Tk), quello da riga di
    comando esclude PySide6 e le pagine dei moduli; `tools/build.py` esegue anche `Diamante --smoke-test` (fuori schermo,
    configurazione vuota). Schermate del README (solo dati di esempio) in `docs/screenshots/`; mostravano le azioni rapide della
    Panoramica tagliate con ogni modulo attivo, ora una griglia a 4 colonne. Versione 0.17.0 (nessun tag).

**M16 finita.** Poi: M17.

## M17 — Strumenti quotidiani per il servizio IT ✅ (v1.0.0)

**Obiettivo** (manutentore, 09/12/2026): fare di Diamante lo strumento principale dell'ufficio dopo la console web di
amministrazione. Funzioni scelte dal manutentore, ognuna un passo e un commit, nella nuova struttura Qt (schede, menu del
tasto destro), ogni modifica con conferma, simulazione, modalità scrittura e log di audit come sempre. Prima di ogni passo:
leggere la pagina di riferimento di ogni richiesta elencata (sono **candidate, non ancora verificate**), aggiornare le
richieste in uso in CLAUDE.md, e fermarsi a chiedere dove la documentazione non è chiara. Versione 1.0.0 a M17 completa
(nessun tag se non richiesto).

- 17a ✅ Ricerca globale: la casella in alto cerca nella directory mentre scrivi (profili amministratore): account, liste,
  alias, risorse e domini, dopo 3 caratteri e una pausa di 350 ms, una richiesta `SearchDirectory` (`types`, `limit` 25, senza
  pagine; verificata sul riferimento 4.36.3), prima le corrispondenze migliori, accanto agli oggetti recenti (senza doppioni).
  Un amministratore di dominio può non poter cercare i domini: a un errore di permessi la ricerca si ripete senza, e non si
  chiedono più. Una ricerca alla volta; i risultati di un testo non più nella casella si scartano; il numero è annunciato nella
  barra di stato. Scegliere una riga apre la scheda account; un alias apre la sua destinazione; liste, domini e risorse si
  aprono in Trova finché non hanno pagine proprie (17c, 17h, 17e; ora si aprono nelle loro schede). Non ancora verificato su un
  server reale.
- 17b ✅ Esportazione di ogni tabella: tasto destro → "Esporta in Excel…" / "Esporta in CSV…" su ogni tabella
  (`page.make_tree`), esattamente come mostrata: righe filtrate escluse, gruppi conservati (XLSX: gruppi in grassetto, figli
  come livello richiudibile, intestazione bloccata, filtro automatico; CSV: figli rientrati, `;`, UTF-8 con BOM come il CSV della
  sorveglianza). Ogni cella è testo, mai una formula (`core/tables.py`, `csv_safe` in comune con la sorveglianza). Nome proposto
  "<tabella> <data ora>" in Documenti/Diamante exports (`paths.exports_dir`); risultato o errore mostrati nella pagina. Solo in
  locale.
- 17c ✅ Liste di distribuzione: nuova pagina **Liste** (gruppo "Utenti e gruppi") con una scheda. Intestazione con badge
  (dinamica, consegna disattivata, nascosta dalla GAL, senza proprietario); schede Membri (filtro; incolla indirizzi in ogni forma
  comune, anche "Nome <indirizzo>", una `AddDistributionListMember` / `RemoveDistributionListMember` ogni 100 indirizzi; indirizzi
  non validi fermano il piano; le liste dinamiche non si modificano), Alias (`Add`/`RemoveDistributionListAlias`), Proprietà
  (`ModifyDistributionList`, solo gli attributi elencati dal riferimento per la classe `distributionList`, solo quelli che
  cambiano), Proprietari (solo mostrati, punto aperto 19) e Generale (ogni attributo). "Nuova lista…" (`CreateDistributionList`,
  statica, nome + nome visualizzato + descrizione) ed "Elimina lista…" (`DeleteDistributionList`, senza `cascadeDelete`; membri,
  alias e proprietari conservati nel log di audit per ricrearla a mano). Ogni modifica è un piano costruito dalla lista com'è sul
  server, confermato passo per passo, con simulazione, modalità scrittura, log di audit. Le liste aperte dalla ricerca, dai recenti
  o da Trova si aprono nella scheda; Trova resta il ripiego se la pagina non è attiva. Richieste controllate sul riferimento 4.36.3
  ("domain admin sufficient"); non ancora verificato su un server reale.
- 17d ✅ Fuori sede, inoltro e diritti di invio, in tre nuove schede dell'account (senza aprire la webmail dell'utente).
  **Risposta automatica**: sì/no, inizio e fine facoltativi (ora locale, salvata come UTC generalizzata in
  `zimbraPrefOutOfOfficeFromDate` / `UntilDate`), testo, risposta diversa per i mittenti esterni
  (`zimbraPrefOutOfOfficeExternalReply*`, non segnato `domainAdminModifiable`: a un amministratore di dominio può essere negato); un
  badge dice quando è attiva. **Inoltro**: quello dell'utente (`zimbraPrefMailForwardingAddress`, separato da virgole, punto aperto
  18), copia locale (`zimbraPrefMailLocalDeliveryDisabled`; toglierla senza un indirizzo di inoltro è rifiutato) e inoltro nascosto
  impostato dagli amministratori (`zimbraMailForwardingAddress`); l'inoltro agli indirizzi dell'account stesso è rifiutato.
  Entrambe con `ModifyAccount`, solo gli attributi che cambiano (un booleano non impostato vale FALSE). **Diritti di invio**: chi
  può inviare come / per conto dell'account (`GetGrants` sull'account; un errore, es. diritti mancanti, è mostrato nella scheda, il
  resto si carica lo stesso); concedi a un utente (`GrantRight`, beneficiario `usr` per nome) e togli le concessioni selezionate
  (`RevokeRight`, quelle di divieto con `deny=1`), confrontate con quelle rilette subito prima di pianificare; un account non può
  essere delegato di se stesso. Nomi dei diritti `sendAs` / `sendOnBehalfOf` come in Zimbra (decisione del manutentore, punto aperto
  22). Ogni modifica è un piano con conferma, simulazione, modalità scrittura e log di audit. Richieste controllate sul riferimento
  4.36.3; non ancora verificato su un server reale.
- 17e ✅ Risorse e accesso alla casella. **Risorse**: nuova pagina **Risorse** (gruppo "Utenti e gruppi") con una scheda per sale e
  attrezzature: elenco per dominio (`GetAllCalendarResources`), apertura per nome (`GetCalendarResource`), badge (tipo, inviti senza
  risposta automatica, rifiuta le riunioni ricorrenti, stato), schede Prenotazione (nome visualizzato, accettazione/rifiuto
  automatici, rifiuto se occupata, rifiuto delle ricorrenti, conflitti ammessi in numero e percentuale, lingua), Luogo (capienza,
  sede, edificio, piano, stanza, nome del luogo), Contatto (nome, e-mail, telefono) e Generale (ogni attributo). Le proprietà
  cambiano con `ModifyCalendarResource`, solo i valori che cambiano ("" toglie; il nome visualizzato non si può svuotare). "Nuova
  risorsa…" (`CreateCalendarResource` con nome, tipo, nome visualizzato e luogo/contatto facoltativi; non si invia mai una password)
  ed "Elimina risorsa…" (`DeleteCalendarResource`; tipo, proprietà e alias conservati nel log di audit). Chi può prenotare è solo
  mostrato (punto aperto 23). Le risorse aperte dalla ricerca, dai recenti o da Trova si aprono nella scheda. **Accesso** (nuova
  scheda dell'account, es. per una casella condivisa come office@): chi può aprire la casella o una sua cartella (`GetShareInfo`),
  con il livello in parole (legge `r`, modifica `rwidx`, gestisce `rwidxa`); dai accesso a un utente o un gruppo su tutta la casella
  (cartella radice, id 1) o su una cartella, e togli le condivisioni selezionate, con `FolderAction` `grant` / `!grant` dentro
  l'accesso delegato registrato (`DelegateAuth`); un livello diverso revoca e concede di nuovo (punto aperto 20); una casella non si
  condivide con se stessa; le condivisioni sono rilette subito prima di pianificare. Ogni modifica è un piano con conferma,
  simulazione, modalità scrittura e log di audit. Richieste controllate sul riferimento 4.36.3 ("domain admin sufficient" per quelle
  delle risorse); non ancora verificato su un server reale.
- 17f ✅ Modelli di onboarding. Nuova pagina **Onboarding** (gruppo "Utenti e gruppi": modelli a sinistra; schede "Nuovo dipendente" e
  "Modello" a destra) e comando `diamante onboard example|list|show|import|export|remove|run`. Un modello (pydantic, campi
  sconosciuti rifiutati) contiene: dominio; schema dell'indirizzo con `{given}`, `{surname}`, `{g}`, `{s}` (NFKD, minuscole, solo
  `a-z0-9`; separatori ripetuti uniti); fino a dieci schemi di alias; classe di servizio per nome; liste; attributi fissi (regole
  delle Operazioni massive con `copying=True`: mai segreti, di sistema o di identità personale; la classe di servizio e "deve
  cambiare password" sono campi del modello); `zimbraPasswordMustChange`; una firma facoltativa (stessi segnaposto delle Firme);
  accesso a caselle condivise (casella, cartella, legge/modifica/gestisce). Il piano (`onboarding/plans.py`) legge soltanto mentre
  pianifica (`SearchDirectory` per controllare che indirizzo e alias siano liberi, `GetAllCos`, `GetDistributionList`, `GetAccount` +
  `GetShareInfo` di ogni casella condivisa) e poi esegue `CreateAccount` (nome, cognome, nome visualizzato, qualifica, telefoni,
  attributi del modello, id della classe di servizio; la password generata solo nella richiesta, mai nel piano o nel log di audit),
  `AddAccountAlias`, `AddDistributionListMember`, `CreateSignature` + `ModifyPrefs` con l'accesso delegato alla nuova casella, e
  `FolderAction grant` con l'accesso delegato a ogni casella condivisa. La password è generata, mostrata una volta (appena l'account
  esiste, anche se un passo successivo fallisce) e mai salvata. Modelli in `<config>/onboarding/<id profilo>.json` (`{"version": 1,
  "templates": [...]}`, scritti in modo atomico), esportazione/importazione JSON (stesso nome sostituito). Non ancora verificato su
  un server reale (punto aperto 25).
- 17g ✅ Accessi e blocchi. Decisioni (manutentore): una pagina più la scheda account; sblocca = stato attivo + pulizia degli
  attributi del blocco; sessioni mostrate e sessioni web dell'utente chiuse; comandi più un controllo di monitoraggio. Nuova pagina
  **Accessi e blocchi** (gruppo "Utenti e gruppi", modulo `logins`): gruppi "bloccati per accessi falliti" (in corso / finito, a
  parole), "accessi falliti registrati", "password scaduta", "password in scadenza" (`expiry_warn_days`), "mai entrati"
  (`never_used_days`), "nessun accesso da N giorni" (nuova soglia `inactive_days`, 90) e "sessioni aperte". Letture:
  `SearchDirectory` con `applyCos=1` (regola di blocco ed età massima della password dalla classe di servizio;
  `(zimbraAccountStatus=lockout)` per i bloccati, filtrati di nuovo in locale), `GetAccount` `applyCos=1` per la scheda account,
  `GetSessions` per tipo (soap, imap, admin; `sortBy=accessedDesc`, a pagine, la prima con `refresh=1`; un tipo rifiutato è segnalato
  e gli altri mostrati). Durate (`zimbraPasswordLockoutDuration`) lette come `<n>[d|h|m|s|ms]`, 0 = finché un amministratore non
  sblocca. Scritture: `plan_unlock` (modulo account; usato anche dalla scheda account e da `diamante account unlock`):
  `ModifyAccount` con stato `active` e `zimbraPasswordLockoutFailureTime` / `zimbraPasswordLockoutLockedTime` vuoti (ora tra gli
  attributi modificabili, mai impostati a un valore), riletti prima di pianificare; `plan_end_sessions`: `DelegateAuth` +
  `EndSession all=1` (accesso delegato registrato). La scheda "Stato e accesso" dell'account comincia con gli accessi in parole.
  Comandi `diamante logins locked|expiring|inactive|sessions|end-sessions` (`--json`) e `diamante check lockouts` (soglie
  `lockout_warn` 1 / `lockout_crit` 10, perfdata `locked`, `lockout_over`). Richieste controllate sul riferimento 4.36.3 e sul
  riferimento degli attributi 5.5.0; non ancora verificato su un server reale (punti aperti 26–29).
- 17h ✅ Domini e classi di servizio. Decisioni (manutentore): una pagina con due schede (domini, classi di servizio) nel gruppo
  "Amministrazione", dove si aprono domini e classi dalla ricerca, dai recenti e da Trova; sola lettura (le classi si cambiano con le
  Operazioni massive, i domini più avanti); "chi la usa" come numeri per dominio più gli account su richiesta; comandi più un
  controllo di monitoraggio. Modulo `domains`: legge `GetAllDomains` (`applyConfig=0`), `GetDomain` (`applyConfig=0`, per nome),
  `GetAllCos` e `GetCos` (ogni attributo; `isDefaultCos`), una `CountAccount` per ogni dominio non alias (account per classe di
  servizio; account di sistema e risorse non contati; un dominio che non si può contare è segnalato e gli altri mostrati),
  `SearchDirectory` per i membri di una classe (`(&(zimbraCOSId=<id>)(!(zimbraIsSystemResource=TRUE)))` su tutti i domini, più
  `(&(!(zimbraCOSId=*))(!(zimbraIsSystemResource=TRUE)))` in ogni dominio di cui è la predefinita effettiva:
  `zimbraDomainDefaultCOSId` del dominio, altrimenti quella del server; al massimo 5000 account), `GetQuotaUsage` (funzione della
  Salute, prime 20 per percentuale; errori mostrati). Limiti di account: `zimbraDomainMaxAccounts` rispetto al totale,
  `zimbraDomainCOSMaxAccounts` (`cosId:max`) rispetto al numero della classe; contano solo i limiti positivi. Comandi `diamante
  domains list|show`, `diamante cos list|show|usage [--accounts]`, `diamante check domain-limits` (soglie `domain_limit_warn_pct` 85 /
  `domain_limit_crit_pct` 95, perfdata `fullest_pct`, `limits`). Richieste controllate sul riferimento 4.36.3 e sul riferimento degli
  attributi 5.5.0; non ancora verificato su un server reale (punti aperti 30–31).

**Avanzamento di M17**: 17a–17h ✅. Chiusa dal manutentore il 10/12/2026: versione 1.0.0 (nessun tag).

**M17 finita.** Poi: M18.

Controllo della documentazione 10/12/2026 (changelog di Carbonio 26.06.0 e 26.09.0, riferimento 4.36.3): nessuna modifica al codice;
aggiornati i punti aperti 2 (2FA) e 30 (quota unificata).

## M18 — Release per ogni sistema operativo, portable ✅ (v1.1.0)

**Ambito** (richiesta del manutentore, dopo M16 e M17): build di release per Windows, Linux e macOS dal workflow pubblico di
GitHub Actions, portable dove possibile (zip onedir ed exe singolo per Windows, AppImage o tarball per Linux, zip dell'app per
macOS; dati con `portable.flag`), impronte per ogni file, riga di comando e interfaccia in ognuna. Dettagli (firma, architetture,
formati) da concordare prima di cominciare.

**Decisioni** (manutentore, 10/12/2026):
- Nessuna firma del codice: gli eseguibili restano non firmati (SmartScreen di Windows e Gatekeeper di macOS chiedono conferma al
  primo avvio); i file scaricati si controllano con `SHA256SUMS.txt`, e il README spiega come aprirli.

- Linux: AppImage. macOS: zip dell'app. Build di release solo sui tag (più una prova manuale che non pubblica nulla).
- Architetture (non indicate dal manutentore; l'insieme più piccolo che copre le macchine citate): Windows x86_64, Linux x86_64,
  macOS arm64 (Apple Silicon). Mac Intel e Linux arm64 si possono aggiungere in seguito come altre voci della matrice.

**Avanzamento**:
- ✅ `tools/build.py` costruisce per il sistema su cui gira: Windows come prima; Linux: onedir → AppDir
  (`packaging/appimage/AppRun`, `diamante.desktop`, icona) → `Diamante-<versione>-linux-x86_64.AppImage` con appimagetool 1.9.1 e il
  runtime type2 20251108, a versione fissa e controllati con SHA-256 nel workflow; macOS: `Diamante.app` (`BUNDLE`,
  `local.diamante.Diamante`, `LSBackgroundOnly` spento perché l'app eredita l'indicatore da console della riga di comando)
  compressa con `ditto`. Ogni pacchetto è provato (`diamante-cli version`, `Diamante --smoke-test`; l'AppImage anche con `--cli` e un
  link `diamante-cli`; lo zip macOS anche dopo l'estrazione). Impronte per sistema, unite in un solo `SHA256SUMS.txt` dal job di
  release dopo averle controllate.
- ✅ La riga di comando in ogni pacchetto: Windows, exe separato; AppImage: `--cli` o un link chiamato `diamante-cli` (`AppRun` sceglie
  con `ARGV0`); macOS: `Diamante.app/Contents/MacOS/diamante-cli`.
- ✅ Modalità portable: `portable.flag` si cerca accanto all'`.AppImage` (solo quando `APPIMAGE`/`APPDIR` sono del programma in
  esecuzione) e accanto a `Diamante.app`, mai dentro la cartella montata in sola lettura o dentro l'app.
- ✅ `diamante.icns` generato da `tools/make_icon.py` (solo libreria standard).
- ✅ Workflow di release: matrice windows-latest / ubuntu-22.04 (glibc minima 2.35) / macos-latest (arm64); test su ognuno; prova con
  `workflow_dispatch`.
- Verificati qui: la build onedir di Linux e le sue prove, l'AppDir e `AppRun` (interfaccia, `--cli`, link `diamante-cli`). Non ancora
  verificati: appimagetool stesso (non eseguito nel contenitore di sviluppo) e tutta la build macOS → prima prova del workflow.

- ✅ Note di release solo dal CHANGELOG (`tools/release_notes.py`), controllate sul tag prima di costruire; un testo con un link a una
  sessione di Claude è rifiutato. La prima release 1.1.0 e il suo tag sono stati eliminati dal manutentore; la 1.1.0 ora contiene anche
  le modifiche di M19 su chiudere e svuotare.

Versione 1.1.0 (pubblicata il 10/12/2026).

## M19 — Ruoli, ricerche inverse e un'interfaccia più chiara ✅ (v1.2.0)

**Ambito** (manutentore, 10/12/2026, dopo le prime prove della 1.1.0 su un server reale: si collega e in generale funziona):
- Chiudere e svuotare ovunque (casella, schede, elenchi dei recenti e dei preferiti).
- Sapere chi è collegato: amministratore globale, delegato (di dominio) o utente, senza che la scelta manuale "usa amministratore" sia
  l'unica fonte.
- Ricerche inverse, partendo da una persona.
- Un'interfaccia più chiara che resti completa.

**Decisioni** (manutentore, 10/12/2026):
- Ruolo: riconosciuto a ogni accesso e con "Test connessione" (si prova l'accesso di amministrazione; globale / delegato / utente letto
  dall'account); per i delegati si leggono anche i diritti effettivi, e le funzioni che non possono usare sono nascoste o disattivate
  con il motivo.
- Ricerche inverse, tutte e quattro: cosa può aprire X (condivisioni e deleghe ricevute), per chi può inviare X ("invia come" / "per
  conto di"), chi inoltra la posta a X, dove compare X (liste anche annidate, alias, proprietari di liste e risorse).
- Interfaccia: revisione completa di ogni pagina (schermate prima/dopo tra cui il manutentore sceglie) e una sola **scheda persona**
  raggiunta dalla ricerca in alto, con account, liste, accessi nelle due direzioni, inoltri, casella e accessi recenti.

**Avanzamento**:
- ✅ Chiudere e svuotare: Chiudi casella (token delegato dimenticato, anche alla chiusura della finestra), ✕ Chiudi su ogni scheda,
  togli uno / Svuota su Usati di recente e Preferiti, Svuota sul registro attività.
- ✅ 19b Riconoscimento del ruolo (scelte del manutentore 11/12/2026: "a passi + diagnosi", la scelta amministratore del profilo la
  decide il riconoscimento): `diamante.core.role` prova l'accesso di amministrazione, legge `zimbraIsAdminAccount` /
  `zimbraIsDelegatedAdminAccount` sull'account stesso (`GetAccount`), legge i diritti di un delegato (`GetAllEffectiveRights`,
  beneficiario = se stesso) e ripiega sull'accesso utente. Eseguito da "Test connessione" (interfaccia e `profile test`), all'avvio e a
  ogni cambio di profilo; il profilo conserva ruolo, domini e ora del controllo e `use_admin` segue il ruolo (il modulo lo mostra in
  sola lettura). Badge del ruolo nella barra in alto; code di posta, salute e storico mostrano il motivo a un delegato
  (`ModuleInfo.global_only`); `diamante whoami --profile NOME [--json]` stampa ruolo, diritti e passi, per la diagnosi su un server
  reale. Non ancora verificato su un server reale.
- ✅ 19c Ricerche inverse (scelte del manutentore 11/12/2026: "passa le caselle" per le condivisioni ricevute, "una nuova pagina"):
  `diamante.modules.reverse`, pagina "Ricerche inverse" in Utenti e gruppi (una scheda per ricerca, raggruppate per tipo, tasto destro
  verso le schede) e `diamante reverse all|access|send|forward|appear`. Condivisioni ricevute: `GetShareInfo` per ogni casella del
  dominio della persona (ogni dominio su richiesta; al massimo 20000 caselle), con avanzamento e Ferma che conserva i risultati
  parziali; nessun accesso delegato. Diritti di invio: le concessioni `sendAs` / `sendOnBehalfOf` (punto aperto 22). Inoltri:
  `SearchDirectory` su `zimbraPrefMailForwardingAddress` (parte del testo, diviso sulle virgole: punto aperto 18) e
  `zimbraMailForwardingAddress` per ogni indirizzo della persona, ricontrollati in locale. Non ancora verificato su un server reale.
- ✅ 19d Scheda persona (scelte del manutentore 11/12/2026: "arricchisci la scheda account", condivisioni ricevute "su richiesta",
  sessioni aperte "su richiesta"): la scheda account, aperta anche dalla ricerca in alto, ha la scheda "Vista dall'altro lato" (le
  ricerche inverse senza passare le caselle, lette con la scheda; `reverse_person` riusa alias e liste già letti), il pulsante "Trova le
  cartelle condivise con questa persona" (`add_shares`, avanzamento e Ferma), "Apri casella" (pagina Casella, stessa conferma) e
  "Mostra le sessioni aperte" in Stato e accesso (`GetSessions` del server che risponde, filtrate; solo amministratori globali). Non
  ancora verificato su un server reale.
- 19e Revisione delle pagine (scelte del manutentore 11/12/2026: "pagina per pagina", ognuna con schermate prima/dopo da approvare; la
  barra "Simulazione + avviso di sola lettura" in fondo a ogni pagina che scrive, con avviso breve; azioni rapide della Panoramica
  raggruppate per sezione): ✅ Panoramica, ✅ Account (parti comuni: `ModulePage.write_bar`, `ModulePage.results_box`, `CardStart` su una
  scheda vuota), ✅ Liste, ✅ Risorse, ✅ Code di posta, ✅ Accessi e blocchi, ✅ Salute, ✅ Storico, ✅ Doctor, ✅ Onboarding,
  ✅ Operazioni massive, ✅ Firme, ✅ Casella, ✅ Sorveglianza, ✅ Agende, ✅ Confronta, ✅ Domini e classi di servizio (da qui a blocchi di
  pagine, un'approvazione per blocco: scelta del manutentore 15/12/2026), ✅ Chi ha accesso, ✅ Ricerche inverse, ✅ Trova, ✅ Report. La
  revisione delle pagine è completa.
- ✅ 19g Scelta del profilo (scelta del manutentore 11/12/2026: il profilo attivo si cambia solo da Menu → Profili): la barra in alto
  mostra il nome del profilo attivo (un'etichetta); Menu → Profili lo segna (✔ + "attivo", grassetto) e ha "Usa questo profilo" (la
  finestra si chiude); modificare un profilo non lo attiva più, crearne uno sì; un profilo nella palette apre Menu → Profili su di esso;
  Operazioni massive e Confronta nascondono i menu dei profili quando ne è salvato uno solo.
- 19f Password non salvata (scelta del manutentore 11/12/2026: come "Chiedi la password" di FileZilla, chiesta una volta e tenuta in
  memoria per la sola sessione): ✅ nucleo (`secrets.require_password`: portachiavi, poi la sessione, poi la domanda installata),
  ✅ finestra principale (`PasswordAsker` installata da `MainWindow`, richiamabile da ogni pagina o thread di lavoro; nulla chiesto
  all'avvio, la Panoramica dice di premere Aggiorna; il ruolo si trova dopo aver scritto la password; le password scritte si
  dimenticano quando cambia il profilo attivo; quella del nuovo profilo resta), ✅ modulo del profilo ("Salva la password nel
  portachiavi di sistema", attivo per i nuovi profili e per quelli con la password nel portachiavi; se tolto, la voce è eliminata e la
  password vale per la sessione; se rimesso senza scrivere nulla, si salva quella della sessione; un nuovo profilo che non la salva si
  può salvare senza), ✅ riga di comando (chiesta nel terminale, su stderr; senza terminale `check` è UNKNOWN; `profile
  forget-password`), ✅ README, SECURITY, CHANGELOG. Non ancora verificato su un server reale.
- ✅ 19h Elenchi di domini di un amministratore delegato (scelta del manutentore 15/12/2026: filtra Diamante, dicendolo sempre):
  `diamante.core.scope.scope_of(profile)` tiene i domini trovati da `GetAllEffectiveRights` (`role_domains`); un delegato con diritti su
  ogni dominio (nuovo campo del profilo `role_all_domains`) o di cui non si sono potuti leggere i diritti non è filtrato (allora una riga
  di avviso dice che l'elenco è completo). Domini e classi di servizio, Doctor e Report mostrano una riga informativa; i controlli dei
  domini da riga di comando la aggiungono come seconda riga e come `scope` in `--json`. Il Doctor usa ancora ogni dominio per
  distinguere inoltri interni ed esterni. Non ancora verificato su un server reale.

Versione 1.2.0 (nessun tag se non richiesto).

## Dopo la 1.2.0 — primi controlli su un server reale e la console desktop ✅ (v1.3.0)

**Avanzamento**:
- ✅ Server DNS del Doctor e DNS diviso (scelta del manutentore 15/12/2026, "tutti e tre i punti", dopo che `check dns` su un server
  reale segnalava mancanti SPF/DMARC presenti nel DNS pubblico: il computer interrogava un server DNS interno con una propria copia
  delle zone):
  1. campo del profilo `dns_servers` (indirizzi IP; vuoto = il DNS di questo computer), impostato nel modulo del profilo, nella pagina
     Doctor, con `doctor dns-servers`, o per una sola esecuzione con `--dns-server` (`doctor run`, `check dns`);
  2. il Doctor nomina i server DNS che hanno risposto (pagina, esportazione, riga di comando, `--json`);
  3. avviso "DNS interno" quando il server principale nel SOA della zona ha un nome o indirizzo interno. Non ancora verificato su un
     server reale.
- ✅ `check quota` quando `GetQuotaUsage` non dà limiti (server reale, 15/12/2026: ogni account aveva `limit` 0 e la riga diceva "max
  0.0%"; il server si è rivelato un Carbonio 26.9 con la quota unificata): la riga e la pagina Salute dicono "nessun limite di quota da
  GetQuotaUsage: illimitata, o la quota unificata della 26.9+ (non ancora letta)"; `--json` ha `unlimited`. Vedi il punto aperto 30.
- ✅ Valori in parole (manutentore 15/12/2026: "i dati grezzi non sono mai graditi, l'interfaccia deve sempre essere amichevole", dopo
  che `domains show` su un server reale stampava `zimbraDomainCOSMaxAccounts` con gli id delle classi): `domains/text.py` trasforma le
  impostazioni dei domini e le regole delle classi in valori con etichetta e in parole per le schede e l'output testuale; JSON e "tutti
  gli attributi" restano grezzi. Regola aggiunta a CLAUDE.md.
- ✅ Posti per dimensione (manutentore 15/12/2026: il fornitore vende licenze per dimensione della casella, una classe di servizio per
  dimensione con `zimbraDomainCOSMaxAccounts` per dominio; nome scelto: "posti per dimensione", generico, con "spesso vendute come
  licenze" nel suggerimento): schede di dominio e classe, `domains show`, `check domain-limits`.
- ✅ Spazio usato al posto della quota unificata (manutentore 15/12/2026: "mostrare lo spazio delle caselle non basta? finiremmo in un
  groviglio"): senza un limite da `GetQuotaUsage`, Salute e la scheda del dominio elencano le caselle più grandi per spazio usato
  (`sortBy` `totalUsed`). Leggere la quota unificata (punto aperto 30) è messo da parte finché Zextras non la documenta.
- ✅ Scheda account in parole (la regola dei valori in parole del 15/12/2026 applicata alla scheda e ad `account show`, che stampavano
  ancora nomi di attributi, TRUE/FALSE e date generalizzate): `accounts/text.py`; valori grezzi nella nuova scheda "Tutti gli attributi"
  e in `--json`. Ricontrollato il riferimento API SOAP: ancora 4.36.3, nessuna nuova richiesta di quota o 2FA (19/12/2026).
- ✅ Controllo della documentazione 22/12/2026: tutte le richieste in uso confrontate con le loro pagine (4.36.3; ogni corpo inviato dai
  test, più GetServerStats a mano): nessun campo sconosciuto, nessuna richiesta deprecata; cataloghi ricostruiti dalla tabella degli
  attributi 5.5.0 (vedi CHANGELOG). L'API delle quote ora è documentata (punto aperto 30); la 2FA in `AuthRequest` ancora no (punto
  aperto 2). Il server visto il 15/12/2026 aveva SOAP 4.36.6, più nuovo del riferimento pubblicato.
- ✅ Conferme e risultati dei piani in parole (manutentore 19/12/2026: "quello che voglio davvero è un'interfaccia comprensibile e
  user-friendly"; ordine scelto: prima le conferme, poi una revisione pagina per pagina): piani degli account (`accounts/plans.py`)
  costruiti con chiavi i18n `plan.*`, modifiche agli attributi con `accounts/text.py`; poi i piani di liste (`dlp.*`), risorse
  (`rsp.*`), sessioni (`lgp.*`), accesso alla casella (`shp.*`), code (`qp.*`), accesso delegato (`mbp.*`), firme (`sgp.*`), onboarding
  (`onp.*`) e operazioni massive (`blk.*`, `csv.*`).
- ✅ Revisione pagina per pagina, primo giro (ogni pagina disegnata dai test senza schermo): code (nomi di code e filtri, dimensioni),
  Chi ha accesso e Ricerche inverse (tipi di beneficiario, diritti) in parole; badge della Salute sostituito subito. Visti e lasciati
  com'erano: l'intestazione delle ore nella griglia libero/occupato (due caratteri per ora, compatta di proposito).

- ✅ Release 1.3.0 (24/12/2026, chiesta dal manutentore): fonti ufficiali riguardate (riferimento 4.36.3, tabella degli attributi 5.5.0
  con cataloghi identici, API delle quote 1.0.0-BETA, ultimo changelog 26.9.0: nulla di nuovo); pacchetti costruiti con Python 3.14,
  test dalla 3.12 alla 3.15, GitHub Actions aggiornate.

**Idee, non pianificate** (manutentore 15/12/2026):
- SSH verso il server, oltre il terminale: per ora lasciato fuori. Motivi: i servizi Carbonio in hosting di solito non danno accesso SSH ai
  clienti; CLAUDE.md dice che Diamante usa solo le API ufficiali e non esegue mai i comandi del server; un PC sorvegliato da un EDR che
  esegue comandi remoti, e custodire la chiave di un utente onnipotente del server, sono rischi. Se mai si farà, solo per server gestiti in
  proprio: un elenco fisso di comandi di sola lettura (es. la versione del prodotto, leggere un attributo), verifica della chiave
  dell'host, la chiave nel portachiavi del sistema, conferma e log di audit. Chiedere al manutentore prima di cominciare.

## Dopo la 1.3.0 — al pari della console ✅ (v1.4.0)

Manutentore 27/12/2026: "prosegui, completa il progetto" (obiettivo del 22/12/2026: l'alternativa alla console web di amministrazione, ogni
campo con il suo posto). La guida ufficiale del pannello di amministrazione (https://docs.zextras.com/carbonio/html/adminpanel/toc.html) è
stata confrontata con Diamante; il riferimento SOAP è ancora 4.36.3, la tabella degli attributi 5.5.0.

**Cosa mancava** (funzioni del pannello con un'API documentata, in ordine d'uso):
1. Ogni impostazione di domini, classi di servizio e account (le maschere coprivano circa 11 delle 223 impostazioni dei domini e 12 regole
   delle classi).
2. Creare ed eliminare domini (CreateDomain, DeleteDomain); creare, copiare, rinominare, eliminare classi di servizio (CreateCos, CopyCos,
   RenameCos, DeleteCos).
3. Dominio: prova dell'autenticazione LDAP/AD (CheckAuthConfig), account di sincronizzazione della GAL (CreateGalSyncAccount,
   DeleteGalSyncAccount, SyncGalAccount, CheckGalConfig), certificati dei nomi virtuali (GetDomainCert, VerifyCertKey, UploadDomCert).
4. Volumi di archiviazione di un server (GetAllVolumes, CreateVolume, ModifyVolume, DeleteVolume, SetCurrentVolume).
5. Amministratori: elenco (GetAllAdminAccounts), amministratore globale sì/no, ruoli delegati (gruppi del dominio; l'inizializzazione del
   dominio è documentata solo per la riga di comando del server).
6. Liste dinamiche (CreateDistributionList `dynamic`), rinomina di liste e risorse, criteri di conservazione di sistema, manutenzione delle
   caselle (ReIndex, RecalculateMailboxCounts, GetMailbox, FlushCache).
7. Configurazione SAML (API REST ufficiale, autenticazione delle chiamate non indicata).

**Non possibile con le API documentate** (funzioni del pannello documentate solo per la riga di comando del server o per niente): Operazioni,
Notifiche, Sottoscrizioni, amministrazione del Backup e ripristino degli account, Legal hold, criteri HSM e bucket S3, filtro DoS di
ActiveSync, criteri 2FA e credenziali di servizio (`carbonio auth ...`), caricamento dei loghi white-label.

**Avanzamento**:
- ✅ 1. Ogni impostazione (27/12/2026): `tools/attr_catalog.py` ora costruisce tre cataloghi. `accounts/features.json` (583; `scope`
  account / cos; etichette in `tools/feature_labels.py` e `tools/policy_labels.py`, le altre in "avanzate" per nome),
  `domains/domain.json` (223; `tools/domain_labels.py` più le etichette di `tools/config_labels.py` per gli attributi comuni). Scheda
  "Tutte le impostazioni" (AttrTree) sul dominio (GetDomain `applyConfig` 1 = in vigore, 0 = impostato sul dominio) e sulla classe di
  servizio; quella dell'account è "Impostazioni e criteri". Valori multipli e testi lunghi si modificano in una finestra
  (`qt/dialogs.ask_text`). Non ancora verificato su un server reale.
- ✅ 2. Domini e classi di servizio (27/12/2026): CreateDomain, DeleteDomain, CreateCos, CopyCos, RenameCos, DeleteCos (`domains/api.py`,
  `plans.py`); pulsanti nella pagina e nelle schede, voci nel menu "Nuovo"; nome da scrivere prima di un'eliminazione. Non ancora
  verificato su un server reale.
- ✅ 3. Controlli del dominio e rubrica (27/12/2026): `domains/directory.py`, `qt_directory.py` (scheda "Controlli e rubrica"):
  CheckAuthConfig, CheckGalConfig, GetDomainCert, account di sincronizzazione della GAL (GetDataSources, CreateGalSyncAccount,
  SyncGalAccount, DeleteGalSyncAccount). `core/redact.py` maschera gli attributi segreti della directory (elementi `a` chiamati
  `*Password`, `*Key`…) nei log e nelle viste grezze.
  Caricamento e rimozione del certificato di un dominio (28/12/2026, approvato dal manutentore): tre file PEM letti dal disco,
  VerifyCertKey, poi ModifyDomain di `zimbraSSLCertificate` (certificato seguito dalla catena: un'ipotesi) e `zimbraSSLPrivateKey`; la
  chiave non è mai mostrata, scritta nei log o nell'audit. UploadDomCert non è usata (il caricamento che dà il suo `aid` non è nel
  riferimento). Le parole di `verifyResult` non sono elencate: solo true / 1 / valid / ok valgono come accettato. Il riavvio del Proxy
  resta un passo sul server. SAML: lasciato fuori (manutentore 28/12/2026), la sua pagina non dice come autenticare le chiamate.
  Non ancora verificato su un server reale.
- ✅ 4. Volumi di archiviazione (27/12/2026): `servers/volumes.py`, `qt_volumes.py` (scheda della pagina Server): GetAllVolumes,
  CreateVolume, ModifyVolume, SetCurrentVolume, DeleteVolume. Solo per il server delle caselle a cui si collega il profilo (il riferimento
  non dice come indicarne un altro). Tipi 1 / 2 / 10 come nella pagina di riferimento; il volume corrente non si elimina mai. Non ancora
  verificato su un server reale.
- ✅ 5. Amministratori (27/12/2026): modulo `admins` (GetAllAdminAccounts; ModifyAccount di `zimbraIsAdminAccount` solo da
  `admins/api.py`). Togliere l'amministrazione globale è rifiutato per l'account collegato e per l'ultimo amministratore globale. I ruoli
  delegati non si cambiano (documentati solo per la riga di comando del server).
- ✅ 6 (in parte). Rinomina di liste e risorse (RenameDistributionList, RenameCalendarResource) e manutenzione della casella nella scheda
  account (`accounts/maintenance.py`: GetMailbox, RecalculateMailboxCounts, ReIndex avvia / stato / annulla; le parole dello `status` di
  ReIndex non sono elencate nella sua pagina, quelle sconosciute sono mostrate come le dà il server). Liste dinamiche
  (`CreateDistributionList` con `dynamic`, `memberURL`; `zimbraIsACLGroup` inviato come FALSE perché la tabella degli attributi lo segna
  obbligatorio e immutabile in un gruppo dinamico: un'ipotesi da controllare su un server reale). Ancora da fare: criteri di conservazione
  di sistema, FlushCache; 7 (SAML: la sua pagina non dice come autenticare le chiamate, chiedere al manutentore).

- ✅ Release 1.4.0 (28/12/2026, chiesta dal manutentore): fonti ufficiali riguardate (nulla di nuovo), documenti e schermate aggiornati;
  README diviso in due lingue, nuovo aspetto per README e guide (manutentore). Criteri di conservazione di sistema, FlushCache e un campo
  di sola scrittura per le password di collegamento restano aperti (TODO).

**Decisioni**:
- I controlli inviano solo gli attributi elencati nelle loro pagine di riferimento, con i valori salvati sul dominio; la password di
  collegamento è quella che il server restituisce con il dominio o una scritta per il controllo (solo in memoria). SyncGalAccount:
  `by="name"` per l'origine dati (la pagina non elenca i valori di `by`): da verificare su un server reale.
- Le eliminazioni sono rifiutate prima di ogni richiesta finché l'oggetto è in uso (un dominio con account o non contato; una classe di
  servizio usata da account, nominata come predefinita o nei limiti di account di un dominio, o quando un dominio non si è potuto
  contare). `default` e `defaultExternal` non si rinominano né eliminano mai. Il riferimento non dice cosa rifiuta il server stesso: la
  regola di Diamante è quella prudente.
- Nomi delle nuove classi di servizio: lettere, cifre, punto, trattino, trattino basso (regola propria di Diamante; il riferimento non ne
  dà).
- I segreti custoditi nella directory (`*Password`, `zimbraPreAuthKey`, chiavi) non sono in nessun catalogo: mai letti nell'interfaccia,
  mai scritti. Un campo di sola scrittura per le password di collegamento di un LDAP esterno è un passo successivo (TODO).
- Ciò che una maschera della scheda modifica già non è ripetuto nell'albero (`ACCOUNT_ELSEWHERE`, `COS_ELSEWHERE`,
  `domain_labels.ELSEWHERE`); gli indicatori di amministratore di un account restano fuori fino alla pagina Amministratori (passo 5).

## Dopo la 1.4.0 — entrambe le lingue ovunque ✅ (v1.4.1)

**Avanzamento**:
- ✅ Italiano e inglese ovunque (manutentore 28/12/2026: "metti entrambe le lingue ovunque, specie dove manca"): changelog italiano dalla
  0.1.0, ROADMAP e TODO in italiano; guida dei comandi, errori e risultati dei controlli nella lingua delle impostazioni
  (`core/i18n.tr`, `locales/source.it.json`, `cli/localize.py`), testi propri di Qt (`qt/qttexts.py`). Restano in inglese: codice, commit,
  `CLAUDE.md` (istruzioni per lo strumento), `LICENSE` (testo legale), nomi e valori letti da programmi (`--json`, stati Nagios, perfdata).
- ✅ Release 1.4.1 (28/12/2026, chiesta dal manutentore): il README dice come scegliere la lingua dei controlli senza la finestra;
  nessuna richiesta a Carbonio è cambiata.

## Dopo la 1.4.1 — trovare, confrontare e copiare da ovunque ✅ (v1.5.0)

Manutentore, 29/12/2026: le funzioni ci sono ma si raggiungono con difficoltà quando servono; in più
funzioni più comode e intelligenti e una grafica più curata e moderna.

**Avanzamento**:
- ✅ Le stesse azioni su ogni oggetto (`qt/objects.py`): Confronta… e Duplica… per primi in ogni
  scheda e nel menu del clic destro degli elenchi; l'altro oggetto si sceglie cercandolo
  (`PickDialog`), senza scriverne il nome intero. Confronta legge anche risorse e domini.
- ✅ Duplicare un account (il piano di `bulk/clone.py`), una lista (`lists/plans.plan_duplicate`),
  una risorsa (`resources/plans.plan_duplicate`); la classe di servizio si copiava già.
- ✅ Una sola casella di ricerca per oggetti, pagine e azioni; sezione «Cerca e confronta»; Panoramica
  con i riquadri di partenza; nuova grafica (`qt/theme.py`, `tools/make_ui_assets.py`); sezioni delle
  schede che vanno a capo e moduli che si adattano (`qt/tabs.py`); elenchi che si riempiono da soli.
- ✅ Confronta a parole (`compare/words.py`): etichette dai moduli delle schede, poi dai cataloghi
  sotto il loro gruppo; valori come nelle schede; nomi tecnici nel suggerimento, in una colonna del
  report e dietro un interruttore. Usato dalla pagina, dal testo della riga di comando, dal report e da Operazioni massive.
- ✅ Ogni scheda: sezioni in un elenco a sinistra (`SectionTabs.set_side`, impostato da
  `ObjectCard`), sotto dei titoli dove sono tante (`ObjectCard.add_tab_group`). `ReflowArea` adatta
  una sezione per gradi: colonne una sotto l'altra, poi etichette dei moduli sopra i campi.
- ✅ Gli elenchi accanto a una scheda tengono le colonne dentro la propria larghezza (`qt/page.keep_in_width`).
- ✅ Duplicare un dominio (`domains/plans.plan_duplicate_domain`, CreateDomain con attributi).
- ✅ Release 1.5.0 (29/12/2026, chiesta dal manutentore): fonti ufficiali riguardate (nulla di nuovo),
  schermate nuove, suggerimento leggibile nella casella di ricerca attiva.

**Decisioni**:
- Nessuna richiesta nuova: CreateAccount, CreateDistributionList, AddDistributionListMember,
  CreateCalendarResource, GetCalendarResource e GetDomain erano già usate. Non ancora verificato
  su un server reale.
- Una copia non prende mai password, alias, posta o proprietari del modello; è sempre un piano
  confermato nella solita finestra (simulazione, modalità scrittura, registro).
- Gli elenchi si leggono da soli solo se la password è salvata: non si chiede nulla solo per
  aprire una pagina.
- Copia di un dominio (scelta fatta senza il manutentore, che può cambiarla): solo i valori impostati
  sul dominio stesso, tra quelli che Diamante può scrivere. Mai: stato, tipo, descrizione e note,
  nomi host, i gruppi «access», «external» e «calendar» (indirizzi del modello e collegamenti a
  servizi esterni), tutto ciò che ha nome di certificato, chiave o password. I gruppi «auth», «gal»,
  «galsync» e «autoprov» solo su richiesta. Un dominio alias viene rifiutato. Ciò che resta al
  modello è nominato nel piano, una nota per voce.

