# Work Inbox — documento dei requisiti

Versione 1.0, 23 dicembre 2026. **Progetto personale, locale, inizialmente a utente singolo.**

## 1. Problema e obiettivo

Il lavoro arriva in maniera non strutturata via mail, chat private e canali Teams, issue/PR GitHub e richieste informali. Oggi il titolare gestisce gli impegni principalmente a memoria. L'app non deve imporre un nuovo processo ai colleghi: deve raccogliere richieste, individuare azioni, collegare contesto e offrire una sola vista affidabile.

**Esito desiderato:** aprire la dashboard al mattino e sapere che cosa fare, perché, entro quando, da quale fonte arriva e che cosa è in attesa di altri.

Vincoli: evitare duplicazioni e rumore; poter correggere l'AI; osservare la riservatezza aziendale; non scrivere su servizi esterni; non inferire scadenze come fossero certe.

## 2. Funzioni e priorità

| ID | Funzione | Priorità | Accettazione essenziale |
|---|---|---|---|
| R01 | Dashboard personale | MVP | Attività ordinate e filtrabili per stato, progetto, priorità, fonte e data. |
| R02 | Inserimento rapido | MVP | Creare attività o importare una nota/testo manuale; testo revisionabile. |
| R03 | Inbox richieste | MVP | Proposte da confermare, ignorare, modificare o associare a un'attività esistente. |
| R04 | Gestione attività | MVP | Creare, modificare, pianificare, avviare, mettere in attesa, completare, riaprire, annullare. |
| R05 | Estrazione AI strutturata | MVP | Output validato; distingue richieste, informazioni, domande e aggiornamenti; mostra i dati non certi. |
| R06 | IMAP in sola lettura | MVP, gated | Import incrementale, nessuna modifica alle email, retry idempotente, indicatori di errore. |
| R07 | Deduplicazione | MVP | Stessa fonte non duplica; similarità fra fonti crea suggerimenti, mai fusioni automatiche. |
| R08 | Briefing giornaliero | MVP | Mostra arretrati, priorità, scadenze, nuove proposte e blocchi; esplicita fonti non sincronizzate. |
| R09 | Progetti | MVP | Progetti ed etichette personalizzabili, con categoria Da classificare. |
| R10 | Ricerca e tracciabilità | MVP | Ogni proposta/attività importata mantiene riferimento alla fonte e alla motivazione. |
| R11 | GitHub in sola lettura | Fase 2, gated | Issue e PR degli ambiti consentiti, commenti selezionati, link reali; aggiornamenti alla stessa origine. |
| R12 | Teams in sola lettura | Fase 3, gated | Chat autorizzate e canali selezionati, thread e riferimenti se disponibili; nessuna intercettazione indiscriminata. |
| R13 | Pianificazione | Fase 4 | Carico giornaliero e settimanale, stime manuali, suggerimenti di blocchi di lavoro non vincolanti. |
| R14 | Follow-up | Fase 4 | Attività in attesa con responsabile, data di ricontatto, promemoria locale. |
| R15 | Riepilogo settimanale | Fase 4 | Completate, nuove, bloccate, ancora aperte; conteggi riproducibili. |
| R16 | Backup/esportazione | MVP | Backup locale verificabile, CSV/JSON di attività e sorgenti minime, cancellazione secondo policy. |

Fuori ambito: scrivere email o messaggi Teams, cambiare issue reali, auto-assegnare colleghi, monitorare colleghi o canali non pertinenti, time tracking invasivo, sincronizzazione bidirezionale, gestione multiutente, ERP, automazioni che utilizzino credenziali aziendali non autorizzate. Queste funzionalità richiedono un nuovo requisito e una valutazione separata.

## 3. Flusso di lavoro

1. Il connettore importa elementi pertinenti nell'ambito autorizzato; l'utente può anche inserire note manualmente.
2. Una regola locale limita e normalizza il contenuto; l'AI autorizzata interpreta richieste e aggiornamenti.
3. Il sistema presenta proposte in inbox: titolo, azione concreta, priorità suggerita, progetto suggerito, eventuale scadenza, motivazione, confidenza qualitativa, riferimenti e ambiguità.
4. L'utente accetta, corregge, ignora o associa. La conferma crea/aggiorna l'attività locale.
5. Le nuove informazioni su richieste esistenti producono proposte di aggiornamento, non sovrascritture silenziose.
6. Il briefing e la dashboard si basano sullo stato reale delle attività, con segnalazione della freschezza di ciascuna fonte.

### Esempi sintetici (non richieste aziendali reali)

