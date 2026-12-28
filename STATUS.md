# Stato di Work Inbox

## Fase 5 completata il 24 dicembre 2026

Rilascio locale **v1.0.0**, schema SQLite `0009`. Il [changelog](CHANGELOG.md) raccoglie funzionalità e limiti. Il [README](README.md) descrive aggiornamento, recupero e prima prova operativa.

- L’API rifiuta letture e scritture browser da origini differenti. I nuovi file SQLite sono creati con permessi `0600`. I parametri SQL sono omessi dai messaggi SQLAlchemy. I comandi di import reale mantengono conferma interattiva, TLS e sola lettura. Le risposte di errore di validazione non mostrano i valori del payload.
- Backup e ripristino possono copiare anche una revisione precedente riconosciuta. Verificano integrità e chiavi esterne e pubblicano solo in una destinazione nuova. La retention continua a seguire le impostazioni del registro e il comando esplicito per la rimozione dei backup.
- Il collegamento **Vai al contenuto** porta il focus alla sezione principale. I lockfile e i manifest indicano la versione 1.0.0.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `uv sync --locked` in un ambiente nuovo, `pytest -q`, Ruff | 40 test superati e lint/formato riusciti. Verificati 500 attività ed eventi sintetici, aggiornamento, replay dopo riavvio, richieste da altre origini, errori privi del valore immesso e permessi `0600`. |
| `npm ci`, `npm run lint`, `npm test`, `npm run build` | Installazione da lockfile riuscita, 5 test superati, lint e build riusciti. |
| CLI `storage backup --previous-schema`, `storage restore --previous-schema`, `alembic upgrade head`, `alembic check` | Copia di una revisione `0008` su un nuovo file, migrazione a `0009`, schema coerente e permessi `0600`. |
| Avvio nativo e browser | Backend raggiungibile. Proposta sintetica confermata nell’Inbox e visibile nel briefing e nella cronologia. Focus spostato al contenuto con Invio. Verificata assenza di scorrimento orizzontale a 1280 e 390 px. |
| Compose su progetto e volume sintetici | Il resolver della build standard non risolveva PyPI. Con l’override documentato, build e avvio riusciti. `/health`, creazione attività e persistenza dopo riavvio verificati. Volume di collaudo rimosso. |

### Uso operativo

La prova reale di email e GitHub si avvia dal terminale del titolare. Email legge oggetto e data di ricezione in INBOX negli ultimi sette giorni. GitHub legge un repository autorizzato per volta. Teams resta sintetico finché non è disponibile un connettore Graph configurato per il tenant, gli ambiti concordati e la finestra approvata. Il collaudo non ha usato credenziali, sorgenti reali o il database operativo preesistente.

## Fase 4 completata il 24 dicembre 2026

**Settimana** mostra carico per giorno e settimana, stime, durate effettive, conteggi per progetto, cronologia e copertura delle fonti. **Dashboard Oggi** mostra un ricontatto per attività in attesa con data raggiunta. Le motivazioni di priorità usano la scadenza e la priorità registrate. Il blocco suggerito si salva dopo conferma esplicita e con controllo della versione dell’attività.

| Componente | Risultato |
|---|---|
| `backend/app/services/planning.py` e `backend/app/api/planning.py` | Report da SQLite e suggerimenti deterministici in `GET /api/reports/weekly`. |
| `backend/migrations/versions/0009_task_actual_minutes.py` | Durata effettiva facoltativa, separata dalla stima e inizialmente vuota per i record esistenti. |
| `frontend/src/app/planning/` e registro | Vista Settimana, conferma dei blocchi, ricontatti con referente, filtro per giorno e ricerca estesa a persone e riferimenti. |

### Scelte e limiti

