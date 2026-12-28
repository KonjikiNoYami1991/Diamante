<p align="center"><img src="diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Contribuire a Diamante</h1>

<p align="center"><em>Regole, modo di lavorare e release</em></p>

<p align="center"><a href="CONTRIBUTING.md">English</a> · <b>Italiano</b></p>

<p align="center">
  <a href="README.it.md">Inizio</a> ·
  <a href="CHANGELOG.it.md">Novità</a> ·
  <a href="docs/REAL_SERVER_CHECKS.it.md">Controlli su un server reale</a> ·
  <a href="docs/SOURCES.it.md">Fonti ufficiali</a> ·
  <a href="SECURITY.it.md">Sicurezza</a> ·
  <b>Contribuire</b>
</p>

---

Grazie per l'aiuto! Leggi prima queste regole: servono a poter condividere il progetto in sicurezza.

## Regole di base

- **Niente di specifico di un ambiente nel codice**: nessun nome host, dominio, porta, percorso, nome
  utente o nome di organizzazione reale. Tutto arriva dai profili o da ciò che scrive l'utente.
- **Nessun segreto su disco** e **nessun segreto nei log**: le password vanno nel portachiavi del
  sistema tramite `diamante.core.secrets`; tutto ciò che si registra o si mostra passa da
  `diamante.core.redact`.
- **Sola lettura per impostazione predefinita**: ogni azione che cambia lo stato del server richiede
  la modalità scrittura del profilo, una conferma che mostra esattamente cosa cambia, la simulazione
  e una voce nel registro di audit.
- **Niente PowerShell, nessun codice generato o compilato durante l'esecuzione, nessun trucco con i
  sottoprocessi.**
- Tutte le chiamate SOAP passano da `diamante.core.soap.SoapClient`.
- Prima di implementare una richiesta SOAP, leggi la sua pagina nella documentazione ufficiale e
  aggiungi un test con una risposta simulata. Non inventare attributi. Aggiungi la richiesta, con il
  link, a [docs/SOURCES.md](docs/SOURCES.md) e a [docs/SOURCES.it.md](docs/SOURCES.it.md) (un test lo
  controlla).
- I dati dei test usano solo `example.org` / `mail.example.org`. Non mettere mai nel repository dati
  reali, esportazioni o schermate con dati reali.
- Non usare loghi, colori o schermate di Zextras/Carbonio come identità del progetto.

## Come si lavora

1. Crea un ambiente virtuale e lancia `pip install -e .[dev]`.
2. Fai modifiche piccole e facili da rivedere.
3. Lancia `ruff check .`, `ruff format --check .` e `pytest`: devono passare tutti.
4. Aggiorna `CHANGELOG.md` e `CHANGELOG.it.md` (e i due README quando cambia il comportamento;
   `python tools/screenshots.py` ricrea le loro schermate quando cambia l'interfaccia).
5. Codice, commenti, docstring e messaggi di commit in inglese; i testi dell'interfaccia vanno in
   `diamante/locales/it.json` **e** `en.json` (un test verifica che abbiano le stesse chiavi).
6. README, guide e note di rilascio esistono in inglese e in italiano (`NOME.md` e `NOME.it.md`):
   cambiali insieme (un test ne confronta la struttura).

## Pubblicare una release

1. Aumenta `__version__` in `diamante/__init__.py` e sposta le note `Unreleased` di `CHANGELOG.md` e
   `CHANGELOG.it.md` sotto la nuova versione. La descrizione della release è fatta da entrambi
   (`tools/release_notes.py`), con le stesse sezioni e lo stesso numero di voci.
2. Se vuoi, costruisci in locale: `pip install -e .[build]` e poi `python tools/build.py`.
3. Fai il commit, poi crea e invia il tag: `git tag v<versione>` e `git push origin v<versione>`. Il
   workflow Release rifiuta un tag diverso da `__version__`, esegue i test su Windows, Linux e macOS,
   costruisce e prova i pacchetti di ognuno (eseguibili Windows, AppImage Linux, zip dell'app macOS) e
   li pubblica con un unico `SHA256SUMS.txt`. "Run workflow" sul workflow Release fa una build di prova
   di tutti e tre senza pubblicare nulla (i file restano come artefatti del workflow).

## Aggiungere un modulo

Crea `diamante/modules/<nome>/`, registra un `ModuleInfo` (chiave del titolo, diritti necessari, se
scrive, pagina dell'interfaccia, sotto-comandi) e aggiungi i test. Vedi `docs/ROADMAP.md` (in inglese).