| Input | Output atteso |
|---|---|
| «Puoi verificare il raster che non appare sulla mappa?» | Proposta: verificare visualizzazione raster; progetto/scadenza non determinati. |
| «Mi servono i risultati entro venerdì alle 16» | Proposta con scadenza relativa risolta nel contesto temporale della fonte solo se univoca; evidenza originale. |
| «Grazie, adesso funziona» | Possibile aggiornamento di una precedente attività; nessuna chiusura automatica. |
| «Per informazione abbiamo aggiornato il manuale» | Informativa, normalmente nessuna proposta operativa; resta possibile revisione manuale. |
| «C'era la issue #123, ma è lo stesso problema della mail ieri» | Suggerimento di collegamento; conferma utente. |
| Nota vocale trascritta: «Devo controllare i permessi del database» | Proposta manuale con titolo operativo e nessuna scadenza inventata. |

## 4. Dati di un'attività

- Titolo operativo, descrizione sintetica, progetto, etichette.
- Stato: **Da fare**, **In corso**, **In attesa**, **Completata**, **Annullata**.
- Priorità: P0 urgente, P1 alta, P2 normale, P3 bassa; default P2 e proposta esplicita di modifica.
- Richiedente, se noto e pertinente; responsabile locale (default utente), eventuale persona da cui si attende risposta.
- Data di creazione, modifica, eventuale data limite, data pianificata e data follow-up.
- Durata stimata facoltativa, non trasformata in obbligo.
- Blocco/motivazione, eventuali dipendenze, note di avanzamento.
- Riferimenti a una o più fonti, identificatori e link quando realmente disponibili.
- Cronologia minima di eventi e associazioni; chiusura e riapertura distinguibili.

**Stati dell'inbox distinti dallo stato attività:** Da rivedere, Accettata, Ignorata, Associata. Un elemento può produrre più proposte distinte; un'attività può ricevere più fonti.

### Priorità

- P0: incidente o vincolo urgente comprovato; richiede conferma.
- P1: scadenza ravvicinata, blocco di altre persone o impatto significativo documentato.
- P2: lavoro ordinario.
- P3: miglioramento non urgente/da pianificare.

Le priorità non dipendono solo dalla parola «urgente». L'AI deve spiegare l'evidenza, indicare incertezza e non sostituirsi alla decisione dell'utente.

## 5. Design UX

Dashboard desktop-first, usabile da mobile; tema chiaro/scuro, alta leggibilità, navigazione rapida. Evitare schermate decorative o metriche inventate.

- **Oggi:** priorità confermate, scadenze, arretrati, blocchi, nuove proposte e sincronizzazione.
- **Inbox:** coda revisionabile con anteprima minima fonte, azione accept/edit/ignore/link, filtri per fonte.
- **Attività:** lista/board, ricerca, ordinamento, filtri, modifica inline e dettaglio con storia.
- **Progetti:** riepiloghi e filtri, gestione categorie.
- **In attesa:** attese ordinate per data di follow-up.
- **Impostazioni:** sorgenti, ambiti ammessi, frequenze, provider AI, stato sync, retention, backup/esportazione.

Scegliere layout originale e semplice; non replicare UI di altri gestionali. Tutti i controlli devono produrre effetti reali; nessun mock spacciato per connessione attiva.

## 6. Requisiti non funzionali

- **Privacy:** elaborazione locale per default; nessuna trasmissione aziendale verso servizi AI non autorizzati. Non salvare i corpi integrali o allegati per default.
- **Sicurezza:** accesso solo locale, segreti fuori repo/log, TLS verificato, privilegi minimi, blocco dei connettori non autorizzati, contenuti fonte non attendibili.
- **Affidabilità:** errori e retry visibili; sincronizzazione ripetuta non crea duplicati; nessuna promessa di copertura totale.
- **Usabilità:** aggiunta nota/attività manuale in pochi secondi; navigazione e modifiche tramite tastiera.
- **Auditing:** modifiche significative e provenienza riconoscibili; nessun raw content nei log.
- **Continuità:** database e cache persistono al riavvio; backup e ripristino testati.
- **Configurabilità:** frequenze, lookback, ambiti sorgenti e retention devono essere configurabili e autorizzati, non hardcoded.
- **Performance:** con dataset sintetico di 500 attività, risposta percepita rapida; documentare misure e ambiente, senza inventare metriche.

## 7. Definition of MVP

MVP accettabile quando:
- utente può gestire note e attività; dashboard e inbox hanno dati reali dell'app;
- classifier mock e provider locale configurabile danno proposte strutturate, correggibili e tracciabili;
- import IMAP simulato supera test di sicurezza, errori, ri-esecuzione e dedup;
- connettore IMAP reale resta disabilitato di default e, se approvato, consente uno smoke test locale minimo in sola lettura;
- briefing riproducibile, backup ripristinabile, istruzioni di avvio e test presenti;
- non è necessario che Teams/GitHub siano già funzionanti per dichiarare il primo MVP completato.

GitHub e Teams sono i successivi obiettivi prioritari. Nessuna autorizzazione a priori è presunta.