- La capacità di partenza è 480 minuti per giorno lavorativo e si regola nella vista. I suggerimenti tengono conto del carico stimato di tutti i progetti. La conferma salva una data, senza riservare un orario.
- Le durate effettive sono manuali e attribuite all’ultimo completamento della settimana per attività. I conteggi storici degli stati derivano dalle transizioni. Titolo, progetto e durate riflettono i dati correnti del registro.
- I ricontatti sono locali alla dashboard. La copertura delle fonti riflette gli ultimi sync registrati e Teams reale è segnato come non disponibile. Il collaudo ha usato attività e database sintetici separati.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `pytest -q`, `ruff check .`, `ruff format --check .` | 38 test superati. Verificati conteggi ripetibili, stime e durate mancanti, ricontatti, precedenze e conferma con versione, archivio storico e confine settimanale all’ora legale. Lint e formato riusciti. |
| `alembic upgrade 0008`, `alembic upgrade head`, `alembic current`, `alembic check` | `0009 (head)` su SQLite temporaneo e schema coerente. Il test di migrazione verifica anche la conservazione di attività, fonti e collegamenti. |
| `npm run lint`, `npm test`, `npm run build` | 5 test superati. Lint e build riusciti. |
| Avvio nativo, proxy e browser in loopback | `/health` riuscito. La settimana mostra 20 minuti stimati e 35 effettivi nel caso iniziale. Il blocco confermato compare nel filtro giornaliero. Verificati motivazione P0, un solo ricontatto dopo l’aggiornamento, copertura e layout a 390 px senza scorrimento orizzontale. |
| Prova locale su SQLite con 500 attività e 500 eventi sintetici | Conteggi e carico attesi, 53 ms per una chiamata al servizio report in locale, esclusi HTTP e rendering. |

Il titolare ha approvato la Fase 4 e autorizzato la Fase 5.

## Fase 3 completata il 24 dicembre 2026

La revisione `0008` aggiunge Teams sintetico alla coda e al filtro delle attività. La simulazione di sola lettura limita l’acquisizione a messaggi e risposte degli ultimi sette giorni. Le richieste esplicite generano proposte da rivedere, con riferimenti locali e suggerimenti per thread. Acquisizione, revisioni e avanzamento del cursore usano una sola transazione.

Il pannello mostra accesso negato, quota e alternativa manuale. Il collegamento reale risulta non disponibile in attesa di verificare registrazione, consenso del tenant, ambito e vincoli temporali di Microsoft Graph. Il collaudo ha usato dati sintetici.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `ruff check .`, `ruff format --check .`, `pytest` | Lint e formato riusciti, 36 test superati. Verificati chat e canale, finestra, risposte, replay, modifiche, raggruppamento, esclusione delle conversazioni informative, accesso negato e quota. |
| Migrazione da `0007` a `0008` e `alembic check` su SQLite di prova | Schema coerente. Conservati fonti, proposte e collegamenti alle attività. |
| `npm run lint`, `npm test`, `npm run build` | Lint e build riusciti, 5 test superati. |
| Browser su avvio locale | Backend disponibile, due proposte alla prima sincronizzazione, zero alla seconda, una nuova revisione dopo la modifica, accesso negato visibile e Inbox filtrata su Teams con riferimenti in comune. |

Il titolare ha approvato la Fase 3 e autorizzato la Fase 4 con dati sintetici.

## Fase 2 completata il 24 dicembre 2026

La revisione `0007` salva cursore, quota, ultimo tentativo ed esito per repository e criterio. Il connettore acquisisce issue, pull request e commenti recenti con GET, preserva i link nativi validati e crea proposte locali per la revisione. La chiusura GitHub suggerisce di valutare l’attività associata e lascia invariato il suo stato. Email e GitHub possono suggerire un’associazione per riferimento esatto o somiglianza.

### Scelte e limiti

