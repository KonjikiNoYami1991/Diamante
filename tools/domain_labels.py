"""Groups and labels (Italian, English) of the settings of a domain shown in the
"All settings" tab of the domain card. A setting that tools/config_labels.py already
names for the global configuration keeps that label (see CONFIG_GROUP for its group
here); every other attribute the official table lets an administrator set on a domain
is shown in the "Advanced" group under its own name. Used by tools/attr_catalog.py.

Meanings come from the descriptions of the official attribute table
(https://docs.zextras.com/attr/index.html) and from the admin guide (Domains > Details:
https://docs.zextras.com/carbonio/html/adminpanel/domains/details.html)."""

from __future__ import annotations

GROUPS = {
    "general": ("Generale", "General"),
    "auth": ("Autenticazione", "Authentication"),
    "access": ("Accesso e pagine di ingresso", "Sign-in and landing pages"),
    "gal": ("Rubrica globale (GAL)", "Global address list (GAL)"),
    "galsync": ("Rubrica globale: sincronizzazione", "Global address list: sync"),
    "autoprov": ("Creazione automatica degli account", "Automatic account provisioning"),
    "disclaimer": ("Disclaimer e notifiche", "Disclaimer and notifications"),
    "sharing": ("Condivisione e ricerca utenti", "Sharing and user search"),
    "mail": ("Posta e limiti", "Mail and limits"),
    "external": ("Server esterni (migrazioni)", "External servers (migrations)"),
    "calendar": ("Calendario e disponibilità", "Calendar and free/busy"),
    "look": ("Aspetto delle interfacce web", "Look of the web interfaces"),
    "sieve": ("Filtri dell'amministratore (Sieve)", "Administrator filters (Sieve)"),
    "advanced": ("Avanzate (per nome)", "Advanced (by name)"),
}

# group in tools/config_labels.py -> group here, for the labels taken from there
CONFIG_GROUP = {
    "general": "general",
    "look": "look",
    "gal": "gal",
    "calendar": "calendar",
    "security": "access",
    "web": "access",
    "mta": "mail",
    "attachments": "mail",
    "mobile": "mail",
    "logs": "disclaimer",
}

# Changed on the Settings form of the domain card, or written by the server.
ELSEWHERE = {
    "description", "zimbraNotes", "zimbraDomainStatus", "zimbraDomainDefaultCOSId",
    "zimbraGalMode", "zimbraPrefTimeZoneId", "zimbraDomainMaxAccounts",
    "zimbraDomainCOSMaxAccounts", "zimbraVirtualHostname", "zimbraPublicServiceHostname",
    "carbonioPublicFreeBusyAllowed",
}  # fmt: skip
INTERNAL = {
    "zimbraDomainAliasTargetId", "zimbraDomainRenameInfo", "zimbraAutoProvLock",
    "zimbraAutoProvLastPolledTimestamp", "carbonioAutoProvLastPolledTimestamp",
    "zimbraGalDefinitionLastModifiedTime", "zimbraDomainType", "zimbraDomainName",
    "zimbraCommunityAPIClientID", "zimbraGalAccountId",
}  # fmt: skip

