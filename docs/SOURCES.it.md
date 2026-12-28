<p align="center"><img src="../diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Fonti ufficiali</h1>

<p align="center"><em>Su cosa è costruito Diamante, con un link per ogni pezzo</em></p>

<p align="center"><a href="SOURCES.md">English</a> · <b>Italiano</b></p>

<p align="center">
  <a href="../README.it.md">Inizio</a> ·
  <a href="../CHANGELOG.it.md">Novità</a> ·
  <a href="REAL_SERVER_CHECKS.it.md">Controlli su un server reale</a> ·
  <b>Fonti ufficiali</b> ·
  <a href="../SECURITY.it.md">Sicurezza</a> ·
  <a href="../CONTRIBUTING.it.md">Contribuire</a>
</p>

---

Su cosa è costruito Diamante, con un link per ogni pezzo, perché chiunque possa verificarlo. Ultimo
controllo completo: **22/12/2026**; versioni riguardate il **28/12/2026**: niente di nuovo. Un test
(`tests/test_sources.py`) fallisce se qui manca una richiesta usata dal codice, o se la pagina ne
elenca una non più usata.

- [Versioni controllate](#versioni-controllate)
- [Cosa non è documentato, e cosa fa Diamante](#cosa-non-è-documentato-e-cosa-fa-diamante)
- [Accesso e protocollo](#accesso-e-protocollo)
- [Richieste SOAP](#richieste-soap)
- [Quota unificata (REST)](#quota-unificata-rest)
- [Impostazioni e attributi](#impostazioni-e-attributi)
- [Concetti della guida di amministrazione](#concetti-della-guida-di-amministrazione)
- [Standard DNS della posta](#standard-dns-della-posta)
- [Come ricontrollare](#come-ricontrollare)

## Versioni controllate

| Fonte | Versione | Risultato al 22/12/2026 |
|---|---|---|
| [Documentazione delle API SOAP](https://docs.zextras.com/apidoc/api-reference/index.html) | 4.36.3 | Ogni richiesta inviata dai test è stata confrontata con la sua pagina: nessun campo sconosciuto o deprecato. |
| [Tabella degli attributi](https://docs.zextras.com/attr/index.html) ([dati](https://docs.zextras.com/attr/attrs.js)) | 5.5.0 | Ogni attributo nel codice esiste e appartiene al tipo di oggetto giusto; i cataloghi delle impostazioni sono generati da qui. |
| [Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html) | 1.0.0-BETA | Sola lettura, vedi sotto. |
| [Changelog di Carbonio](https://docs.zextras.com/carbonio/html/upgrade/changelogs.html) | [26.3.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.03.0.html), [26.6.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.06.0.html), [26.9.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.09.0.html) | Letti per le modifiche che riguardano Diamante. La 26.9.0 era l'ultima elencata. |

Zextras scrive la stessa release come "26.06" o "26.6.0"; qui significano la stessa cosa.

**Versioni di Carbonio.** Diamante è scritto per le versioni qui sopra. Non è indicata una versione
minima, perché nessuna è stata provata. Su un server reale (Carbonio 26.9, versione SOAP 4.36.6,
15/12/2026) si sono viste solo poche cose, tutte in lettura: il riconoscimento del ruolo dell'account, i
domini e le classi di servizio che può vedere, e `GetQuotaUsage` che risponde senza limiti. Tutto il
resto, e ogni scrittura, è provato solo con risposte simulate; l'elenco di cosa controllare è in
[REAL_SERVER_CHECKS.it.md](REAL_SERVER_CHECKS.it.md).

## Cosa non è documentato, e cosa fa Diamante

| Argomento | Cosa dicono le fonti | Cosa fa Diamante |
|---|---|---|
| **Accesso a due fattori** | Dalla [26.6.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.06.0.html) (CO-3809) `AuthRequest` non può saltare il secondo fattore. Le pagine di `AuthRequest` per [amministratori](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/Auth.html) e [utenti](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/Auth.html) non descrivono nessun campo per il codice. | Un account con la 2FA attiva non può accedere; l'errore lo dice. Per supportarla serve una procedura documentata (punto aperto 2 della [ROADMAP](ROADMAP.it.md), in inglese). |
| **Quota unificata: indirizzo e unità** | La [Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html) indica percorsi e campi, non la porta pubblica, un prefisso del percorso o l'unità dei numeri. | La chiede sulla porta admin, o all'indirizzo impostato nel profilo; mostra il numero com'è, con la dimensione "se in byte". |
| **Quota unificata: modifica** | La stessa API ha `PUT` e `DELETE` per i limiti. | Non offerta: un limite scritto nell'unità sbagliata potrebbe bloccare le caselle. Da decidere dopo un controllo su un server reale. |
| **`GetQuotaUsage` con la quota unificata** | Ancora nella [documentazione](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetQuotaUsage.html), non segnata come deprecata; sul server reale citato sopra dava limite 0 per ogni account. | Salute, `check quota` e Storico la usano ancora (solo posta). Senza limiti lo dicono e mostrano le caselle più grandi. |
| **Certificato del dominio** | La tabella degli attributi indica `zimbraSSLCertificate` e `zimbraSSLPrivateKey`; non dice come aggiungere la catena delle autorità, e [UploadDomCert](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/UploadDomCert.html) richiede un caricamento che non è descritto. | Verifica i file con `VerifyCertKey`, poi salva con `ModifyDomain` il certificato seguito dalla catena. Il Proxy si riavvia a mano sul server. |
| **SAML** | La pagina della sua API REST non dice come autenticare le chiamate. | Non offerto. |

## Accesso e protocollo

- [Panoramica della documentazione delle API](https://docs.zextras.com/carbonio/html/develop/toc.html) e
  [tutte le API](https://docs.zextras.com/carbonio/html/develop/api-reference.html)
- [Autenticazione API SOAP](https://docs.zextras.com/carbonio/html/develop/api-authentication/soap-api-auth.html): usata per tutto
  tranne la quota unificata
- [Autenticazione API REST](https://docs.zextras.com/carbonio/html/develop/api-authentication/rest-api-auth.html): il cookie
  `ZM_ADMIN_AUTH_TOKEN`, usato per la quota unificata
- [Autenticazione API GraphQL](https://docs.zextras.com/carbonio/html/develop/api-authentication/graphql-api-auth.html): oggi non usata

## Richieste SOAP

Le richieste di "scrittura" partono solo con la modalità scrittura attiva, dopo una conferma, e sono
annotate nel registro di audit.

### Amministrazione (`urn:zimbraAdmin`)

[Elenco del servizio](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/service-summary.html)

| Richiesta | Tipo | Usata da |
|---|---|---|
| [AddAccountAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/AddAccountAlias.html) | scrittura | Account |
| [AddDistributionListAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/AddDistributionListAlias.html) | scrittura | Liste di distribuzione |
| [AddDistributionListMember](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/AddDistributionListMember.html) | scrittura | Account |
| [Auth](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/Auth.html) | accesso | Accesso |
| [CheckAuthConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CheckAuthConfig.html) | lettura | Domini e classi di servizio |
| [CheckGalConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CheckGalConfig.html) | lettura | Domini e classi di servizio |
| [CheckHealth](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CheckHealth.html) | lettura | Salute |
| [CopyCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CopyCos.html) | scrittura | Domini e classi di servizio |
| [CountAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CountAccount.html) | lettura | Domini e classi di servizio |
| [CreateAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateAccount.html) | scrittura | Account, Operazioni massive |
| [CreateCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateCalendarResource.html) | scrittura | Risorse |
| [CreateCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateCos.html) | scrittura | Domini e classi di servizio |
| [CreateDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateDistributionList.html) | scrittura | Liste di distribuzione |
| [CreateDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateDomain.html) | scrittura | Domini e classi di servizio |
| [CreateGalSyncAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateGalSyncAccount.html) | scrittura | Domini e classi di servizio |
| [CreateVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateVolume.html) | scrittura | Server e configurazione |
| [DelegateAuth](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DelegateAuth.html) | accesso | Accesso |
| [DeleteAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteAccount.html) | scrittura | Account |
| [DeleteCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteCalendarResource.html) | scrittura | Risorse |
| [DeleteCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteCos.html) | scrittura | Domini e classi di servizio |
| [DeleteDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteDistributionList.html) | scrittura | Liste di distribuzione |
| [DeleteDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteDomain.html) | scrittura | Domini e classi di servizio |
| [DeleteGalSyncAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteGalSyncAccount.html) | scrittura | Domini e classi di servizio |
| [DeleteVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteVolume.html) | scrittura | Server e configurazione |
| [GetAccountMembership](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAccountMembership.html) | lettura | Account |
| [GetAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAccount.html) | lettura | Account, Operazioni massive, Confronta, Accessi e blocchi, Chi ha fatto l'accesso |
| [GetAllAdminAccounts](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllAdminAccounts.html) | lettura | Amministratori |
| [GetAllCalendarResources](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllCalendarResources.html) | lettura | Risorse |
| [GetAllConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllConfig.html) | lettura | Server e configurazione |
| [GetAllCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllCos.html) | lettura | Account, Domini e classi di servizio |
| [GetAllDistributionLists](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllDistributionLists.html) | lettura | Report |
| [GetAllDomains](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllDomains.html) | lettura | Domini e classi di servizio, Salute |
| [GetAllEffectiveRights](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllEffectiveRights.html) | lettura | Chi ha fatto l'accesso |
| [GetAllServers](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllServers.html) | lettura | Domini e classi di servizio, Salute, Server e configurazione |
| [GetAllVolumes](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllVolumes.html) | lettura | Server e configurazione |
| [GetCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetCalendarResource.html) | lettura | Risorse |
| [GetCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetCos.html) | lettura | Operazioni massive, Confronta, Domini e classi di servizio |
| [GetDataSources](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDataSources.html) | lettura | Domini e classi di servizio |
| [GetDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDistributionList.html) | lettura | Account, Operazioni massive, Confronta, Liste di distribuzione, Report |
| [GetDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDomain.html) | lettura | Domini e classi di servizio |
| [GetDomainCert](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDomainCert.html) | lettura | Domini e classi di servizio |
| [GetGrants](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetGrants.html) | lettura | Account, Report |
| [GetMailQueueInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetMailQueueInfo.html) | lettura | Salute |
| [GetMailQueue](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetMailQueue.html) | lettura | Code di posta |
| [GetMailbox](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetMailbox.html) | lettura | Account |
| [GetQuotaUsage](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetQuotaUsage.html) | lettura | Salute |
| [GetServerStats](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetServerStats.html) | lettura | Salute |
| [GetServer](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetServer.html) | lettura | Server e configurazione |
| [GetServiceStatus](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetServiceStatus.html) | lettura | Salute |
| [GetSessions](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetSessions.html) | lettura | Accessi e blocchi |
| [GetShareInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetShareInfo.html) | lettura | Report |
| [GetVersionInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetVersionInfo.html) | lettura | Accesso, Test connessione |
| [GrantRight](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GrantRight.html) | scrittura | Account |
| [MailQueueAction](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/MailQueueAction.html) | scrittura | Code di posta |
| [MailQueueFlush](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/MailQueueFlush.html) | scrittura | Code di posta |
| [ModifyAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyAccount.html) | scrittura | Account, Amministratori, Operazioni massive |
| [ModifyCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyCalendarResource.html) | scrittura | Risorse |
| [ModifyConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyConfig.html) | scrittura | Server e configurazione |
| [ModifyCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyCos.html) | scrittura | Operazioni massive, Domini e classi di servizio |
| [ModifyDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyDistributionList.html) | scrittura | Operazioni massive, Liste di distribuzione |
| [ModifyDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyDomain.html) | scrittura | Domini e classi di servizio |
| [ModifyServer](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyServer.html) | scrittura | Server e configurazione |
| [ModifyVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyVolume.html) | scrittura | Server e configurazione |
| [ReIndex](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ReIndex.html) | scrittura | Account |
| [RecalculateMailboxCounts](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RecalculateMailboxCounts.html) | scrittura | Account |
| [RemoveAccountAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RemoveAccountAlias.html) | scrittura | Account |
| [RemoveDistributionListAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RemoveDistributionListAlias.html) | scrittura | Liste di distribuzione |
| [RemoveDistributionListMember](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RemoveDistributionListMember.html) | scrittura | Account |
| [RenameAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameAccount.html) | scrittura | Account |
| [RenameCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameCalendarResource.html) | scrittura | Risorse |
| [RenameCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameCos.html) | scrittura | Domini e classi di servizio |
| [RenameDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameDistributionList.html) | scrittura | Liste di distribuzione |
| [RevokeRight](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RevokeRight.html) | scrittura | Account |
| [SearchDirectory](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SearchDirectory.html) | lettura | Trova, Report, Ricerche inverse |
| [SetCurrentVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SetCurrentVolume.html) | scrittura | Server e configurazione |
| [SetPassword](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SetPassword.html) | scrittura | Account |
| [SyncGalAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SyncGalAccount.html) | scrittura | Domini e classi di servizio |
| [VerifyCertKey](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/VerifyCertKey.html) | lettura | Domini e classi di servizio |

### Account (`urn:zimbraAccount`)

[Elenco del servizio](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/service-summary.html)

| Richiesta | Tipo | Usata da |
|---|---|---|
| [Auth](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/Auth.html) | accesso | Accesso |
| [CreateSignature](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/CreateSignature.html) | scrittura | Firme |
| [EndSession](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/EndSession.html) | scrittura | Accessi e blocchi |
| [GetInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetInfo.html) | lettura | Test connessione |
| [GetPrefs](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetPrefs.html) | lettura | Firme |
| [GetSignatures](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetSignatures.html) | lettura | Firme |
| [GetVersionInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetVersionInfo.html) | lettura | Test connessione |
| [ModifyPrefs](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/ModifyPrefs.html) | scrittura | Firme |
| [ModifySignature](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/ModifySignature.html) | scrittura | Firme |

### Posta (`urn:zimbraMail`)

[Elenco del servizio](https://docs.zextras.com/apidoc/api-reference/zimbraMail/service-summary.html)

| Richiesta | Tipo | Usata da |
|---|---|---|
| [CreateWaitSet](https://docs.zextras.com/apidoc/api-reference/zimbraMail/CreateWaitSet.html) | lettura (sorveglianza) | Sorveglianza |
| [DestroyWaitSet](https://docs.zextras.com/apidoc/api-reference/zimbraMail/DestroyWaitSet.html) | lettura (sorveglianza) | Sorveglianza |
| [FolderAction](https://docs.zextras.com/apidoc/api-reference/zimbraMail/FolderAction.html) | scrittura | Operazioni massive |
| [GetFolder](https://docs.zextras.com/apidoc/api-reference/zimbraMail/GetFolder.html) | lettura | Operazioni massive, Casella |
| [GetFreeBusy](https://docs.zextras.com/apidoc/api-reference/zimbraMail/GetFreeBusy.html) | lettura | Agende |
| [GetMsg](https://docs.zextras.com/apidoc/api-reference/zimbraMail/GetMsg.html) | lettura | Casella |
| [Search](https://docs.zextras.com/apidoc/api-reference/zimbraMail/Search.html) | lettura | Agende, Casella |
| [WaitSet](https://docs.zextras.com/apidoc/api-reference/zimbraMail/WaitSet.html) | lettura (sorveglianza) | Sorveglianza |

`FolderAction` è usata solo per dare e togliere condivisioni di cartelle (`grant`, `!grant`). Le pagine
non elencate (Onboarding, Doctor, Chi ha accesso, Storico…) funzionano tramite quelle qui sopra.

## Quota unificata (REST)

[Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html), solo `GET`, codice in `diamante/modules/accounts/quota.py`:

| Percorso | Mostrato in |
|---|---|
| `/admin/quota/accounts/{accountId}` | Scheda account: spazio usato (posta, file, chat), limite e da dove viene, stato |
| `/admin/quota/cos/{cosId}` | Scheda della classe di servizio: limite |
| `/admin/quota/config/domains/{domainId}` | Scheda del dominio: limite |

## Impostazioni e attributi

Le impostazioni di account, classi di servizio, domini, server e configurazione globale vengono dalla
[tabella degli attributi](https://docs.zextras.com/attr/index.html) (presentata anche nella
[guida di amministrazione](https://docs.zextras.com/carbonio/html/attrs/toc.html)). `tools/attr_catalog.py` ne trasforma i
[dati](https://docs.zextras.com/attr/attrs.js) in tre cataloghi:

| Catalogo | Impostazioni | Pagina |
|---|---|---|
| `diamante/modules/accounts/features.json` | 583 | Account, *Impostazioni e criteri*; classi di servizio, *Tutte le impostazioni* |
| `diamante/modules/domains/domain.json` | 223 | Domini, *Tutte le impostazioni* |
| `diamante/modules/servers/config.json` | 730 | Server e configurazione |

Le impostazioni deprecate sono escluse; un vecchio valore si vede ancora in *Tutti gli attributi* di un
account. Sono esclusi anche i segreti (password di collegamento, chiavi) e i valori che il server
scrive da solo. Le etichette sono scritte dal progetto (`tools/feature_labels.py`,
`tools/policy_labels.py`, `tools/domain_labels.py`, `tools/config_labels.py`); un'impostazione
senza etichetta è mostrata con il suo nome nel gruppo *Avanzate*.

## Concetti della guida di amministrazione

- [Stati degli account](https://docs.zextras.com/carbonio/html/adminpanel/domains/account_status.html)
- [Quota di spazio degli account](https://docs.zextras.com/carbonio/html/adminpanel/domains/account_quota.html)
- [Alias degli account](https://docs.zextras.com/carbonio/html/adminpanel/domains/account_alias.html)
- [Amministratori delegati di dominio](https://docs.zextras.com/carbonio/html/adminpanel/domains/delegated_admin.html) e
  [ruoli amministrativi](https://docs.zextras.com/carbonio/html/adminpanel/adminroles.html)
- [Liste di distribuzione](https://docs.zextras.com/carbonio/html/adminpanel/domains/distrib_list.html) e
  [risorse](https://docs.zextras.com/carbonio/html/adminpanel/domains/resources.html)
- [Classi di servizio](https://docs.zextras.com/carbonio/html/adminpanel/cos.html)
- [Riga di comando di Carbonio](https://docs.zextras.com/carbonio/html/cli_commands/toc.html), solo per capirne il comportamento: Diamante
  non esegue mai questi comandi

## Standard DNS della posta

Usati dal Doctor e da `diamante check dns`:
SPF [RFC 7208](https://www.rfc-editor.org/rfc/rfc7208),
DMARC [RFC 7489](https://www.rfc-editor.org/rfc/rfc7489),
DKIM [RFC 6376](https://www.rfc-editor.org/rfc/rfc6376),
null MX [RFC 7505](https://www.rfc-editor.org/rfc/rfc7505).
Le richieste DNS usano [dnspython](https://dnspython.readthedocs.io/).

## Come ricontrollare

A ogni release, e prima di cambiare una richiesta:

1. Apri la [documentazione SOAP](https://docs.zextras.com/apidoc/api-reference/index.html) e confronta la versione con la tabella qui sopra; se è
   cambiata, rileggi le pagine delle richieste coinvolte.
2. Leggi i [changelog](https://docs.zextras.com/carbonio/html/upgrade/changelogs.html) delle release uscite nel frattempo.
3. Scarica [attrs.js](https://docs.zextras.com/attr/attrs.js) ed esegui `python tools/attr_catalog.py attrs.js`: le
   differenze nei due cataloghi mostrano le impostazioni nuove, cambiate e deprecate.
4. Cerca una nuova versione della [Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html).
5. Aggiorna questa pagina, quella inglese, i due changelog e i punti aperti della
   [ROADMAP](ROADMAP.md).