- La finestra iniziale è di sette giorni. La scansione successiva applica una sovrapposizione di cinque minuti, entro la stessa finestra. I criteri disponibili sono repository scelto, assegnazioni o menzioni nel testo e nei commenti letti.
- La simulazione è disponibile da Impostazioni. La modalità reale è un comando manuale con repository esplicito e token immesso nel terminale. Lo scope, l’account e il token reali non sono stati usati per il collaudo.
- Il lettore usa un host fisso, non segue redirect e non invoca API di scrittura. I link esterni sono mostrati solo per fonti reali validate. Il connettore considera i commenti ordinari, con estratti limitati, e lascia fuori le discussioni inline delle review.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `ruff check .`, `ruff format --check .`, `pytest -q` | Lint e formato verdi, 33 test backend superati. Verificati GET, redirect rifiutato, finestra e filtri, due pagine, replay, link nativi, chiusura senza transizione, quota e accesso negato. |
| `alembic upgrade 0006`, `alembic upgrade head`, `alembic current`, `alembic check` | `0007 (head)` su SQLite temporaneo e schema coerente. |
| `npm run lint`, `npm test`, `npm run build` | 5 test frontend superati, lint e build riusciti. |
| Browser su avvio nativo in loopback | Prima sincronizzazione con due proposte, replay senza nuove proposte, chiusura suggerita ed errore di accesso visibile. Pannello verificato anche a 390 px. |

### Approvazione successiva

Il titolare ha approvato la Fase 2 e autorizzato la Fase 3. Il collaudo della Fase 2 ha usato soltanto dati sintetici.

## Estensione IMAP aziendale approvata il 24 dicembre 2026

Il titolare ha confermato il perimetro **INBOX**, **sette giorni**, **oggetto e data di ricezione**, **senza tetto totale**. La revisione `0006` aggiunge cursore e stato separati dalla simulazione. `app.imap.import_real` si avvia dal terminale con conferma interattiva e credenziali temporanee. Le proposte sono locali, a bassa confidenza e soggette a conferma umana.

- Una scansione lavora a blocchi da 100 UID e salva il cursore solo dopo aver salvato le proposte del blocco. Un blocco locale impedisce due importazioni contemporanee per la stessa casella.
- La prova sintetica ha esaminato 236 UID, escluso due messaggi fuori finestra, ripreso dopo un errore nel secondo blocco e confermato che la ripetizione non duplica le fonti. Passati 30 test backend, 5 frontend, lint e build. La migrazione `0006` è testata su SQLite temporaneo.
- La casella reale e il database in uso sono rimasti intatti. Il primo collegamento è riservato al titolare. L’episodio non modifica il gate per la Fase 2.

## Fase 1D completata il 24 dicembre 2026

Il MVP locale offre Dashboard Oggi, riepilogo live deterministico, bozze pianificate persistenti e strumenti locali per backup, ripristino ed export. La revisione `0005` aggiunge le tabelle dello scheduler e delle bozze. Il registro e l’Inbox continuano a funzionare in modalità manuale e simulata.

### Scelte e limiti

- Lo scheduler parte disattivato. Gli orari iniziali sono 09:00 e 18:00 dal lunedì al venerdì nel fuso dell’app, inizialmente Europe/Rome. Recupera le fasce trascorse nello stesso giorno e salva una sola bozza per fascia. Una bozza recuperata riporta lo stato al momento della generazione.
- L’eventuale sincronizzazione periodica usa solo la casella IMAP simulata e condivide il blocco transazionale con la sincronizzazione manuale. Un errore della sorgente resta visibile nel briefing.
- Le politiche di conservazione sono configurabili per bozze e backup. I backup sono rimossi solo tramite un comando esplicito, con anteprima disponibile. Le attività e le fonti non vengono eliminate in automatico. Il restore crea una nuova copia e rifiuta destinazioni esistenti o schemi incompatibili.
- Sono stati usati solo dati sintetici e database temporanei. Integrazioni reali e modelli remoti sono fuori dal collaudo. Il database in uso è rimasto intatto.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `ruff check .`, `ruff format --check .`, `pytest -q` | Lint e formato verdi, 28 test backend. Confermati briefing e contatori in accordo con lo stato delle attività, due tentativi concorrenti senza doppioni, persistenza dopo riapertura di SQLite, backup e ripristino con attività e fonti, export limitato e conservazione con anteprima. |
| `alembic upgrade 0004`, `alembic upgrade head`, `alembic current`, `alembic check` | Migrazione a `0005 (head)` su database temporaneo e schema coerente. |
| `npm run lint`, `npm test`, `npm run build` | ESLint e Prettier verdi, 5 test frontend e build riuscita. |
| Avvio nativo e browser su loopback | Dashboard live con quattro proposte, salvataggio della configurazione, bozza mattutina generata e selezionabile. Dashboard a 390 px senza overflow orizzontale. |
| CLI `preview`, `backup`, `restore`, `export csv`, `export json` | Eseguiti su SQLite del collaudo, con permessi `0600` sui file di uscita. |
| `docker compose config --quiet` | Configurazione valida. Il collaudo di avvio è stato svolto in modalità nativa. |