# attribute -> (group, Italian label, English label)
LABELS = {
    # authentication (admin guide: Domains > Details > Authentication)
    "zimbraAuthMech": (
        "auth",
        "Metodo (zimbra = Carbonio, ldap, ad, kerberos5, custom:…)",
        "Method (zimbra = Carbonio, ldap, ad, kerberos5, custom:…)",
    ),
    "zimbraAuthMechAdmin": (
        "auth",
        "Metodo per gli amministratori",
        "Method for administrators",
    ),
    "zimbraAuthLdapURL": ("auth", "Indirizzi LDAP o AD", "LDAP or AD addresses"),
    "zimbraAuthLdapStartTlsEnabled": ("auth", "Usa StartTLS", "Use StartTLS"),
    "zimbraAuthLdapBindDn": (
        "auth",
        "DN dell'utente (modello, es. uid=%u,ou=people,%D)",
        "User DN (template, e.g. uid=%u,ou=people,%D)",
    ),
    "zimbraAuthLdapSearchFilter": (
        "auth",
        "Filtro di ricerca dell'utente (es. uid=%u)",
        "User search filter (e.g. uid=%u)",
    ),
    "zimbraAuthLdapSearchBase": ("auth", "Base della ricerca", "Search base"),
    "zimbraAuthLdapSearchBindDn": (
        "auth",
        "Utente che esegue la ricerca (DN)",
        "User that runs the search (DN)",
    ),
    "zimbraAuthFallbackToLocal": (
        "auth",
        "Se l'autenticazione esterna fallisce usa quella locale",
        "Fall back to local sign-in when the external one fails",
    ),
    "zimbraAuthKerberos5Realm": ("auth", "Realm Kerberos 5", "Kerberos 5 realm"),
    "zimbraPasswordChangeListener": (
        "auth",
        "Estensione avvisata al cambio password",
        "Extension notified on password change",
    ),
    "zimbraFeatureResetPasswordStatus": (
        "auth",
        "Recupero della password dimenticata",
        "Forgotten password recovery",
    ),
    "zimbraExternalGroupLdapSearchBase": (
        "auth",
        "Gruppi esterni: base della ricerca",
        "External groups: search base",
    ),
    "zimbraExternalGroupLdapSearchFilter": (
        "auth",
        "Gruppi esterni: filtro",
        "External groups: filter",
    ),
    "zimbraExternalGroupHandlerClass": (
        "auth",
        "Gruppi esterni: classe che li legge",
        "External groups: handler class",
    ),
    # sign-in and landing pages
    "zimbraDomainAllowedIPs": (
        "access",
        "Indirizzi IP ammessi (CIDR); vuoto = tutti",
        "Allowed IP addresses (CIDR); empty = all",
    ),
    "zimbraPublicServiceProtocol": ("access", "Protocollo pubblico", "Public protocol"),
    "zimbraPublicServicePort": ("access", "Porta pubblica", "Public port"),
    "zimbraForceClearCookies": (
        "access",
        "Esci alla chiusura della scheda del browser",
        "Sign out when the browser tab closes",
    ),
    "zimbraBasicAuthRealm": (
        "access",
        "Realm dell'autenticazione di base HTTP",
        "HTTP basic authentication realm",
    ),
    "carbonioWebUILoginURL": (
        "access",
        "Webmail: pagina di accesso",
        "Webmail: sign-in page",
    ),
    "carbonioWebUILogoutURL": (
        "access",
        "Webmail: pagina dopo l'uscita",
        "Webmail: page after signing out",
    ),
    "carbonioAdminUILoginURL": (
        "access",
        "Console: pagina di accesso",
        "Console: sign-in page",
    ),
    "carbonioAdminUILogoutURL": (
        "access",
        "Console: pagina dopo l'uscita",
        "Console: page after signing out",
    ),
    "zimbraWebClientLoginURLAllowedIP": (
        "access",
        "Pagina di accesso personalizzata: IP per cui vale (regex)",
        "Custom sign-in page: IPs it applies to (regex)",
    ),
    "zimbraWebClientLoginURLAllowedUA": (
        "access",
        "Pagina di accesso personalizzata: browser per cui vale (regex)",
        "Custom sign-in page: browsers it applies to (regex)",
    ),
    "zimbraWebClientLogoutURLAllowedIP": (
        "access",
        "Pagina di uscita personalizzata: IP per cui vale (regex)",
        "Custom sign-out page: IPs it applies to (regex)",
    ),
    "zimbraWebClientLogoutURLAllowedUA": (
        "access",
        "Pagina di uscita personalizzata: browser per cui vale (regex)",
        "Custom sign-out page: browsers it applies to (regex)",
    ),
    "zimbraReverseProxyClientCertMode": (
        "access",
        "Certificato del client (proxy HTTPS)",
        "Client certificate (HTTPS proxy)",
    ),
    "zimbraMailSSLClientCertPrincipalMap": (
        "access",
        "Certificato del client: campo che indica l'account",
        "Client certificate: field naming the account",
    ),
    "zimbraResponseHeader": (
        "access",
        "Intestazioni HTTP aggiunte alle risposte",
        "HTTP headers added to answers",
    ),
    "zimbraReverseProxyResponseHeaders": (
        "access",
        "Intestazioni HTTP aggiunte dal proxy",
        "HTTP headers added by the proxy",
    ),
    "carbonioReverseProxyResponseCSPHeader": (
        "access",
        "Intestazione Content-Security-Policy del proxy",
        "Proxy Content-Security-Policy header",
    ),
    # GAL
    "zimbraGalInternalSearchBase": (
        "gal",
        "Ricerca interna: base (ROOT, DOMAIN, SUBDOMAINS)",
        "Internal search: base (ROOT, DOMAIN, SUBDOMAINS)",
    ),
    "zimbraGalLdapURL": ("gal", "LDAP esterno: indirizzi", "External LDAP: addresses"),
    "zimbraGalLdapStartTlsEnabled": ("gal", "LDAP esterno: StartTLS", "External LDAP: StartTLS"),
    "zimbraGalLdapSearchBase": (
        "gal",
        "LDAP esterno: base della ricerca",
        "External LDAP: search base",
    ),
    "zimbraGalLdapFilter": ("gal", "LDAP esterno: filtro", "External LDAP: filter"),
    "zimbraGalAutoCompleteLdapFilter": (
        "gal",
        "LDAP esterno: filtro del completamento",
        "External LDAP: auto-complete filter",
    ),
    "zimbraGalLdapAuthMech": (
        "gal",
        "LDAP esterno: autenticazione",
        "External LDAP: authentication",
    ),
    "zimbraGalLdapBindDn": ("gal", "LDAP esterno: utente (DN)", "External LDAP: user (DN)"),
    "zimbraGalLdapKerberos5Principal": (
        "gal",
        "LDAP esterno: principal Kerberos 5",
        "External LDAP: Kerberos 5 principal",
    ),
    "zimbraGalLdapKerberos5Keytab": (
        "gal",
        "LDAP esterno: file keytab Kerberos 5",
        "External LDAP: Kerberos 5 keytab file",
    ),
    "zimbraGalLdapPageSize": (
        "gal",
        "LDAP: voci per pagina (0 senza pagine)",
        "LDAP: entries per page (0 no paging)",
    ),
    "zimbraGalLdapAttrMap": (
        "gal",
        "Corrispondenza tra attributi LDAP e campi del contatto",
        "LDAP attribute to contact field map",
    ),
    "zimbraGalLdapValueMap": (
        "gal",
        "Riscrittura dei valori (campo: regex sostituzione)",
        "Value rewriting (field: regex replacement)",
    ),
    "zimbraGalLdapGroupHandlerClass": (
        "gal",
        "LDAP esterno: classe che legge i gruppi",
        "External LDAP: group handler class",
    ),
    # GAL sync
    "zimbraGalSyncInternalSearchBase": (
        "galsync",
        "Ricerca interna: base",
        "Internal search: base",
    ),
    "zimbraGalSyncLdapURL": ("galsync", "LDAP esterno: indirizzi", "External LDAP: addresses"),
    "zimbraGalSyncLdapStartTlsEnabled": (
        "galsync",
        "LDAP esterno: StartTLS",
        "External LDAP: StartTLS",
    ),
    "zimbraGalSyncLdapSearchBase": (
        "galsync",
        "LDAP esterno: base della ricerca",
        "External LDAP: search base",
    ),
    "zimbraGalSyncLdapFilter": ("galsync", "LDAP esterno: filtro", "External LDAP: filter"),
    "zimbraGalSyncLdapAuthMech": (
        "galsync",
        "LDAP esterno: autenticazione",
        "External LDAP: authentication",
    ),
    "zimbraGalSyncLdapBindDn": (
        "galsync",
        "LDAP esterno: utente (DN)",
        "External LDAP: user (DN)",
    ),
    "zimbraGalSyncLdapKerberos5Principal": (
        "galsync",
        "LDAP esterno: principal Kerberos 5",
        "External LDAP: Kerberos 5 principal",
    ),
    "zimbraGalSyncLdapKerberos5Keytab": (
        "galsync",
        "LDAP esterno: file keytab Kerberos 5",
        "External LDAP: Kerberos 5 keytab file",
    ),
    "zimbraGalSyncLdapPageSize": (
        "galsync",
        "LDAP: voci per pagina (0 senza pagine)",
        "LDAP: entries per page (0 no paging)",
    ),
    "zimbraGalSyncSizeLimit": (
        "galsync",
        "Voci al massimo per richiesta",
        "Most entries per request",
    ),
    "zimbraGalSyncTimestampFormat": (
        "galsync",
        "Formato della data LDAP",
        "LDAP time format",
    ),
    # automatic provisioning
    "zimbraAutoProvMode": (
        "autoprov",
        "Modalità attive (EAGER, LAZY, MANUAL)",
        "Enabled modes (EAGER, LAZY, MANUAL)",
    ),
    "zimbraAutoProvAuthMech": (
        "autoprov",
        "LAZY: metodi di accesso che creano l'account (LDAP, PREAUTH, KRB5)",
        "LAZY: sign-in methods that create the account (LDAP, PREAUTH, KRB5)",
    ),
    "zimbraAutoProvLdapURL": ("autoprov", "Indirizzo LDAP", "LDAP address"),
    "zimbraAutoProvLdapStartTlsEnabled": ("autoprov", "Usa StartTLS", "Use StartTLS"),
    "zimbraAutoProvLdapAdminBindDn": (
        "autoprov",
        "Utente che esegue la ricerca (DN)",
        "User that runs the search (DN)",
    ),
    "zimbraAutoProvLdapSearchBase": ("autoprov", "Base della ricerca", "Search base"),
    "zimbraAutoProvLdapSearchFilter": ("autoprov", "Filtro di ricerca", "Search filter"),
    "zimbraAutoProvLdapBindDn": (
        "autoprov",
        "DN dell'utente (modello)",
        "User DN (template)",
    ),
    "zimbraAutoProvAccountNameMap": (
        "autoprov",
        "Attributo esterno con il nome dell'account",
        "External attribute holding the account name",
    ),
    "zimbraAutoProvAttrMap": (
        "autoprov",
        "Corrispondenza degli attributi (esterno=Carbonio)",
        "Attribute map (external=Carbonio)",
    ),
    "zimbraAutoProvBatchSize": (
        "autoprov",
        "EAGER: account al massimo per giro",
        "EAGER: most accounts per run",
    ),
    "zimbraAutoProvListenerClass": (
        "autoprov",
        "Classe avvisata alla creazione",
        "Class notified on creation",
    ),
    "zimbraAutoProvNotificationFromAddress": (
        "autoprov",
        "Messaggio di benvenuto: mittente",
        "Welcome message: sender",
    ),
    "zimbraAutoProvNotificationSubject": (
        "autoprov",
        "Messaggio di benvenuto: oggetto",
        "Welcome message: subject",
    ),
    "zimbraAutoProvNotificationBody": (
        "autoprov",
        "Messaggio di benvenuto: testo",
        "Welcome message: body",
    ),
    "carbonioAutoProvAllowedDomains": (
        "autoprov",
        "Domini ammessi nel nome dell'account (separati da virgole)",
        "Domains allowed in the account name (comma separated)",
    ),
    "carbonioAutoProvTimestampAttribute": (
        "autoprov",
        "Attributo della data usato nel filtro",
        "Time attribute used in the filter",
    ),
    "carbonioAutoProvTimestampFormat": (
        "autoprov",
        "Formato della data in AD/LDAP",
        "AD/LDAP time format",
    ),
    # disclaimer and notifications (Domains > Details > Disclaimer)
    "zimbraDomainMandatoryMailSignatureEnabled": (
        "disclaimer",
        "Disclaimer attivo",
        "Disclaimer enabled",
    ),
    "zimbraAmavisDomainDisclaimerText": (
        "disclaimer",
        "Disclaimer: testo semplice",
        "Disclaimer: plain text",
    ),
    "zimbraAmavisDomainDisclaimerHTML": ("disclaimer", "Disclaimer: HTML", "Disclaimer: HTML"),
    # sharing and user search
    "zimbraExternalSharingEnabled": (
        "sharing",
        "Condivisione con esterni",
        "Sharing with external users",
    ),
    "zimbraPublicSharingEnabled": ("sharing", "Condivisione pubblica", "Public sharing"),
    "zimbraExternalShareDomainWhitelistEnabled": (
        "sharing",
        "Esterni solo dei domini indicati",
        "External users only from the listed domains",
    ),
    "zimbraExternalShareWhitelistDomain": (
        "sharing",
        "Domini esterni ammessi",
        "Allowed external domains",
    ),
    "zimbraExternalShareInvitationUrlExpiration": (
        "sharing",
        "Validità dell'invito agli esterni (0 sempre)",
        "External invitation validity (0 for ever)",
    ),
    "zimbraInternalSharingDomain": (
        "sharing",
        "Domini considerati interni nella condivisione",
        "Domains treated as internal when sharing",
    ),
    "zimbraInternalSendersDomain": (
        "sharing",
        "Altri domini considerati interni come mittenti",
        "More domains treated as internal senders",
    ),
    "carbonioSearchSpecifiedDomainsByFeature": (
        "sharing",
        "Domini in cui gli utenti possono cercare altri utenti",
        "Domains in which users may search other users",
    ),
    # mail and limits
    "zimbraDomainFeatureMaxAccounts": (
        "mail",
        "Account al massimo per funzione (funzione:numero)",
        "Most accounts per feature (feature:number)",
    ),
    "zimbraExportMaxDays": (
        "mail",
        "Giorni esportabili in una volta (0 nessun limite)",
        "Days exportable at once (0 no limit)",
    ),
    "zimbraMailTrustedSenderListMaxNumEntries": (
        "mail",
        "Mittenti fidati al massimo",
        "Most trusted senders",
    ),
    "zimbraPrefMailTrustedSenderList": (
        "mail",
        "Mittenti fidati del dominio (immagini mostrate)",
        "Trusted senders of the domain (images shown)",
    ),
    "zimbraSpamTrashAlias": (
        "mail",
        "Altri nomi della cartella Cestino (IMAP)",
        "Other names of the Trash folder (IMAP)",
    ),
    "zimbraMailAddressValidationRegex": (
        "mail",
        "Controllo degli indirizzi nella webmail (regex)",
        "Address check in the webmail (regex)",
    ),
    "zimbraSmtpSendPartial": (
        "mail",
        "Invia anche se alcuni destinatari sono rifiutati",
        "Send even when some recipients are refused",
    ),
    "carbonioVideoServerRecordingEnabled": (
        "mail",
        "Registrazione delle videochiamate",
        "Video call recording",
    ),
    # external servers
    "zimbraReverseProxyUseExternalRoute": (
        "external",
        "Il proxy instrada verso i server esterni",
        "The proxy routes to the external servers",
    ),
    "zimbraReverseProxyUseExternalRouteIfAccountNotExist": (
        "external",
        "…anche se l'account non esiste",
        "…also when the account does not exist",
    ),
    "zimbraExternalImapHostname": ("external", "IMAP: host", "IMAP: host"),
    "zimbraExternalImapPort": ("external", "IMAP: porta", "IMAP: port"),
    "zimbraExternalImapSSLHostname": ("external", "IMAPS: host", "IMAPS: host"),
    "zimbraExternalImapSSLPort": ("external", "IMAPS: porta", "IMAPS: port"),
    "zimbraExternalPop3Hostname": ("external", "POP3: host", "POP3: host"),
    "zimbraExternalPop3Port": ("external", "POP3: porta", "POP3: port"),
    "zimbraExternalPop3SSLHostname": ("external", "POP3S: host", "POP3S: host"),
    "zimbraExternalPop3SSLPort": ("external", "POP3S: porta", "POP3S: port"),
    # calendar
    "zimbraFreebusyExchangeCachedInterval": (
        "calendar",
        "Exchange: periodo di disponibilità inviato",
        "Exchange: free/busy span pushed",
    ),
    "zimbraFreebusyExchangeCachedIntervalStart": (
        "calendar",
        "Exchange: inizio del periodo (nel passato)",
        "Exchange: start of the span (in the past)",
    ),
    "zimbraFreebusyExchangeServerType": (
        "calendar",
        "Exchange: tipo di server",
        "Exchange: server type",
    ),
    # look
    "carbonioAdminDocumentationUrl": (
        "look",
        "Indirizzo della guida per gli amministratori",
        "Administrator documentation address",
    ),
    "zimbraHelpAdminURL": ("look", "Guida per gli amministratori", "Help for administrators"),
    "zimbraHelpDelegatedURL": (
        "look",
        "Guida per gli amministratori delegati",
        "Help for delegated administrators",
    ),
    "zimbraErrorReportUrl": (
        "look",
        "Indirizzo a cui la webmail invia gli errori",
        "Address the webmail posts errors to",
    ),
    "zimbraShowClientTOS": (
        "look",
        "Mostra le condizioni d'uso",
        "Show the terms of service",
    ),
    # administrator filters
    "zimbraAdminSieveScriptBefore": (
        "sieve",
        "Posta in arrivo: prima dei filtri dell'utente",
        "Incoming mail: before the user's filters",
    ),
    "zimbraAdminSieveScriptAfter": (
        "sieve",
        "Posta in arrivo: dopo i filtri dell'utente",
        "Incoming mail: after the user's filters",
    ),
    "zimbraAdminOutgoingSieveScriptBefore": (
        "sieve",
        "Posta in uscita: prima dei filtri dell'utente",
        "Outgoing mail: before the user's filters",
    ),
    "zimbraAdminOutgoingSieveScriptAfter": (
        "sieve",
        "Posta in uscita: dopo i filtri dell'utente",
        "Outgoing mail: after the user's filters",
    ),
    "zimbraSieveRejectMailEnabled": (
        "sieve",
        'Azione "reject" permessa',
        '"reject" action allowed',
    ),
    "zimbraSieveEditHeaderEnabled": (
        "sieve",
        "Modifica delle intestazioni permessa",
        "Header editing allowed",
    ),
    "zimbraSieveImmutableHeaders": (
        "sieve",
        "Intestazioni che i filtri non possono cambiare",
        "Headers filters cannot change",
    ),
}

VALUES = {
    "EAGER": ("EAGER (il server li crea da solo)", "EAGER (the server creates them)"),
    "LAZY": ("LAZY (al primo accesso)", "LAZY (at the first sign-in)"),
    "MANUAL": ("MANUAL (li crea l'amministratore)", "MANUAL (the administrator creates them)"),
    "LDAP": ("LDAP", "LDAP"),
    "PREAUTH": ("Preautenticazione", "Pre-authentication"),
    "KRB5": ("Kerberos 5", "Kerberos 5"),
    "none": ("Nessuna (anonimo)", "None (anonymous)"),
    "simple": ("Utente e password", "User and password"),
    "kerberos5": ("Kerberos 5", "Kerberos 5"),
    "on": ("Obbligatorio", "Required"),
    "off": ("Spento", "Off"),
    "optional": ("Facoltativo", "Optional"),
    "enabled": ("Attivo", "On"),
    "suspended": ("Sospeso", "Suspended"),
    "disabled": ("Spento", "Off"),
    "webdav": ("WebDAV (Exchange 2007 o precedente)", "WebDAV (Exchange 2007 or older)"),
}
