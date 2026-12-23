# Work Inbox — piano di sviluppo per Codex

Obiettivo: consegne incrementali, tutte verificabili. Non produrre tutto in una sola sessione; la prima release utile può funzionare anche con note manuali e posta simulata. Stime in giornate di lavoro indicativo (non promessa), dipendenti da accessi, test e decisioni aziendali.

| Fase | Obiettivo | Stima indicativa | Gate |
|---|---|---:|---|
| 0 | Skeleton e tooling | 1 | Avvio riproducibile, nessuna connessione reale |
| 1A | Core attività e UI | 2–3 | Flusso manuale end-to-end |
| 1B | Inbox e AI | 2–3 | Proposte controllate, fixture testate |
| 1C | IMAP | 2–3 | Sola lettura, permesso e smoke test opzionale |
| 1D | Briefing, backup e MVP | 1–2 | Release verificata |
| 2 | GitHub | 1–3 | Accessi minimi e sync verificato |
| 3 | Teams | 2–5+ | Permessi tenant e ambiti verificati |
| 4 | Pianificazione, follow-up, report | 2–3 | UX flusso quotidiano |
| 5 | Consolidamento | 1–2 | Correzioni, documentazione, rilascio locale |

## Fase 0 — Base tecnica

- Inventario versioni Python/Node/npm/Docker/Compose, scegliere combinazioni compatibili e fissare lockfile.
- Repository separato, struttura backend/frontend, .gitignore, .env.example con dati fittizi, STATUS.md.
- Backend FastAPI con /health, configurazione validata, migrazioni Alembic e DB SQLite di sviluppo.
- Shell Angular con menu Dashboard, Inbox, Attività, Progetti, Impostazioni; stato vuoto comprensibile.
- Configurazione Compose e alternativa locale; frontend e backend comunicano via same-origin/proxy.
- pytest, linter/formatter, test/lint frontend, smoke test avvio; setup e teardown documentati.
- Fixture sinteticamente generate; connettori reali tutti spenti.

**Accettazione:** avvio da nuova checkout documentato; /health 200; frontend carica senza errori; migrazione applicabile e test green oppure limitazioni dichiarate; nessun traffico ai sistemi aziendali e nessuna credenziale richiesta.

## Fase 1A — Registro attività

- Implementare schema/migrazioni progetto, task, eventi, etichette e dipendenze.
- CRUD, stati, priorità, filtri, ricerca, scadenze, versioni e note.
- Dashboard aggregata; task list/detail e quick add; vista in attesa.
- API con test e scenari vuoti/errori, nessuna metrica finta.
- Date solo giorno e date/ora distinte; Europe/Rome visualizzato.
- Import nota manuale e attività senza chiamate a modelli esterni.

**Accettazione:** crea, pianifica, avvia, blocca, completa, riapri e filtra; stato persiste al riavvio; almeno un test integrato del percorso e vincoli; UI desktop/mobile verificata.

## Fase 1B — Inbox, dedup e classifier

- Source_item, inbox_proposal, task_source, revisioni e audit.
- Pipeline indipendente dalla fonte: normalizzazione → classifier mock → proposta revisionabile.
- Implementare schema JSON validato, provider interface, fake con dataset sintetico, gestione incoerenze/date/ambiguità.
- Accetta modifica, ignora, associa; prevenire doppio click/accept concorrenti.
- Suggerimenti semantici locali e riferimenti esatti, conferma umana; un singolo elemento può produrre più task.
- Provider locale opzionale configurabile, verifica disponibilità senza upload reale; nessun fallback remoto automatico.
- Test delle istruzioni ostili nelle fonti e output invalido.

**Accettazione:** esempio sintetico genera proposta; seconda acquisizione non duplica; mail finta e issue finta simili propongono associazione ma non fondono; il modello non decide da solo stati o date; test con injection non causa azioni o chiamate.

## Fase 1C — Email IMAP

- Implementare adapter IMAP sottoposto a fake server/test.
- TLS verificato, readonly, UID, PEEK, scope, limiti, UIDVALIDITY, ripresa e backoff.
- IMAP config senza segreti nel repository; comando smoke test locale interattivo, controllato dal titolare.
- Prima lettura reale solo se approvato; header/minimo pertinente, finestra iniziale 7 giorni max 100 elementi, impostazioni esplicite prima dell'import dei contenuti.
- Nessun allegato, niente HTML attivo, log minimizzati. Dry-run senza invocare un modello remoto.
- Pannello sorgente: mai sincronizzata, attiva/disattiva, errore, ultimo successo, conteggi.
- Soltanto dopo approvazione, import limitato e review manuale delle proposte.