### Approvazione successiva

Il titolare ha approvato la Fase 1D e la Fase 2 con GitHub in sola lettura, finestra di sette giorni e collaudo sintetico.

## Fase 1C completata il 24 dicembre 2026

L’adattatore IMAP acquisisce soltanto l’oggetto e la data di ricezione. Il pannello Impostazioni gestisce una casella sintetica, disattivata di default, con stato, conteggi, ultimo successo ed errori. La revisione `0004` salva il cursore `UIDVALIDITY`/UID e l’attesa dopo gli errori. L’Inbox riceve proposte revisionabili tramite il mock.

### Scelte e limiti

- La sincronizzazione HTTP usa esclusivamente la casella sintetica. Il dry-run reale è un comando interattivo separato per il titolare e richiede previa autorizzazione. Nel collaudo non sono state usate caselle reali o credenziali.
- È ammessa soltanto INBOX, con una finestra di sette giorni, massimo 100 UID per esecuzione e massimo 2048 byte per intestazione. Nessuna acquisizione di corpo, HTML, allegati o indirizzi. L’importazione reale non è attivata.
- In caso di errore il cursore rimane fermo e il tentativo successivo è soggetto a backoff. Dopo un cambio di `UIDVALIDITY`, la finestra viene riesaminata con nuovi riferimenti. La persistenza delle proposte e del cursore avviene nella stessa transazione.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `ruff check .`, `ruff format --check .`, `pytest -q` | Lint e formato verdi, 25 test backend passati. Il server finto su socket locale ha osservato `EXAMINE`, `UID SEARCH` e `UID FETCH` con `BODY.PEEK` e nessun comando mutante. Verificati anche flag invariati, limiti, backoff, ripresa, replay, cambio di UIDVALIDITY e impostazioni TLS. |
| `alembic upgrade 0003`, `alembic upgrade head`, `alembic current`, `alembic check` | `0004 (head)` su SQLite temporaneo e schema coerente. |
| `npm run lint`, `npm test`, `npm run build` | Lint e build verdi, 5 test frontend passati. |
| Avvio nativo e browser su loopback | Provati attivazione, sincronizzazione, seconda lettura senza nuove proposte e passaggio all’Inbox. A 390 px il pannello non ha mostrato scorrimento orizzontale. |

### Approvazione

Il titolare ha approvato la Fase 1C e autorizzato la Fase 1D con dati sintetici.

## Fase 1B completata il 23 dicembre 2026

L’Inbox acquisisce fonti sintetiche, valida le proposte e permette di accettarle con modifiche, ignorarle o associarle a un’attività esistente. Una seconda acquisizione della stessa revisione non aggiunge proposte. Ogni decisione è registrata e le fonti associate si vedono nel dettaglio dell’attività.

