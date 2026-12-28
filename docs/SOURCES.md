<p align="center"><img src="../diamante/assets/diamante.png" width="72" alt=""></p>

<h1 align="center">Official sources</h1>

<p align="center"><em>What Diamante is built on, with a link for each piece</em></p>

<p align="center"><b>English</b> · <a href="SOURCES.it.md">Italiano</a></p>

<p align="center">
  <a href="../README.md">Home</a> ·
  <a href="../CHANGELOG.md">Changelog</a> ·
  <a href="REAL_SERVER_CHECKS.md">Real server checks</a> ·
  <b>Official sources</b> ·
  <a href="../SECURITY.md">Security</a> ·
  <a href="../CONTRIBUTING.md">Contributing</a>
</p>

---

What Diamante is built on, with a link for each piece, so that anybody can check it.
Last full check: **2026-12-22**; versions looked at again on **2026-12-28**: nothing new. A test (`tests/test_sources.py`) fails if a request used
by the code is missing here, or if this page lists one that is no longer used.

- [Versions checked](#versions-checked)
- [What is not documented, and what Diamante does](#what-is-not-documented-and-what-diamante-does)
- [Sign-in and protocol](#sign-in-and-protocol)
- [SOAP requests](#soap-requests)
- [Unified quota (REST)](#unified-quota-rest)
- [Settings and attributes](#settings-and-attributes)
- [Concepts from the administration guide](#concepts-from-the-administration-guide)
- [Mail DNS standards](#mail-dns-standards)
- [How to check again](#how-to-check-again)

## Versions checked

| Source | Version | Result on 2026-12-22 |
|---|---|---|
| [SOAP API reference](https://docs.zextras.com/apidoc/api-reference/index.html) | 4.36.3 | Every request the tests send was compared with its page: no unknown or deprecated field. |
| [Attribute table](https://docs.zextras.com/attr/index.html) ([data](https://docs.zextras.com/attr/attrs.js)) | 5.5.0 | Every attribute in the code exists and belongs to the right kind of object; the setting catalogues are generated from it. |
| [Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html) | 1.0.0-BETA | Read only, see below. |
| [Carbonio changelogs](https://docs.zextras.com/carbonio/html/upgrade/changelogs.html) | [26.3.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.03.0.html), [26.6.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.06.0.html), [26.9.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.09.0.html) | Read for changes that affect Diamante. 26.9.0 was the latest one listed. |

Zextras writes the same release as "26.06" or "26.6.0"; both mean the same here.

**Carbonio versions.** Diamante is written for the versions above. No minimum version is
stated, because none was tested. On a real server (Carbonio 26.9, SOAP version 4.36.6,
2026-12-15) only a few things were seen, all by reading: finding the role of the account,
the domains and classes of service it may see, and `GetQuotaUsage` answering without
limits. Everything else, and every write, is tested against mocked responses only; the
list of what to check is in [REAL_SERVER_CHECKS.md](REAL_SERVER_CHECKS.md).

## What is not documented, and what Diamante does

| Topic | What the sources say | What Diamante does |
|---|---|---|
| **Two-factor sign-in** | Since [26.6.0](https://docs.zextras.com/carbonio/html/upgrade/changelogs/changelog-26.06.0.html) (CO-3809) `AuthRequest` cannot skip the second factor. The pages of [admin](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/Auth.html) and [user](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/Auth.html) `AuthRequest` describe no field for the code. | An account with 2FA enabled cannot sign in; the error says so. Support needs a documented flow (open point 2 of the [ROADMAP](ROADMAP.md)). |
| **Unified quota: address and unit** | The [Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html) gives paths and fields, not the public port, a path prefix or the unit of the numbers. | Asks on the admin port, or at the address set in the profile; shows the number as it is, with its size "if in bytes". |
| **Unified quota: changing it** | The same API has `PUT` and `DELETE` for limits. | Not offered: a limit written in the wrong unit could block mailboxes. To be decided after a check on a real server. |
| **`GetQuotaUsage` with the unified quota** | Still in the [reference](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetQuotaUsage.html), not marked deprecated; on the real server above it gave limit 0 for every account. | Health, `check quota` and History still use it (mail only). Without limits they say so and show the largest mailboxes. |
| **Domain certificate** | The attribute table names `zimbraSSLCertificate` and `zimbraSSLPrivateKey`; it does not say how to add the authority chain, and [UploadDomCert](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/UploadDomCert.html) needs an upload that is not described. | Verifies the files with `VerifyCertKey`, then stores the certificate followed by the chain with `ModifyDomain`. The Proxy is restarted by hand on the server. |
| **SAML** | The page of its REST API does not say how to authenticate the calls. | Not offered. |

## Sign-in and protocol

- [API documentation overview](https://docs.zextras.com/carbonio/html/develop/toc.html) and
  [all API references](https://docs.zextras.com/carbonio/html/develop/api-reference.html)
- [SOAP API authentication](https://docs.zextras.com/carbonio/html/develop/api-authentication/soap-api-auth.html): used for
  everything except the unified quota
- [REST API authentication](https://docs.zextras.com/carbonio/html/develop/api-authentication/rest-api-auth.html): the
  `ZM_ADMIN_AUTH_TOKEN` cookie, used for the unified quota
- [GraphQL API authentication](https://docs.zextras.com/carbonio/html/develop/api-authentication/graphql-api-auth.html): not
  used today

## SOAP requests

"Write" requests run only with write mode on, after a confirmation, and are recorded in
the audit log.

### Administration (`urn:zimbraAdmin`)

[Service summary](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/service-summary.html)

| Request | Kind | Code of |
|---|---|---|
| [AddAccountAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/AddAccountAlias.html) | write | Accounts |
| [AddDistributionListAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/AddDistributionListAlias.html) | write | Distribution lists |
| [AddDistributionListMember](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/AddDistributionListMember.html) | write | Accounts |
| [Auth](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/Auth.html) | sign-in | Sign-in |
| [CheckAuthConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CheckAuthConfig.html) | read | Domains and classes of service |
| [CheckGalConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CheckGalConfig.html) | read | Domains and classes of service |
| [CheckHealth](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CheckHealth.html) | read | Health |
| [CopyCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CopyCos.html) | write | Domains and classes of service |
| [CountAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CountAccount.html) | read | Domains and classes of service |
| [CreateAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateAccount.html) | write | Accounts, Bulk |
| [CreateCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateCalendarResource.html) | write | Resources |
| [CreateCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateCos.html) | write | Domains and classes of service |
| [CreateDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateDistributionList.html) | write | Distribution lists |
| [CreateDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateDomain.html) | write | Domains and classes of service |
| [CreateGalSyncAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateGalSyncAccount.html) | write | Domains and classes of service |
| [CreateVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/CreateVolume.html) | write | Servers and configuration |
| [DelegateAuth](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DelegateAuth.html) | sign-in | Sign-in |
| [DeleteAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteAccount.html) | write | Accounts |
| [DeleteCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteCalendarResource.html) | write | Resources |
| [DeleteCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteCos.html) | write | Domains and classes of service |
| [DeleteDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteDistributionList.html) | write | Distribution lists |
| [DeleteDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteDomain.html) | write | Domains and classes of service |
| [DeleteGalSyncAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteGalSyncAccount.html) | write | Domains and classes of service |
| [DeleteVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/DeleteVolume.html) | write | Servers and configuration |
| [GetAccountMembership](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAccountMembership.html) | read | Accounts |
| [GetAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAccount.html) | read | Accounts, Bulk, Compare, Logins and lockouts, Who is signed in |
| [GetAllAdminAccounts](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllAdminAccounts.html) | read | Administrators |
| [GetAllCalendarResources](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllCalendarResources.html) | read | Resources |
| [GetAllConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllConfig.html) | read | Servers and configuration |
| [GetAllCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllCos.html) | read | Accounts, Domains and classes of service |
| [GetAllDistributionLists](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllDistributionLists.html) | read | Reports |
| [GetAllDomains](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllDomains.html) | read | Domains and classes of service, Health |
| [GetAllEffectiveRights](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllEffectiveRights.html) | read | Who is signed in |
| [GetAllServers](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllServers.html) | read | Domains and classes of service, Health, Servers and configuration |
| [GetAllVolumes](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetAllVolumes.html) | read | Servers and configuration |
| [GetCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetCalendarResource.html) | read | Resources |
| [GetCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetCos.html) | read | Bulk, Compare, Domains and classes of service |
| [GetDataSources](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDataSources.html) | read | Domains and classes of service |
| [GetDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDistributionList.html) | read | Accounts, Bulk, Compare, Distribution lists, Reports |
| [GetDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDomain.html) | read | Domains and classes of service |
| [GetDomainCert](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetDomainCert.html) | read | Domains and classes of service |
| [GetGrants](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetGrants.html) | read | Accounts, Reports |
| [GetMailQueueInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetMailQueueInfo.html) | read | Health |
| [GetMailQueue](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetMailQueue.html) | read | Mail queue |
| [GetMailbox](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetMailbox.html) | read | Accounts |
| [GetQuotaUsage](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetQuotaUsage.html) | read | Health |
| [GetServerStats](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetServerStats.html) | read | Health |
| [GetServer](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetServer.html) | read | Servers and configuration |
| [GetServiceStatus](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetServiceStatus.html) | read | Health |
| [GetSessions](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetSessions.html) | read | Logins and lockouts |
| [GetShareInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetShareInfo.html) | read | Reports |
| [GetVersionInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GetVersionInfo.html) | read | Sign-in, Test connection |
| [GrantRight](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/GrantRight.html) | write | Accounts |
| [MailQueueAction](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/MailQueueAction.html) | write | Mail queue |
| [MailQueueFlush](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/MailQueueFlush.html) | write | Mail queue |
| [ModifyAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyAccount.html) | write | Accounts, Administrators, Bulk |
| [ModifyCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyCalendarResource.html) | write | Resources |
| [ModifyConfig](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyConfig.html) | write | Servers and configuration |
| [ModifyCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyCos.html) | write | Bulk, Domains and classes of service |
| [ModifyDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyDistributionList.html) | write | Bulk, Distribution lists |
| [ModifyDomain](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyDomain.html) | write | Domains and classes of service |
| [ModifyServer](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyServer.html) | write | Servers and configuration |
| [ModifyVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ModifyVolume.html) | write | Servers and configuration |
| [ReIndex](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/ReIndex.html) | write | Accounts |
| [RecalculateMailboxCounts](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RecalculateMailboxCounts.html) | write | Accounts |
| [RemoveAccountAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RemoveAccountAlias.html) | write | Accounts |
| [RemoveDistributionListAlias](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RemoveDistributionListAlias.html) | write | Distribution lists |
| [RemoveDistributionListMember](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RemoveDistributionListMember.html) | write | Accounts |
| [RenameAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameAccount.html) | write | Accounts |
| [RenameCalendarResource](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameCalendarResource.html) | write | Resources |
| [RenameCos](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameCos.html) | write | Domains and classes of service |
| [RenameDistributionList](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RenameDistributionList.html) | write | Distribution lists |
| [RevokeRight](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/RevokeRight.html) | write | Accounts |
| [SearchDirectory](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SearchDirectory.html) | read | Find, Reports, Reverse searches |
| [SetCurrentVolume](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SetCurrentVolume.html) | write | Servers and configuration |
| [SetPassword](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SetPassword.html) | write | Accounts |
| [SyncGalAccount](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/SyncGalAccount.html) | write | Domains and classes of service |
| [VerifyCertKey](https://docs.zextras.com/apidoc/api-reference/zimbraAdmin/VerifyCertKey.html) | read | Domains and classes of service |

### Account (`urn:zimbraAccount`)

[Service summary](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/service-summary.html)

| Request | Kind | Code of |
|---|---|---|
| [Auth](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/Auth.html) | sign-in | Sign-in |
| [CreateSignature](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/CreateSignature.html) | write | Signatures |
| [EndSession](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/EndSession.html) | write | Logins and lockouts |
| [GetInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetInfo.html) | read | Test connection |
| [GetPrefs](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetPrefs.html) | read | Signatures |
| [GetSignatures](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetSignatures.html) | read | Signatures |
| [GetVersionInfo](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/GetVersionInfo.html) | read | Test connection |
| [ModifyPrefs](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/ModifyPrefs.html) | write | Signatures |
| [ModifySignature](https://docs.zextras.com/apidoc/api-reference/zimbraAccount/ModifySignature.html) | write | Signatures |

### Mail (`urn:zimbraMail`)

[Service summary](https://docs.zextras.com/apidoc/api-reference/zimbraMail/service-summary.html)

| Request | Kind | Code of |
|---|---|---|
| [CreateWaitSet](https://docs.zextras.com/apidoc/api-reference/zimbraMail/CreateWaitSet.html) | read (watch) | Watcher |
| [DestroyWaitSet](https://docs.zextras.com/apidoc/api-reference/zimbraMail/DestroyWaitSet.html) | read (watch) | Watcher |
| [FolderAction](https://docs.zextras.com/apidoc/api-reference/zimbraMail/FolderAction.html) | write | Bulk |
| [GetFolder](https://docs.zextras.com/apidoc/api-reference/zimbraMail/GetFolder.html) | read | Bulk, Mailbox |
| [GetFreeBusy](https://docs.zextras.com/apidoc/api-reference/zimbraMail/GetFreeBusy.html) | read | Calendars |
| [GetMsg](https://docs.zextras.com/apidoc/api-reference/zimbraMail/GetMsg.html) | read | Mailbox |
| [Search](https://docs.zextras.com/apidoc/api-reference/zimbraMail/Search.html) | read | Calendars, Mailbox |
| [WaitSet](https://docs.zextras.com/apidoc/api-reference/zimbraMail/WaitSet.html) | read (watch) | Watcher |

`FolderAction` is used only to give and remove folder shares (`grant`, `!grant`). Pages
not listed (Onboarding, Doctor, Who has access, History…) work through the ones above.

## Unified quota (REST)

[Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html),
`GET` only, code in `diamante/modules/accounts/quota.py`:

| Path | Shown in |
|---|---|
| `/admin/quota/accounts/{accountId}` | Account card: space used (mail, files, chat), limit and where it comes from, state |
| `/admin/quota/cos/{cosId}` | Class of service card: limit |
| `/admin/quota/config/domains/{domainId}` | Domain card: limit |

## Settings and attributes

The settings of accounts, classes of service, domains, servers and global configuration come from the
[attribute table](https://docs.zextras.com/attr/index.html) (also introduced in the
[administration guide](https://docs.zextras.com/carbonio/html/attrs/toc.html)). `tools/attr_catalog.py` turns its
[data](https://docs.zextras.com/attr/attrs.js) into three catalogues:

| Catalogue | Settings | Page |
|---|---|---|
| `diamante/modules/accounts/features.json` | 583 | Accounts, *Settings and policies*; classes of service, *All settings* |
| `diamante/modules/domains/domain.json` | 223 | Domains, *All settings* |
| `diamante/modules/servers/config.json` | 730 | Servers and configuration |

Deprecated settings are left out; an old value still shows in *All attributes* of an
account. Secrets (bind passwords, keys) and values the server writes for itself are
left out too. Labels are written by the project (`tools/feature_labels.py`,
`tools/policy_labels.py`, `tools/domain_labels.py`, `tools/config_labels.py`); a
setting without a label is shown under its own name in the *Advanced* group.

## Concepts from the administration guide

- [Account statuses](https://docs.zextras.com/carbonio/html/adminpanel/domains/account_status.html)
- [Account storage quota](https://docs.zextras.com/carbonio/html/adminpanel/domains/account_quota.html)
- [Account aliases](https://docs.zextras.com/carbonio/html/adminpanel/domains/account_alias.html)
- [Delegated domain admins](https://docs.zextras.com/carbonio/html/adminpanel/domains/delegated_admin.html) and
  [administrative roles](https://docs.zextras.com/carbonio/html/adminpanel/adminroles.html)
- [Distribution lists](https://docs.zextras.com/carbonio/html/adminpanel/domains/distrib_list.html) and
  [resources](https://docs.zextras.com/carbonio/html/adminpanel/domains/resources.html)
- [Classes of service](https://docs.zextras.com/carbonio/html/adminpanel/cos.html)
- [Command line reference](https://docs.zextras.com/carbonio/html/cli_commands/toc.html), only to understand behaviour:
  Diamante never runs these commands

## Mail DNS standards

Used by the Doctor and `diamante check dns`:
SPF [RFC 7208](https://www.rfc-editor.org/rfc/rfc7208),
DMARC [RFC 7489](https://www.rfc-editor.org/rfc/rfc7489),
DKIM [RFC 6376](https://www.rfc-editor.org/rfc/rfc6376),
null MX [RFC 7505](https://www.rfc-editor.org/rfc/rfc7505).
DNS queries use [dnspython](https://dnspython.readthedocs.io/).

## How to check again

At every release, and before changing a request:

1. Open the [SOAP reference](https://docs.zextras.com/apidoc/api-reference/index.html) and compare its version with the table above;
   if it changed, read again the pages of the requests involved.
2. Read the [changelogs](https://docs.zextras.com/carbonio/html/upgrade/changelogs.html) of the releases published since.
3. Download [attrs.js](https://docs.zextras.com/attr/attrs.js) and run
   `python tools/attr_catalog.py attrs.js`: the diff of the two catalogues shows new,
   changed and deprecated settings.
4. Look for a new version of the
   [Storage Quota API](https://docs.zextras.com/apidoc/carbonio-storages/storages-quota-api.html).
5. Update this page and the Italian one, both changelogs and the open points in [ROADMAP.md](ROADMAP.md).
