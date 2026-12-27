"""More groups and labels (Italian, English) for the settings of accounts and classes
of service: profile data, password rules, lockout, sessions, limits, retention,
sharing, mobile devices. Added by tools/attr_catalog.py to those of
tools/feature_labels.py; every other attribute the official table lets an
administrator set on an account or a class of service is shown in the "Advanced" group
under its own name.

Meanings come from the descriptions of the official attribute table
(https://docs.zextras.com/attr/index.html); numbers with a special meaning say it in
the label."""

from __future__ import annotations

# group -> (Italian, English), shown after the groups of feature_labels.py
GROUPS = {
    "profile": ("Profilo: recapiti, azienda e indirizzo", "Profile: contacts, company, address"),
    "delivery": ("Consegna della posta", "Mail delivery"),
    "protocols": ("Protocolli, mittente e allegati", "Protocols, sender and attachments"),
    "password": ("Regole della password", "Password rules"),
    "lockout": ("Blocco dopo accessi falliti", "Lockout after failed sign-ins"),
    "sessions": ("Sessioni e secondo fattore", "Sessions and second factor"),
    "retention": ("Conservazione ed eliminazione", "Retention and deletion"),
    "quotawarn": ("Avvisi di spazio", "Space warnings"),
    "limits": ("Limiti", "Limits"),
    "sharing": ("Condivisione", "Sharing"),
    "mobile": ("Dispositivi mobili (ActiveSync)", "Mobile devices (ActiveSync)"),
    "mobilepolicy": (
        "Regole per i dispositivi mobili",
        "Mobile device policy",
    ),
    "templates": ("Notifiche di nuova posta: modelli", "New mail notifications: templates"),
    "archive": ("Archiviazione e intercettazione legale", "Archiving and legal intercept"),
    "sieve": ("Filtri dell'amministratore (Sieve)", "Administrator filters (Sieve)"),
    "advanced": ("Avanzate (per nome)", "Advanced (by name)"),
}

_ALLOW = (" (1 sì, 0 no, -1 non applicare)", " (1 yes, 0 no, -1 not applied)")


def _allow(it: str, en: str) -> tuple[str, str, str]:
    return ("mobilepolicy", it + _ALLOW[0], en + _ALLOW[1])