| Componente | Risultato |
|---|---|
| `backend/migrations/versions/0003_inbox_revisions_and_review.py` | Tabelle per fonti, revisioni, proposte, associazioni e audit. Vincoli per identità della fonte, revisione e proposta. |
| `backend/app/inbox/` e `backend/app/api/inbox.py` | Normalizzazione, mock deterministico, schema di output, controllo delle scadenze suggerite, deduplicazione e revisione transazionale. |
| `frontend/src/app/inbox/` | Coda con filtri, correzione prima dell’accettazione, suggerimenti, associazione, annullamento della decisione e cronologia. |
| `backend/app/fixtures/inbox_demo.json` | Email, issue, nota con due richieste, informativa e revisione ricostruibili su richiesta. |

### Scelte e limiti

- Le proposte sono suggerimenti. Il classificatore non crea attività, non cambia stati e non imposta scadenze. Una scadenza relativa viene mostrata solo se ancorabile alla fonte. Il modulo salva esclusivamente i dati confermati dall’utente.
- Il confronto locale usa riferimenti esatti e termini normalizzati con equivalenze semplici. La validazione scarta risultati incoerenti e lascia la fonte revisionabile. Il testo completo resta in memoria durante l’elaborazione, mentre SQLite conserva un estratto limitato per revisione.
- Ollama è opzionale e confinato al loopback in modalità nativa. La verifica di disponibilità e il formato della richiesta sono coperti con un simulatore. Durante il collaudo non è stato installato né eseguito un modello reale. Il mock rimane il default anche in Compose.
- Dati, account e integrazioni reali sono rimasti fuori dal collaudo. Il database in uso nel progetto non è stato migrato durante i test. Lo stack Compose di prova ha usato il resolver host per la sola build.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `ruff check .`, `ruff format --check .`, `pytest -q` | Ruff verde e 20 test backend superati. Verificati replay concorrente, doppia accettazione, fonti simili, audit, revisioni, scadenze, output invalido, istruzioni ostili senza chiamate HTTP e disponibilità del provider simulato. |
| `alembic upgrade 0002`, `alembic upgrade head`, `alembic current`, `alembic check`, `PRAGMA foreign_key_check` | Revisione `0003 (head)` su SQLite temporaneo. Progetto sintetico della Fase 1A conservato, schema coerente e vincoli validi. |
| `npm run lint`, `npm test`, `npm run build` | ESLint e Prettier verdi, 5 test frontend superati, build di produzione riuscita. |
| Browser sul proxy Angular in loopback | Quattro proposte, seconda acquisizione idempotente, titolo corretto prima dell’accettazione, issue associata alla stessa attività, rifiuto e nuova revisione verificati. Visualizzate entrambe le fonti nel dettaglio. Layout desktop e a 390 px, nessun overflow orizzontale né errore del browser. |
| `docker compose config --quiet`, avvio Compose con override di build e smoke test su loopback | Inbox e `/health` disponibili via Nginx. Acquisizione, replay e accettazione verificati via API. Migrazione e chiavi esterne valide sul volume sintetico, rimosso dopo il collaudo. |
| `git diff --check` e controllo dei file modificati | Nessun database, log, ambiente locale o credenziale nelle modifiche. |

### Approvazione

Il titolare ha approvato la Fase 1B e autorizzato la Fase 1C con dati sintetici.

## Fase 1A completata il 23 dicembre 2026

Il registro locale consente di creare e importare attività da note, pianificarle, cambiare stato, filtrarle e rivederne la cronologia. Dashboard e vista In attesa leggono il database e mostrano gli stati vuoti quando non ci sono dati.

