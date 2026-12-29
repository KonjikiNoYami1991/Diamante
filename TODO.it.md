# Da fare

[English](TODO.md) · **Italiano**

Elenco breve di ciò che resta da fare, in ordine. Dettagli, decisioni e domande aperte sono in
[docs/ROADMAP.it.md](docs/ROADMAP.it.md); ciò che è fatto ma non ancora pubblicato è in
[CHANGELOG.it.md](CHANGELOG.it.md) (`[Unreleased]`). Una voce si spunta nello stesso commit del
lavoro.

## Fatto: M19 (v1.2.0)

- [x] Chiudere M19: versione 1.2.0 (CHANGELOG, ROADMAP, README; nessun tag se non richiesto)

### Password non salvata (come "Chiedi la password" di FileZilla)

Deciso l'11/12/2026: chiesta una volta, tenuta in memoria solo per la sessione.

- [x] Nucleo: `secrets.require_password` → portachiavi, poi questa sessione, poi la domanda;
      `secrets.remember_session` / `forget_session`; la domanda dell'interfaccia si può chiamare
      da qualunque thread (`diamante/qt/password.py`); test (`tests/test_secrets_session.py`).
- [x] Interfaccia: installare la domanda nella finestra principale; dimenticare le password scritte
      quando cambia il profilo attivo; riconoscere il ruolo dopo che la password è stata scritta
      (all'avvio non si chiede nulla: la Panoramica dice di premere Aggiorna).
- [x] Modulo del profilo: casella "Salva la password nel portachiavi di sistema" (attiva per i nuovi
      profili); se tolta → la voce del portachiavi viene eliminata, la password scritta vale per la
      sessione; Test connessione funziona con quella.
- [x] Riga di comando: chiedere nel terminale; senza terminale i comandi `check` escono con UNKNOWN (3)
      e dicono che la password va salvata; `diamante profile forget-password NOME`.
- [x] README (EN + IT), SECURITY.md, CHANGELOG, ROADMAP.

### Scelta del profilo

Deciso l'11/12/2026: il profilo attivo si cambia solo da Menu → Profili.

- [x] Barra in alto: la tendina dei profili diventa un'etichetta con il nome del profilo attivo.
- [x] Menu → Profili: pulsante "Usa questo profilo"; il profilo attivo è segnato nell'elenco.
- [x] Operazioni massive e Confronta: menu dei profili mostrati solo se ne è salvato più di uno.

### Revisione delle pagine (19e), una per una con schermate prima/dopo

- [x] Panoramica, Account, Liste, Risorse, Code di posta, Accessi e blocchi
- [x] Salute, Storico, Doctor, Onboarding, Operazioni massive, Firme, Casella
- [x] Sorveglianza
- [x] Agende
- [x] Confronta: le date Da/A sono tagliate ("-12-11")
- [x] Domini e classi di servizio: colonne tagliate, spazio vuoto a destra
- [x] Chi ha accesso
- [x] Ricerche inverse
- [x] Trova
- [x] Report
- [x] Limitare gli elenchi di domini di un amministratore delegato ai suoi (ROADMAP, punto aperto 5)

## Fatto: v1.3.0

- [x] Finestra da programma desktop, maschere per account, domini, classi di servizio, server e
      configurazione globale, quota unificata in sola lettura, pagina delle fonti (vedi CHANGELOG)
- [x] Pacchetti con Python 3.14, test dalla 3.12 alla 3.15, GitHub Actions aggiornate

## Fatto: v1.4.0, tutto ciò che fa la console di amministrazione

Manutentore, 27/12/2026: "prosegui, completa il progetto". L'elenco di ciò che mancava, ricavato
dalla guida ufficiale del pannello di amministrazione, è in docs/ROADMAP.it.md ("Dopo la 1.3.0 —
al pari della console").

- [x] Ogni impostazione dei domini (scheda Tutte le impostazioni, `domains/domain.json`), delle classi
      di servizio e degli account (`accounts/features.json` più ampio); finestra per i valori multipli
      e i testi lunghi
- [x] Creare, copiare, rinominare, eliminare domini e classi di servizio
- [x] Dominio: prova dell'autenticazione LDAP/AD (CheckAuthConfig), CheckGalConfig, account di
      sincronizzazione della GAL, lettura del certificato (GetDomainCert)
- [x] Certificato del dominio: caricamento (VerifyCertKey, poi ModifyDomain di zimbraSSLCertificate /
      zimbraSSLPrivateKey) e rimozione (manutentore, 28/12/2026)
- [x] Server: volumi di archiviazione (del server a cui si collega il profilo)
- [x] Pagina Amministratori (elenco; dai / togli l'amministrazione globale). Ruoli delegati: nessuna API
      documentata (solo riga di comando del server)
- [x] Rinomina di liste e risorse
- [x] Manutenzione della casella nella scheda account (GetMailbox, RecalculateMailboxCounts, ReIndex)
- [x] Liste dinamiche: crearle con la regola dei membri, cambiare la regola

Restano aperti; ognuno richiede il manutentore o un'API documentata:

- [ ] Criteri di conservazione di sistema (la guida di amministrazione li nomina solo per le classi di
      servizio e il Backup; formato di `lifetime` non indicato: chiedere prima di costruirli), FlushCache
- [ ] Configurazione SAML: lasciata fuori (manutentore, 28/12/2026) finché la sua pagina ufficiale non
      dice come autenticare le chiamate
- [ ] Password di collegamento degli LDAP esterni (campo di sola scrittura, mai mostrato)

## Fatto: v1.4.1, italiano e inglese ovunque

- [x] Changelog, ROADMAP e TODO nelle due lingue; riga di comando, errori e risultati dei controlli
      nella lingua delle impostazioni

## Fatto: v1.5.0, trovare, confrontare, copiare da ovunque; una grafica più curata

Manutentore, 29/12/2026: «funziona ed è piena di funzioni, ma a ricerche, confronti o copie di un
utente o di un oggetto qualsiasi si arriva con difficoltà; funzioni comode e intelligenti; grafica più moderna».

- [x] Confronta… e Duplica… su ogni scheda e nel menu del clic destro; confronto di risorse e domini
- [x] Duplicare un account, una lista, una risorsa (classe di servizio: c'era già)
- [x] Una sola casella di ricerca per oggetti, pagine e azioni; sezione «Cerca e confronta»
- [x] Panoramica con i riquadri di partenza; nuova grafica; sezioni delle schede che vanno a capo; moduli che si adattano
- [x] Duplicare un dominio (solo impostazioni; mai stato, nomi host, certificato, chiavi, password;
      directory esterna su richiesta: il manutentore può cambiare questa scelta)
- [x] Valori a parole nella tabella di Confronta, nel testo della riga di comando e nel report (nomi tecnici su richiesta)
- [x] Elenchi accanto a una scheda: colonne dentro la larghezza, nessuna barra di scorrimento laterale
- [x] Ogni scheda: sezioni in un elenco sulla sinistra (a gruppi dove sono tante); moduli che
      mettono le etichette sopra i campi se la scheda è stretta

## Più avanti

- [ ] Verificare su un server Carbonio reale i punti aperti della ROADMAP segnati "→ verificare su un
      server reale" (finora sono state provate solo poche letture): controlli in sola lettura in
      [docs/REAL_SERVER_CHECKS.it.md](docs/REAL_SERVER_CHECKS.it.md).
- [ ] Accesso 2FA / TOTP (ROADMAP, punto aperto 2): servono un procedimento documentato e la decisione del
      manutentore.
- [ ] Quota unificata (Carbonio 26.06+): in sola lettura nelle schede (ROADMAP, punto aperto 30);
      confermare porta, percorso e unità su un server reale, poi chiedere al manutentore se scriverla.