# attribute -> (group, Italian label, English label)
LABELS = {
    # profile (account only)
    "title": ("profile", "Qualifica", "Job title"),
    "company": ("profile", "Azienda", "Company"),
    "ou": ("profile", "Reparto", "Department"),
    "physicalDeliveryOfficeName": ("profile", "Ufficio", "Office"),
    "telephoneNumber": ("profile", "Telefono", "Phone"),
    "mobile": ("profile", "Cellulare", "Mobile phone"),
    "homePhone": ("profile", "Telefono di casa", "Home phone"),
    "pager": ("profile", "Cercapersone", "Pager"),
    "facsimileTelephoneNumber": ("profile", "Fax", "Fax"),
    "street": ("profile", "Via", "Street"),
    "l": ("profile", "Città", "City"),
    "st": ("profile", "Provincia o stato", "State or province"),
    "postalCode": ("profile", "CAP", "Postal code"),
    "co": ("profile", "Paese", "Country"),
    "c": ("profile", "Paese (codice di due lettere)", "Country (two-letter code)"),
    "postOfficeBox": ("profile", "Casella postale", "Post office box"),
    "initials": ("profile", "Iniziali", "Initials"),
    "zimbraLocale": ("profile", "Lingua e paese (es. it_IT)", "Language and country (e.g. en_US)"),
    # delivery
    "zimbraMailStatus": ("delivery", "Ricezione della posta", "Mail delivery"),
    "zimbraMailCanonicalAddress": (
        "delivery",
        "Indirizzo mittente verso l'esterno",
        "Sender address for outbound mail",
    ),
    "zimbraMailTransport": (
        "delivery",
        "Trasporto della posta (Postfix)",
        "Mail transport (Postfix)",
    ),
    "zimbraMailCatchAllAddress": (
        "delivery",
        "Riceve tutta la posta di (es. @example.org)",
        "Catches all mail for (e.g. @example.org)",
    ),
    "zimbraMailCatchAllForwardingAddress": (
        "delivery",
        "Consegna la posta raccolta a",
        "Deliver caught mail to",
    ),
    "zimbraMailCatchAllCanonicalAddress": (
        "delivery",
        "Riscrivi il mittente raccolto come",
        "Rewrite the caught sender as",
    ),
    "zimbraPrefOutOfOfficeCacheDuration": (
        "delivery",
        "Risposta automatica: non ripetere allo stesso mittente per",
        "Automatic reply: do not repeat to the same sender for",
    ),
    "zimbraPrefOutOfOfficeSuppressExternalReply": (
        "delivery",
        "Risposta automatica: non rispondere agli esterni",
        "Automatic reply: do not answer external senders",
    ),
    "zimbraPrefOutOfOfficeSpecificDomains": (
        "delivery",
        "Risposta automatica: domini con il messaggio per esterni",
        "Automatic reply: domains that get the external message",
    ),
    "zimbraInternalSendersDomain": (
        "delivery",
        "Altri domini considerati interni",
        "More domains treated as internal",
    ),
    "zimbraSpamApplyUserFilters": (
        "delivery",
        "Applica i filtri anche allo spam",
        "Apply filters to spam too",
    ),
    # protocols, sender, attachments
    "zimbraImapEnabled": ("protocols", "Accesso IMAP", "IMAP access"),
    "zimbraPop3Enabled": ("protocols", "Accesso POP3", "POP3 access"),
    "zimbraAllowAnyFromAddress": (
        "protocols",
        "Può inviare con qualsiasi indirizzo mittente",
        "May send with any sender address",
    ),
    "zimbraAllowFromAddress": (
        "protocols",
        "Indirizzi mittente permessi",
        "Allowed sender addresses",
    ),
    "zimbraSmtpRestrictEnvelopeFrom": (
        "protocols",
        "Mittente SMTP sempre uguale all'account",
        "SMTP sender always the account's address",
    ),
    "zimbraAttachmentsBlocked": (
        "protocols",
        "Blocca lo scaricamento degli allegati",
        "Block attachment downloads",
    ),
    "zimbraAttachmentsViewInHtmlOnly": (
        "protocols",
        "Allegati visibili solo come HTML",
        "Attachments viewable as HTML only",
    ),
    "zimbraAttachmentsIndexingEnabled": (
        "protocols",
        "Indicizza il contenuto degli allegati",
        "Index attachment content",
    ),
    "zimbraJunkMessagesIndexingEnabled": (
        "protocols",
        "Indicizza i messaggi di spam",
        "Index junk messages",
    ),
    "zimbraFileUploadMaxSizePerFile": (
        "protocols",
        "Dimensione massima di un allegato (byte, 0 nessun limite)",
        "Largest attachment (bytes, 0 no limit)",
    ),
    "zimbraMailThreadingAlgorithm": (
        "protocols",
        "Come si formano le conversazioni",
        "How conversations are built",
    ),
    # password rules
    "zimbraPasswordMinLength": ("password", "Lunghezza minima", "Minimum length"),
    "zimbraPasswordMaxLength": ("password", "Lunghezza massima", "Maximum length"),
    "zimbraPasswordMinUpperCaseChars": ("password", "Maiuscole richieste", "Upper case letters"),
    "zimbraPasswordMinLowerCaseChars": ("password", "Minuscole richieste", "Lower case letters"),
    "zimbraPasswordMinNumericChars": ("password", "Cifre richieste", "Digits required"),
    "zimbraPasswordMinPunctuationChars": (
        "password",
        "Segni di punteggiatura richiesti",
        "Punctuation characters required",
    ),
    "zimbraPasswordMinAlphaChars": ("password", "Lettere richieste", "Letters required"),
    "zimbraPasswordMinDigitsOrPuncs": (
        "password",
        "Cifre o segni richiesti",
        "Digits or punctuation required",
    ),
    "zimbraPasswordMinAge": (
        "password",
        "Giorni minimi tra due cambi",
        "Minimum days between changes",
    ),
    "zimbraPasswordMaxAge": (
        "password",
        "Scadenza in giorni (0 mai)",
        "Expires after days (0 never)",
    ),
    "zimbraPasswordEnforceHistory": (
        "password",
        "Password precedenti non riutilizzabili (0 nessuna)",
        "Earlier passwords that cannot be reused (0 none)",
    ),
    "zimbraPasswordLocked": (
        "password",
        "L'utente non può cambiare la password",
        "The user cannot change the password",
    ),
    "zimbraPasswordBlockCommonEnabled": (
        "password",
        "Rifiuta le password comuni",
        "Refuse common passwords",
    ),
    "zimbraPasswordAllowedChars": (
        "password",
        "Caratteri ammessi (espressione regolare)",
        "Allowed characters (regular expression)",
    ),
    "zimbraPasswordAllowedPunctuationChars": (
        "password",
        "Punteggiatura ammessa (espressione regolare)",
        "Allowed punctuation (regular expression)",
    ),
    "zimbraFeatureResetPasswordStatus": (
        "password",
        "Recupero della password dimenticata",
        "Forgotten password recovery",
    ),
    "zimbraPasswordRecoveryMaxAttempts": (
        "password",
        "Recupero: invii massimi del codice",
        "Recovery: most code resends",
    ),
    "zimbraResetPasswordRecoveryCodeExpiry": (
        "password",
        "Recupero: validità del codice",
        "Recovery: code validity",
    ),
    "zimbraRecoveryAccountCodeValidity": (
        "password",
        "Verifica dell'indirizzo di recupero: validità del codice",
        "Recovery address check: code validity",
    ),
    "zimbraAuthLdapExternalDn": (
        "password",
        "Accesso con LDAP esterno: DN dell'utente",
        "External LDAP sign-in: the user's DN",
    ),
    # lockout
    "zimbraPasswordLockoutEnabled": (
        "lockout",
        "Blocca dopo troppi accessi falliti",
        "Lock out after too many failed sign-ins",
    ),
    "zimbraPasswordLockoutMaxFailures": (
        "lockout",
        "Accessi falliti prima del blocco",
        "Failed sign-ins before the lockout",
    ),
    "zimbraPasswordLockoutDuration": (
        "lockout",
        "Durata del blocco (0 finché un amministratore sblocca)",
        "Lockout time (0 until an administrator unlocks)",
    ),
    "zimbraPasswordLockoutFailureLifetime": (
        "lockout",
        "Gli accessi falliti si dimenticano dopo",
        "Failed sign-ins are forgotten after",
    ),
    "zimbraPasswordLockoutSuppressionEnabled": (
        "lockout",
        "Conta una volta sola la stessa password sbagliata",
        "Count the same wrong password once",
    ),
    "zimbraPasswordLockoutSuppressionProtocols": (
        "lockout",
        "…per questi protocolli",
        "…for these protocols",
    ),
    "zimbraPasswordLockoutSuppressionCacheSize": (
        "lockout",
        "…password sbagliate ricordate",
        "…wrong passwords remembered",
    ),
    "zimbraTwoFactorAuthLockoutMaxFailures": (
        "lockout",
        "Codici del secondo fattore sbagliati prima del blocco",
        "Wrong second factor codes before the lockout",
    ),
    # sessions and second factor
    "zimbraAuthTokenLifetime": ("sessions", "Durata della sessione", "Session lifetime"),
    "zimbraAdminAuthTokenLifetime": (
        "sessions",
        "Durata della sessione di amministrazione",
        "Administration session lifetime",
    ),
    "zimbraMailIdleSessionTimeout": (
        "sessions",
        "Uscita dopo inattività",
        "Sign out after being idle for",
    ),
    "zimbraLogOutFromAllServers": (
        "sessions",
        "L'uscita vale su tutti i server",
        "Signing out applies to every server",
    ),
    "zimbraForceClearCookies": (
        "sessions",
        "Esci alla chiusura della scheda del browser",
        "Sign out when the browser tab closes",
    ),
    "zimbraTwoFactorAuthTokenLifetime": (
        "sessions",
        "Tempo per inserire il secondo fattore",
        "Time to enter the second factor",
    ),
    "zimbraTwoFactorAuthEnablementTokenLifetime": (
        "sessions",
        "Tempo per completare l'attivazione del secondo fattore",
        "Time to finish enabling the second factor",
    ),
    "zimbraTwoFactorAuthTrustedDeviceTokenLifetime": (
        "sessions",
        "Durata di un dispositivo fidato",
        "How long a device stays trusted",
    ),
    "zimbraTwoFactorAuthNumScratchCodes": (
        "sessions",
        "Codici di riserva generati",
        "Scratch codes generated",
    ),
    "zimbraMaxAppSpecificPasswords": (
        "sessions",
        "Password per le applicazioni: quante al massimo",
        "Application passwords: how many at most",
    ),
    "zimbraAppSpecificPasswordDuration": (
        "sessions",
        "Password per le applicazioni: durata (0 senza scadenza)",
        "Application passwords: lifetime (0 no expiry)",
    ),
    "zimbraRevokeAppSpecificPasswordsOnPasswordChange": (
        "sessions",
        "Revoca le password per le applicazioni al cambio password",
        "Revoke application passwords when the password changes",
    ),
    # retention
    "zimbraMailMessageLifetime": (
        "retention",
        "Elimina i messaggi più vecchi di (0 mai)",
        "Delete messages older than (0 never)",
    ),
    "zimbraMailTrashLifetime": (
        "retention",
        "Svuota il Cestino dopo (0 mai)",
        "Empty Trash after (0 never)",
    ),
    "zimbraMailSpamLifetime": (
        "retention",
        "Svuota la Posta indesiderata dopo (0 mai)",
        "Empty Junk after (0 never)",
    ),
    "zimbraMailPurgeUseChangeDateForTrash": (
        "retention",
        "Cestino: conta dal giorno dello spostamento",
        "Trash: count from the day it was moved",
    ),
    "zimbraMailPurgeUseChangeDateForSpam": (
        "retention",
        "Posta indesiderata: conta dal giorno dello spostamento",
        "Junk: count from the day it was moved",
    ),
    "zimbraDumpsterEnabled": (
        "retention",
        "Conserva gli elementi eliminati dal Cestino",
        "Keep items deleted from Trash",
    ),
    "zimbraDumpsterUserVisibleAge": (
        "retention",
        "L'utente può recuperarli per",
        "The user can recover them for",
    ),
    "zimbraMailDumpsterLifetime": (
        "retention",
        "Elementi eliminati conservati per (0 sempre)",
        "Deleted items kept for (0 for ever)",
    ),
    "zimbraDumpsterPurgeEnabled": (
        "retention",
        "Elimina definitivamente alla scadenza",
        "Purge when the time is over",
    ),
    # space warnings
    "zimbraQuotaWarnPercent": (
        "quotawarn",
        "Avvisa quando lo spazio usato supera (%)",
        "Warn when the space used exceeds (%)",
    ),
    "zimbraQuotaWarnInterval": (
        "quotawarn",
        "Tempo minimo tra due avvisi",
        "Minimum time between warnings",
    ),
    "zimbraQuotaWarnMessage": ("quotawarn", "Testo dell'avviso", "Warning message"),
    "zimbraMailAllowReceiveButNotSendWhenOverQuota": (
        "quotawarn",
        "Oltre lo spazio: riceve ma non invia",
        "Over the limit: receives but cannot send",
    ),
    # limits
    "zimbraContactMaxNumEntries": (
        "limits",
        "Contatti al massimo (0 nessun limite)",
        "Most contacts (0 no limit)",
    ),
    "zimbraIdentityMaxNumEntries": ("limits", "Identità al massimo", "Most identities"),
    "zimbraSignatureMaxNumEntries": ("limits", "Firme al massimo", "Most signatures"),
    "zimbraSignatureMinNumEntries": ("limits", "Firme al minimo", "Fewest signatures"),
    "zimbraMailSignatureMaxLength": (
        "limits",
        "Lunghezza massima di una firma (0 nessun limite)",
        "Longest signature (0 no limit)",
    ),
    "zimbraMailForwardingAddressMaxNumAddrs": (
        "limits",
        "Indirizzi di inoltro al massimo",
        "Most forwarding addresses",
    ),
    "zimbraMailForwardingAddressMaxLength": (
        "limits",
        "Lunghezza massima degli indirizzi di inoltro",
        "Longest forwarding address text",
    ),
    "zimbraMailWhitelistMaxNumEntries": (
        "limits",
        "Mittenti sempre accettati al massimo",
        "Most always-accepted senders",
    ),
    "zimbraMailBlacklistMaxNumEntries": (
        "limits",
        "Mittenti bloccati al massimo",
        "Most blocked senders",
    ),
    "zimbraMailTrustedSenderListMaxNumEntries": (
        "limits",
        "Mittenti fidati al massimo",
        "Most trusted senders",
    ),
    "zimbraDataSourceMaxNumEntries": (
        "limits",
        "Account esterni al massimo",
        "Most external accounts",
    ),
    "zimbraMaxMailItemsPerPage": (
        "limits",
        "Messaggi per pagina al massimo",
        "Most messages per page",
    ),
    "zimbraMaxContactsPerPage": (
        "limits",
        "Contatti per pagina al massimo",
        "Most contacts per page",
    ),
    "zimbraContactAutoCompleteMaxResults": (
        "limits",
        "Suggerimenti di indirizzi al massimo",
        "Most address suggestions",
    ),
    "zimbraMailMinPollingInterval": (
        "limits",
        "Controllo della nuova posta: intervallo minimo",
        "New mail check: shortest interval",
    ),
    "zimbraCalendarMaxRevisions": (
        "limits",
        "Versioni conservate di un appuntamento (0 tutte)",
        "Revisions kept of an appointment (0 all)",
    ),
    "zimbraExportMaxDays": (
        "limits",
        "Giorni esportabili in una volta (0 nessun limite)",
        "Days exportable at once (0 no limit)",
    ),
    # sharing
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
    "zimbraShareLifetime": (
        "sharing",
        "Durata massima delle condivisioni interne (0 nessun limite)",
        "Longest internal share (0 no limit)",
    ),
    "zimbraExternalShareLifetime": (
        "sharing",
        "Durata massima delle condivisioni con esterni (0 nessun limite)",
        "Longest external share (0 no limit)",
    ),
    "zimbraPublicShareLifetime": (
        "sharing",
        "Durata massima delle condivisioni pubbliche (0 nessun limite)",
        "Longest public share (0 no limit)",
    ),
    "zimbraExternalAccountLifetimeAfterDisabled": (
        "sharing",
        "Elimina gli account esterni disattivati dopo",
        "Delete disabled external accounts after",
    ),
    # mobile
    "zimbraMobileOutlookSyncEnabled": (
        "mobile",
        "Outlook può sincronizzare con ActiveSync",
        "Outlook may sync through ActiveSync",
    ),
    "zimbraMobileShareContactEnabled": (
        "mobile",
        "Sincronizza le rubriche condivise",
        "Sync shared contact folders",
    ),
    "zimbraMobileNotificationEnabled": (
        "mobile",
        "Notifiche della sincronizzazione",
        "Sync notifications",
    ),
    "zimbraMobileNotificationAdminAddress": (
        "mobile",
        "Indirizzo dell'amministratore per le notifiche",
        "Administrator address for notifications",
    ),
    "zimbraMobileForceProtocol25": (
        "mobile",
        "Forza ActiveSync 2.5",
        "Force ActiveSync 2.5",
    ),
    "zimbraMobileTombstoneEnabled": (
        "mobile",
        "Sincronizza le eliminazioni",
        "Sync deletions",
    ),
    "zimbraSyncWindowSize": (
        "mobile",
        "Elementi per sincronizzazione (0 come chiede il dispositivo)",
        "Items per sync (0 as the device asks)",
    ),
    # mobile device policy
    "zimbraMobilePolicyDevicePasswordEnabled": (
        "mobilepolicy",
        "Richiedi un PIN sul dispositivo",
        "Require a device PIN",
    ),
    "zimbraMobilePolicyMinDevicePasswordLength": (
        "mobilepolicy",
        "Lunghezza minima del PIN",
        "Minimum PIN length",
    ),
    "zimbraMobilePolicyAlphanumericDevicePasswordRequired": (
        "mobilepolicy",
        "PIN con lettere e cifre",
        "PIN with letters and digits",
    ),
    "zimbraMobilePolicyAllowSimpleDevicePassword": (
        "mobilepolicy",
        "Permetti PIN semplici",
        "Allow simple PINs",
    ),
    "zimbraMobilePolicyMinDevicePasswordComplexCharacters": (
        "mobilepolicy",
        "Caratteri complessi richiesti nel PIN",
        "Complex characters required in the PIN",
    ),
    "zimbraMobilePolicyDevicePasswordExpiration": (
        "mobilepolicy",
        "Scadenza del PIN in giorni (0 mai)",
        "PIN expires after days (0 never)",
    ),
    "zimbraMobilePolicyDevicePasswordHistory": (
        "mobilepolicy",
        "PIN precedenti non riutilizzabili",
        "Earlier PINs that cannot be reused",
    ),
    "zimbraMobilePolicyMaxDevicePasswordFailedAttempts": (
        "mobilepolicy",
        "PIN sbagliati prima di cancellare il dispositivo",
        "Wrong PINs before the device is wiped",
    ),
    "zimbraMobilePolicyMaxInactivityTimeDeviceLock": (
        "mobilepolicy",
        "Blocco dopo minuti di inattività",
        "Lock after idle minutes",
    ),
    "zimbraMobilePolicyPasswordRecoveryEnabled": (
        "mobilepolicy",
        "Recupero del PIN",
        "PIN recovery",
    ),
    "zimbraMobilePolicyRequireStorageCardEncryption": (
        "mobilepolicy",
        "Richiedi la cifratura della scheda di memoria",
        "Require storage card encryption",
    ),
    "zimbraMobilePolicyAllowNonProvisionableDevices": (
        "mobilepolicy",
        "Ammetti dispositivi che non applicano le regole",
        "Allow devices that cannot apply the policy",
    ),
    "zimbraMobilePolicyAllowPartialProvisioning": (
        "mobilepolicy",
        "Ammetti l'applicazione parziale delle regole",
        "Allow partial policy enforcement",
    ),
    "zimbraMobilePolicyRefreshInterval": (
        "mobilepolicy",
        "Rilettura delle regole ogni (minuti)",
        "Policy refresh every (minutes)",
    ),
    "zimbraMobilePolicyRequireDeviceEncryption": _allow(
        "Richiedi la cifratura del dispositivo", "Require device encryption"
    ),
    "zimbraMobilePolicyRequireManualSyncWhenRoaming": _allow(
        "Sincronizzazione manuale in roaming", "Manual sync while roaming"
    ),
    "zimbraMobilePolicyAllowCamera": _allow("Fotocamera", "Camera"),
    "zimbraMobilePolicyAllowWiFi": _allow("Wi-Fi", "Wi-Fi"),
    "zimbraMobilePolicyAllowBluetooth": (
        "mobilepolicy",
        "Bluetooth (2 sì, 1 solo vivavoce, 0 no)",
        "Bluetooth (2 yes, 1 hands-free only, 0 no)",
    ),
    "zimbraMobilePolicyAllowBrowser": _allow("Browser del dispositivo", "Device browser"),
    "zimbraMobilePolicyAllowStorageCard": _allow("Scheda di memoria", "Storage card"),
    "zimbraMobilePolicyAllowTextMessaging": _allow("SMS", "Text messaging"),
    "zimbraMobilePolicyAllowHTMLEmail": _allow("Posta in HTML", "HTML mail"),
    "zimbraMobilePolicyAllowPOPIMAPEmail": _allow(
        "Account POP3 o IMAP sul dispositivo", "POP3 or IMAP accounts on the device"
    ),
    "zimbraMobilePolicyAllowConsumerEmail": _allow(
        "Account di posta personali", "Personal mail accounts"
    ),
    "zimbraMobilePolicyAllowDesktopSync": _allow(
        "Sincronizzazione con un computer via cavo", "Sync with a computer by cable"
    ),
    "zimbraMobilePolicyAllowInternetSharing": _allow(
        "Uso come modem (tethering)", "Use as a modem (tethering)"
    ),
    "zimbraMobilePolicyAllowIrDA": _allow("Infrarossi", "Infrared"),
    "zimbraMobilePolicyAllowRemoteDesktop": _allow("Desktop remoto", "Remote desktop"),
    "zimbraMobilePolicyAllowUnsignedApplications": _allow(
        "Applicazioni non firmate", "Unsigned applications"
    ),
    "zimbraMobilePolicyAllowUnsignedInstallationPackages": _allow(
        "Pacchetti di installazione non firmati", "Unsigned installation packages"
    ),
    "zimbraMobilePolicyMaxEmailBodyTruncationSize": (
        "mobilepolicy",
        "Taglia i messaggi oltre (KB, -1 mai)",
        "Truncate messages beyond (KB, -1 never)",
    ),
    "zimbraMobilePolicyMaxEmailHTMLBodyTruncationSize": (
        "mobilepolicy",
        "Taglia i messaggi HTML oltre (KB, -1 mai)",
        "Truncate HTML messages beyond (KB, -1 never)",
    ),
    # new mail notification templates
    "zimbraNewMailNotificationFrom": ("templates", "Mittente", "Sender"),
    "zimbraNewMailNotificationSubject": ("templates", "Oggetto", "Subject"),
    "zimbraNewMailNotificationBody": ("templates", "Testo", "Body"),
    "zimbraNewMailNotificationMessage": (
        "templates",
        "Messaggio completo (sostituisce i tre sopra)",
        "Whole message (replaces the three above)",
    ),
    # archiving and legal intercept
    "zimbraArchiveEnabled": ("archive", "Archiviazione dell'account", "Account archiving"),
    "zimbraArchiveAccountNameTemplate": (
        "archive",
        "Modello del nome della casella di archivio",
        "Archive mailbox name template",
    ),
    "zimbraArchiveAccountDateTemplate": (
        "archive",
        "Formato della data nel nome",
        "Date format in the name",
    ),
    "zimbraInterceptAddress": (
        "archive",
        "Intercettazione legale: invia copia a",
        "Legal intercept: send a copy to",
    ),
    "zimbraInterceptSendHeadersOnly": (
        "archive",
        "Intercettazione legale: solo le intestazioni",
        "Legal intercept: headers only",
    ),
    "zimbraInterceptFrom": (
        "archive",
        "Intercettazione legale: mittente",
        "Legal intercept: sender",
    ),
    "zimbraInterceptSubject": (
        "archive",
        "Intercettazione legale: oggetto",
        "Legal intercept: subject",
    ),
    "zimbraInterceptBody": (
        "archive",
        "Intercettazione legale: testo",
        "Legal intercept: body",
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

# enum value -> (Italian, English)
VALUES = {
    "suspended": ("sospeso", "suspended"),
    "zsync": ("ActiveSync", "ActiveSync"),
    "imap": ("IMAP", "IMAP"),
    "pop3": ("POP3", "POP3"),
    "http_basic": ("HTTP (autenticazione di base)", "HTTP (basic authentication)"),
    "http_dav": ("CalDAV e CardDAV", "CalDAV and CardDAV"),
    "soap": ("SOAP (webmail e API)", "SOAP (webmail and API)"),
    "subject": ("per oggetto", "by subject"),
    "subjrefs": ("per oggetto e riferimenti", "by subject and references"),
    "references": ("per riferimenti", "by references"),
    "strict": ("solo risposte esplicite", "explicit replies only"),
}

# Never shown in the settings tree of an account: changed on their own page or tab
# (general data, status, forwarding, automatic reply, signatures, administrators),
# written by the server or by the user's client, or tokens and codes.
ACCOUNT_ELSEWHERE = {
    "zimbraCOSId", "zimbraSignatureId",
    "displayName", "givenName", "gn", "sn", "cn", "description", "zimbraNotes",
    "zimbraAccountStatus", "zimbraHideInGal", "zimbraPasswordMustChange",
    "zimbraPrefMailForwardingAddress", "zimbraMailForwardingAddress",
    "zimbraPrefMailLocalDeliveryDisabled", "zimbraPrefOutOfOfficeReplyEnabled",
    "zimbraPrefOutOfOfficeReply", "zimbraPrefOutOfOfficeFromDate",
    "zimbraPrefOutOfOfficeUntilDate", "zimbraPrefOutOfOfficeExternalReplyEnabled",
    "zimbraPrefOutOfOfficeExternalReply", "zimbraPasswordLockoutFailureTime",
    "zimbraPasswordLockoutLockedTime", "zimbraMailHost",
    "zimbraPrefMailSignature", "zimbraPrefMailSignatureHTML", "zimbraSignatureName",
    "zimbraPrefDefaultSignatureId", "zimbraPrefMailSignatureContactId",
    "zimbraPrefIdentityName", "zimbraPrefWhenInFolderIds", "zimbraPrefWhenInFoldersEnabled",
    "zimbraIsAdminAccount", "zimbraIsDelegatedAdminAccount", "zimbraIsDomainAdminAccount",
    "zimbraAdminConsoleUIComponents", "zimbraAdminSavedSearches",
}  # fmt: skip
ACCOUNT_INTERNAL = {
    "zimbraAuthTokens", "zimbraCsrfTokenData", "zimbraInvalidJWTokens",
    "zimbraAuthTokenValidityValue", "zimbraRecoveryAccountVerificationData",
    "zimbraResetPasswordRecoveryCode", "zimbraMailSieveScript",
    "zimbraMailOutgoingSieveScript", "zimbraSharedItem", "zimbraPrimaryEmailChangeHistory",
    "zimbraVersion", "zimbraMailboxLocationBeforeMove", "zimbraZimletUserProperties",
    "zimbraPrefQuickCommand", "zimbraPrefWebClientOfflineBrowserKey",
    "zimbraPasswordModifiedTime", "zimbraQuotaLastWarnTime",
    "zimbraExternalAccountDisabledTime", "zimbraTwoFactorAuthLockoutFailureTime",
    "zimbraTwoFactorAuthEnabled", "zimbraIsSystemAccount", "zimbraIsSystemResource",
    "zimbraIsCustomerCareAccount", "zimbraIsMobileGatewayAppAccount",
    "zimbraIsExternalVirtualAccount", "zimbraVirtualAccountInitialPasswordSet",
    "zimbraDebugInfo", "zimbraFeatureAddressUnderVerification",
    "zimbraFeatureAddressVerificationStatus", "zimbraPrefPasswordRecoveryAddressStatus",
    "zimbraAccountCalendarUserType", "zimbraArchiveAccount", "zimbraLastLogonTimestamp",
    "zimbraPrefAcceptedClientTOS", "zimbraMobileSyncKeyFormatConvertedFolders",
    "zimbraTouchJSErrorTrackingKey", "zimbraCommunityAPIClientID",
}  # fmt: skip
# Changed on the Policies form of the class of service card (not twice in its tree).
COS_ELSEWHERE = {
    "cn", "description", "zimbraNotes", "zimbraPasswordMinLength", "zimbraPasswordMaxAge",
    "zimbraPasswordLockoutEnabled", "zimbraPasswordLockoutMaxFailures",
    "zimbraPasswordLockoutDuration", "zimbraMailMessageLifetime", "zimbraMailTrashLifetime",
    "zimbraMailSpamLifetime", "zimbraFeatureMobileSyncEnabled", "zimbraMailHostPool",
    "zimbraAdminSavedSearches",
}  # fmt: skip