| Componente | Risultato |
|---|---|
| `backend/migrations/versions/0002_task_register.py` | Schema per progetto, attività, eventi, etichette e dipendenze. Upgrade transazionale da `0001`. |
| `backend/app/api/` e `backend/app/services/task_register.py` | CRUD e archiviazione, ricerca, filtri, paginazione, aggregati, note manuali, controllo dell’origine e conflitti di versione. I vincoli bloccano auto-dipendenze, cicli e transizioni verso In corso o Completata con prerequisiti aperti. |
| `frontend/src/app/register/` | Dashboard aggregata, inserimento rapido, registro, dettaglio, modifica, cronologia, In attesa e gestione di progetti ed etichette. |
| `frontend/proxy.conf.json` e `frontend/nginx.conf` | Proxy della stessa origine per `/api/` in sviluppo e in Compose, con pubblicazione limitata a loopback. |

### Scelte e limiti

- La nota manuale crea un’attività dal titolo confermato dall’utente e conserva il testo nella cronologia. La rimozione di un’attività è logica. L’archiviazione di un progetto conserva le associazioni e impedisce nuove assegnazioni.
- Le date senza ora conservano il giorno. Gli istanti sono salvati in UTC e mostrati nel fuso configurato, inizialmente `Europe/Rome`. Un orario locale inesistente o ambiguo durante i cambi di ora viene segnalato. L’API accetta anche un istante con offset esplicito.
- Tutte le verifiche hanno usato titoli, persone, progetti e note sintetici, con database temporanei. Non sono stati coinvolti account, connettori, classificatori o servizi aziendali. Le sezioni Inbox e Impostazioni conservano le viste di base.
- Lo stack e i lockfile della Fase 0 sono invariati. Per la build Compose è stato riutilizzato l’override DNS di sola build documentato nel README.

### Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `ruff check .`, `ruff format --check .`, `pytest -q` in `backend/` | Ruff verde, 24 file secondo il formatter, 12 test superati. Inclusi percorso integrato, vincoli e rollback, richieste con origine errata, date e modifiche concorrenti. |
| `alembic upgrade 0001`, `alembic upgrade head`, `alembic current`, `alembic check` | Upgrade da `0001` a `0002 (head)` su SQLite temporaneo e nessuna divergenza tra migrazione e modelli. |
| `npm run lint`, `npm test`, `npm run build` in `frontend/` | ESLint e Prettier verdi, 4 test Vitest passati, build di produzione riuscita. |
| Uvicorn e `ng serve` su loopback | `/health` risponde dal backend e attraverso il proxy. Dopo un riavvio reale di Uvicorn, la risposta JSON del dettaglio era identica, inclusi stato, nota e cronologia. |
| `docker compose config --quiet` e `docker compose up --build --wait --wait-timeout 60` con override di build | Configurazione valida e avvio riuscito. In Compose, Alembic riporta `0002 (head)` e `PRAGMA foreign_key_check` non rileva violazioni. Smontato lo stack di verifica e rimosso il volume sintetico. |
| Chrome headless, su avvio nativo e Compose | Provati progetto, etichetta, import di una nota, pianificazione, avvio, messa in attesa, filtro con e senza risultati, completamento, riapertura e nota di avanzamento. Verificati rendering a 1440 px, lista e dettaglio a 390 px, assenza di overflow orizzontale nella modifica, assenza di errori JavaScript e di richieste HTTP verso altre origini. |
| `git status --short`, controllo whitespace e regole di esclusione | Solo sorgenti, test, configurazione e documentazione previsti. Database, ambiente e output di build esclusi. |

### Approvazione

Il titolare ha approvato la Fase 1A e autorizzato la Fase 1B.

## Fase 0 completata il 23 dicembre 2026

La base tecnica si avvia in modalità nativa e con Docker Compose. Il backend FastAPI verifica la disponibilità di SQLite tramite `GET /health`. La shell Angular contiene le cinque sezioni del piano, con navigazione e stati vuoti in italiano.

I cinque documenti iniziali sono stati recuperati da `~/progetti/work-inbox` e importati nel repository collegato alla sessione, `~/Documenti/ChatGPT/work-inbox`. I requisiti, l’architettura e il piano di sviluppo sono stati riportati senza modifiche.