**Accettazione:** mock prova assenza di comandi mutanti; messaggi non marcati letti; errori/riprocess non duplicano; cursor corretto; flag e contenuto non alterati. Test reale, se autorizzato, fatto dall'utente; status visibile senza messaggi, token o password. Se non autorizzato, restare in modalità simulata.

## Fase 1D — MVP e briefing

- Dashboard Oggi con priorità, scadenze, nuovi item, attese e blocchi.
- Briefing deterministico per default dai dati locali, senza AI remota.
- Scheduler a scelta utente, idempotente e persistente; no job paralleli sulla stessa sorgente.
- Bozza mattutina 09:00 e serale 18:00 (giorni lavorativi; personalizzabile e disabilitabile).
- Backup/restore e export CSV/JSON minimizzati. Retention configurabile in conformità alle policy.
- Test flusso end-to-end, docs setup, istruzioni sicurezza, stati errori e checklist release.

**Accettazione:** briefing concorda con DB; dati persistono; restore verificato su copia; mock mode funzionante out-of-the-box. Gate MVP: se nessuna fonte reale è consentita, MVP locale/manuale rimane usabile e stato reale è dichiarato.

## Fase 2 — GitHub in lettura

- Prima: stabilire account/repository consentiti e criteri di attività (assigned/mentions/selected repos); esaminare doc ufficiale, modalità auth a privilegi minimi e policy.
- Adapter mockato, pagination/rate limit, versioni fonte e link reali.
- Collegare issue/PR/commenti pertinenti; stati esterni sono suggerimenti, non scritture.
- Smoke test selettivo locale quando approvato.
- Risoluzione duplicati fra email e GitHub.

**Accettazione:** import replay/idempotente; link nativi; errori di accesso visibili; nessuna API di modifica; test sorgente esterna chiusa propone una chiusura senza alterare task.

## Fase 3 — Teams

- Prima: verificare tenant, disponibilità e consenso Microsoft Graph/API approvate, chat private e canali consentiti, requisiti per eventuali accessi differenti.
- Mock con thread, reply, messaggi modificati e duplicati.
- Limitare lettura agli ambiti concordati; cursori e retry, link solo reali, log sanitizzati.
- Smoke test su una chat/un canale approvato; estensione graduale, non bulk ingestion.
- Gestire permessi insufficienti con fallback manuale. Nessuna strategia alternativa che aggiri autorizzazione.

**Accettazione:** accesso autorizzato oppure fonte marcata non disponibile; thread collegati, non duplicati; richieste pertinenti distinguibili dal rumore; nessun messaggio inviato o reazione modificata.

## Fase 4 — Assistente organizzativo

- Vista settimana/lavoro previsto, follow-up, stime configurabili e carico.
- Promemoria in dashboard; eventuale notifica esterna soltanto come requisito separato.
- Riepilogo settimanale, progetti, numero attività e cronologia.
- Guida alla priorità e suggerimenti di timeboxing; utente conferma.
- Rifinire scorciatoie, ricerca, filtri e stato sync.

**Accettazione:** report usa dati reali persistiti, distingue stimato/effettivo e incompletezza sorgenti; promemoria non duplicati; task urgente con motivazione verificabile.

## Fase 5 — Consolidamento

- Audit permessi, segreti, logging, sanitizzazione, retention e backup.
- Dataset sintetico ampio, regressioni, test aggiornamento/migrazione.
- Test da installazione nuova e riavvio; documentazione recupero errori.
- Verifica UI dimensioni desktop e mobile; accessibilità tastiera/focus.
- Versione locale v1.0 con changelog e limiti noti.

## Regola operativa per ogni fase

1. Codex legge documenti e STATUS.md.
2. Presenta piano breve per la fase richiesta; non implementa fasi ulteriori.
3. Esegue modifiche, migrazioni e test in ambiente corrente.
4. Ispeziona output, corregge regressioni, valida UI se disponibile.
5. Aggiorna STATUS.md e README (comandi, esiti verificati, decisioni, limiti).
6. Riporta cosa funziona, cosa manca, gate successivo. Non procedere senza richiesta.

### Prompt ricorrente

```text
Leggi AGENTS.md, REQUISITI.md, ARCHITETTURA.md, PIANO_SVILUPPO_CODEX.md
e STATUS.md. Implementa solo la prossima fase approvata del piano.
Mantieni l'app utilizzabile e le integrazioni in sola lettura, lascia
disabilitati i provider non approvati, usa test sintetici, non inventare
risultati. Esegui i test e aggiorna STATUS.md e README, poi fermati.
```