| Componente | Risultato |
|---|---|
| `backend/` | Configurazione Pydantic validata, SQLAlchemy su SQLite, migrazione Alembic `0001`, risposta di salute 200 o 503 e validazione dell’host. |
| `frontend/` | Shell Angular con Dashboard, Inbox, Attività, Progetti e Impostazioni. L’indicatore di disponibilità usa l’endpoint sulla stessa origine. |
| `compose.yaml` | Avvio con migrazione iniziale, volume SQLite e Nginx su `127.0.0.1:8080`. L’API non ha porte pubblicate sull’host. |
| Tooling e fixture | Lockfile uv e npm, Ruff, pytest, ESLint, Prettier, Vitest e fixture generate nei test. |

## Ambiente e scelte

- Ubuntu x86_64 con Python 3.12.3, uv 0.13.15, Node.js 22.22.3, npm 10.9.8, Docker Engine 29.1.3, Compose 2.37.1 e Chrome 145.0.7632.116.
- Angular 22.3.4, CLI 22.3.2 e TypeScript 6.0.3. L’audit del primo lockfile Angular 21 segnalava vulnerabilità negli strumenti di build. Il passaggio ad Angular 22 ha portato l’audit npm a zero segnalazioni.
- La migrazione di base registra la revisione SQLite. Lo schema delle attività appartiene alla Fase 1A.
- L’app usa `Europe/Rome` di default e accetta solo la modalità `mock`. Tutti i test hanno usato dati sintetici. Nessuna richiesta a servizi aziendali o a provider AI e nessuna credenziale richiesta.
- L’installazione ha usato registri pubblici. La rete predefinita di build di Docker non risolveva `files.pythonhosted.org` in questo ambiente. La build è riuscita con l’override `build.network: host` descritto nel README, limitato alla fase di build. I test che richiedono processi o socket locali sono stati verificati con i relativi permessi di esecuzione.

## Verifiche eseguite

| Comando o procedura | Esito osservato |
|---|---|
| `uv sync` e `uv sync --locked --offline` | Lockfile generato, 31 pacchetti installati e verifica del lockfile riuscita. |
| `ruff check .`, `ruff format --check .`, `pytest -q` in `backend/` | Ruff verde, 12 file secondo il formatter e 7 test superati. I test coprono configurazione invalida, controllo dell’host, salute con e senza migrazione e downgrade seguito da upgrade sul database temporaneo. |
| `alembic upgrade head` e `alembic current` | Revisione `0001 (head)` su SQLite temporaneo e nel container. |
| `npm ci --offline --no-audit --no-fund`, `npm run lint`, `npm test`, `npm run build` in `frontend/` | Installazione da lockfile riuscita, lint e formato verdi, 2 test Vitest superati e build di produzione riuscita. |
| `npm install --no-fund` con il lockfile Angular 22 | Audit npm con zero segnalazioni. |
| Avvio nativo con Uvicorn e `ng serve` | `/health` disponibile direttamente su `127.0.0.1:8000` e attraverso il proxy Angular su `127.0.0.1:4200`, con risposta `{"status":"ok"}`. |
| `docker compose config --quiet` e `docker compose up --build --wait --wait-timeout 60` con override di build | Configurazione valida e avvio riuscito. `/health` su `127.0.0.1:8080` ha restituito HTTP 200 con `{"status":"ok"}`. Container e volume sintetico di prova rimossi dopo il controllo. |
| Chrome headless, su avvio nativo e Compose | Navigazione nelle cinque viste, ricarica diretta su `/inbox`, layout a 1440 e 390 px, nessun errore JavaScript e nessuna richiesta HTTP verso altre origini osservata. |
| `git status --short`, controllo whitespace e regole di esclusione | Solo sorgenti, lockfile, configurazione e documentazione previsti. Database, ambiente, dipendenze installate e risultati di build sono esclusi. |

### Approvazione

Il titolare ha approvato la Fase 0 e autorizzato la Fase 1A.
