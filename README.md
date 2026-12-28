# Work Inbox v1.0.0

Work Inbox è un’applicazione locale per organizzare richieste di lavoro e attività personali. Il registro comprende attività, progetti, etichette, dashboard e vista In attesa. La Fase 1B aggiunge l’Inbox con esempi sintetici, classificazione simulata e revisione delle proposte. Il database SQLite parte vuoto. L’importazione IMAP reale si avvia esplicitamente dal terminale.

Le modifiche di rilascio sono nel [CHANGELOG.md](CHANGELOG.md). Gli esiti delle verifiche sono in [STATUS.md](STATUS.md). I riferimenti di progetto sono [requisiti](REQUISITI.md), [architettura](ARCHITETTURA.md), [piano di sviluppo](PIANO_SVILUPPO_CODEX.md) e [istruzioni di sviluppo](AGENTS.md).

## Avvio locale

Usare Python 3.12, uv, Node.js 22.22.3 o una versione successiva della serie 22, e npm 10. Questa combinazione supporta Angular 22 e TypeScript 6.0 secondo la [matrice di compatibilità Angular](https://angular.dev/reference/versions). I lockfile sono `backend/uv.lock` e `frontend/package-lock.json`.

I default bastano per avviare entrambi i servizi. Per personalizzarli, dalla radice copiare `.env.example` in `.env` se il file non esiste già. `WORK_INBOX_TIMEZONE` accetta fusi orari IANA, con `Europe/Rome` come valore iniziale. `WORK_INBOX_CONNECTOR_MODE` accetta `mock`. `WORK_INBOX_DATABASE_PATH` indica il file SQLite, con percorso relativo alla directory da cui si avvia il backend. Il percorso predefinito è `backend/data/work-inbox.sqlite3` seguendo i comandi sotto.

Primo terminale, dalla radice del progetto.

```bash
cd backend
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Secondo terminale, dalla radice del progetto.

```bash
cd frontend
npm ci
npm start
```

Aprire [Work Inbox](http://127.0.0.1:4200). In sviluppo Angular inoltra `/health` e `/api/` a FastAPI sulla porta 8000. Per arrestare l’app, usare Ctrl+C nei due terminali. SQLite rimane sul disco. Per aggiornare un’installazione precedente, fermare l’app, eseguire `uv run --locked alembic upgrade head` e riavviare. La revisione `0009` aggiunge la durata effettiva delle attività. Il campo resta vuoto sulle attività già presenti.

## Avvio con Docker Compose

Usare Docker Engine con il plugin Compose v2 e accesso al daemon. Dalla radice del progetto, eseguire questi comandi.

```bash
docker compose config --quiet
docker compose up --build --wait
curl --fail-with-body --include http://127.0.0.1:8080/health
```

Aprire [Work Inbox in Compose](http://127.0.0.1:8080). Nginx pubblica la shell su loopback e inoltra `/health` e `/api/` al backend nella rete privata di Compose. Il backend applica la migrazione all’avvio e salva SQLite nel volume `sqlite-data`. Arrestare dalla radice con `docker compose down`, che conserva il volume.

Se il resolver della rete di build di Docker non risolve il registro dei pacchetti, su Linux è possibile usare questo override per la sola build. I container in esecuzione mantengono la configurazione di rete definita in `compose.yaml`.

```bash
work_inbox_override=$(mktemp /tmp/work-inbox-build.XXXXXX.yaml)
cat > "$work_inbox_override" <<'YAML'
services:
  backend:
    build:
      network: host
  frontend:
    build:
      network: host
YAML
docker compose -f compose.yaml -f "$work_inbox_override" up --build --wait
```

## Verifiche

Dalla radice, eseguire i controlli in due sottoshell.

```bash
(cd backend && uv sync --locked && uv run --locked ruff check . && uv run --locked ruff format --check . && uv run --locked pytest)
(cd frontend && npm ci && npm run lint && npm test && npm run build)
```

Con l’avvio locale, verificare sia l’API diretta sia il proxy. Con Compose usare la porta 8080.

```bash
curl --fail-with-body --include http://127.0.0.1:8000/health
curl --fail-with-body --include http://127.0.0.1:4200/health
```

Dopo la migrazione `0009`, le richieste restituiscono HTTP 200 con `{"status":"ok"}`. Un database indisponibile o con una revisione precedente produce HTTP 503. Per confrontare lo schema SQLite con i modelli, eseguire `uv run --locked alembic check` dalla directory `backend` dopo la migrazione.

## Flusso manuale e prova di accettazione

Per provare il flusso su un database separato, nel terminale del backend impostare la variabile prima di eseguire migrazione e avvio. In Compose, a stack principale fermo, si può usare un nome di progetto separato con `docker compose -p work-inbox-prova up --build --wait` e `docker compose -p work-inbox-prova down`.

```bash
export WORK_INBOX_DATABASE_PATH="$(mktemp -d /tmp/work-inbox-prova.XXXXXX)/synthetic.sqlite3"
```

1. In **Progetti**, creare «Atlante sintetico» e l’etichetta «Collaudo».
2. In **Attività**, usare **Nuova attività** per l’inserimento rapido o **Importa nota** per salvare titolo e testo espliciti. Per la prova importare «Controllo mappa di prova» con un testo inventato e assegnarla al progetto.
3. In **Modifica**, aggiungere un’etichetta, una scadenza con precisione **Giorno** e una pianificazione con **Data e ora**. L’app conserva le date senza orario e converte gli istanti in UTC, mostrandoli nel fuso configurato.
4. Usare **Avvia**, poi **Metti in attesa** e inserire un motivo. Nella lista **Attività**, provare i filtri per titolo, stato, progetto, priorità, etichetta o scadenza. Aprire poi **In attesa**, che applica già il filtro di stato e ordina inizialmente per ricontatto.
5. Dal dettaglio, usare **Completa**, poi **Riapri**, e aggiungere una nota di avanzamento. Riavviare il backend con lo stesso database e riaprire l’attività per verificare stato, date e cronologia. Ripetere la navigazione a circa 390 px di larghezza.
6. Per verificare una dipendenza, creare una seconda attività e selezionare la prima in **Dipende da**. La seconda può essere avviata o completata quando il prerequisito è completato.

Le attività senza progetto compaiono come **Da classificare**. Archiviare un progetto conserva le sue attività e lo rende indisponibile per nuove assegnazioni. La rimozione di un’attività è logica e conserva la cronologia nel database. L’import manuale crea direttamente l’attività e conserva il testo come nota.

Le scritture via API richiedono l’header `X-Work-Inbox: 1`. Se presente, l’origine deve coincidere con quella della richiesta. Per aggiornare un’attività, passare la sua `version` corrente. In caso di conflitto HTTP 409, ricaricare il dettaglio prima di riprovare.

## Provare l’Inbox con dati sintetici

Per una prova separata usare il database temporaneo illustrato sopra. Nel browser, aprire **Inbox**.

1. Premere **Carica esempi**. Quattro fonti hanno come risultato quattro proposte, due delle quali provengono dalla stessa nota. L’email informativa compare nelle acquisizioni senza generare proposte.
2. Premere di nuovo **Carica esempi**. La coda conserva quattro proposte e segnala quattro acquisizioni già presenti.
3. Controllare i **Possibili collegamenti** tra l’email sul raster e l’issue sintetica. Sull’email scegliere **Rivedi e accetta**, correggere il titolo e premere **Crea attività**. La priorità e la scadenza salvate sono quelle del modulo di conferma. La data suggerita è visibile nella proposta.
4. Sull’issue scegliere **Associa**, selezionare l’attività appena creata e confermare. L’attività mostra entrambe le fonti e il registro contiene una sola attività per il raster. La vista **Associate** consente di annullare il collegamento.
5. Con **Ignora** spostare una proposta in **Ignorate**. Con **Carica revisione** importare l’aggiornamento dell’email. In **Fonte e cronologia** consultare l’audit. Una revisione successiva sostituisce le proposte precedenti ancora da rivedere e lascia visibili le decisioni già prese.
6. Controllare le due proposte della nota sintetica. «Entro domani» è ancorato alla data della fonte nel fuso dell’app. «Entro venerdì» resta da chiarire.

La corrispondenza usa riferimenti esatti e confronto locale tra termini normalizzati, con un piccolo dizionario di equivalenze. I suggerimenti lasciano all’utente la scelta di creare o associare. Gli errori del classificatore producono una proposta per la revisione manuale. **Ritenta classificazione** richiede esplicitamente un nuovo tentativo sulle revisioni idonee.

### Classificatore locale opzionale

La modalità predefinita è `mock`. L’adattatore Ollama è facoltativo e usa soltanto `127.0.0.1` in avvio nativo. Per provarlo con gli stessi esempi sintetici, avviare un’istanza Ollama autorizzata con le funzioni cloud disattivate (`OLLAMA_NO_CLOUD=1`) e un modello già presente in locale. Poi impostare queste variabili nel terminale del backend prima di avviarlo. [Configurazione Ollama in modalità locale](https://docs.ollama.com/faq)

```bash
export WORK_INBOX_CLASSIFIER_PROVIDER=ollama
export WORK_INBOX_OLLAMA_MODEL=modello_locale:tag
export WORK_INBOX_OLLAMA_PORT=11434
```

Sostituire `modello_locale:tag` con il nome esatto del modello installato. **Verifica disponibilità** consulta l’elenco locale dei modelli senza inviare testo da classificare. Il caricamento degli esempi invia solo il testo sintetico all’istanza scelta. Se Ollama o il modello non sono disponibili, l’Inbox segnala l’errore e permette la revisione manuale. Compose usa il classificatore simulato. Nessun fallback remoto è configurato.

## Provare IMAP con la casella sintetica

Dopo la migrazione, aprire **Impostazioni → Sorgente IMAP**. La simulazione parte disattivata ed è indipendente dai pulsanti degli esempi in Inbox.

1. Premere **Attiva simulazione** e poi **Sincronizza**. Su un database di prova appena creato, il pannello indica due nuove fonti e due proposte. Una terza intestazione, fuori finestra, è esclusa.
2. Aprire **Inbox**, selezionare **Email** e verificare le due proposte. Le attività vengono create solo dopo conferma umana.
3. Sincronizzare di nuovo. Il cursore avanza solo dopo aver salvato fonti e proposte, quindi la nuova sincronizzazione mostra zero nuove fonti. **Disattiva simulazione** conserva il cursore.
4. In caso di errore il pannello indica l’ultimo tentativo e quando si può riprovare. L’attesa parte da cinque secondi e raddoppia fino a cinque minuti. L’ultimo successo e il cursore precedente restano disponibili.

La lettura è limitata a `INBOX`, agli ultimi sette giorni e a un massimo di 100 intestazioni per esecuzione. Il cursore usa `UIDVALIDITY` e UID. Se cambia la validità, la scansione riparte da una finestra di sette giorni; i riferimenti di vecchia e nuova generazione restano distinti.

### Diagnostica reale facoltativa

Solo dopo autorizzazione esplicita per server, account e INBOX, il titolare può eseguire dal proprio terminale un dry-run. Il comando usa IMAP su TLS con verifica del certificato e del nome host. Richiede conferma interattiva e legge account e password senza mostrarli. Mostra soltanto esito e conteggio; non scrive nel database e non invoca il classificatore. Il pannello permette di lanciare la simulazione e mostra lo stato dell’importazione reale in sola lettura.

```bash
cd backend
uv run --locked python -m app.imap.dry_run --approved --host imap.example.invalid
```

Sostituire il server di esempio con quello autorizzato. L’adattatore usa `EXAMINE`, `UID SEARCH` e `UID FETCH` con `BODY.PEEK` sulla sola intestazione dell’oggetto. Non carica corpi, HTML o allegati. [Protocollo IMAP](https://www.rfc-editor.org/rfc/rfc9051.html) · [Client Python](https://docs.python.org/3.12/library/imaplib.html)

## Dashboard Oggi e briefing

Apri **Dashboard** per vedere la situazione attuale. Il briefing usa solo SQLite e mostra priorità, scadenze, attività in attesa con eventuali blocchi, nuove fonti, proposte e freschezza della sorgente IMAP simulata. Un errore di sincronizzazione è visibile separatamente dai conteggi delle novità.

In **Impostazioni → Pianificazione e conservazione**, puoi attivare lo scheduler e personalizzare gli orari. Parte disattivato. Gli orari iniziali sono 09:00 e 18:00 dal lunedì al venerdì nel fuso dell’app. Mentre il backend è acceso, controlla le scadenze ogni 30 secondi e salva una sola bozza per data e fascia. Se il backend riparte nello stesso giorno, recupera le fasce già trascorse usando lo stato disponibile al momento del recupero. Il briefing attuale e le bozze salvate sono selezionabili nella dashboard.

La sincronizzazione IMAP automatica richiede sia un intervallo valorizzato sia la sorgente simulata attiva. Le esecuzioni rispettano il cursore e l’attesa dopo i fallimenti. L’app resta utilizzabile in modalità manuale e simulata. L’IMAP aziendale si avvia solo dal terminale.

## Backup, ripristino ed export

Dalla directory `backend`, con il database aggiornato alla revisione `0009`:

```bash
uv run --locked python -m app.services.storage preview
uv run --locked python -m app.services.storage backup
uv run --locked python -m app.services.storage export json backups/attivita.json
uv run --locked python -m app.services.storage export csv backups/attivita.csv
```

L’anteprima mostra conteggio e campi. L’export comprende solo ID, titolo, stato, priorità, scadenza e progetto delle attività visibili. Il backup è una copia consistente dell’intero database. Il comando usa l’API di backup SQLite e verifica integrità e chiavi esterne. [API di backup Python](https://docs.python.org/it/3.12/library/sqlite3.html#sqlite3.Connection.backup) · [Controlli SQLite](https://www.sqlite.org/pragma.html)

Conserva backup ed export in una directory privata e fuori da Git. I backup possono contenere tutta la cronologia e anche i titoli esportati possono essere sensibili. I file sono creati con permessi `0600` e la destinazione deve essere nuova. Per provare un ripristino su una copia, sostituisci il nome di esempio con il percorso restituito da `backup`.

```bash
uv run --locked python -m app.services.storage restore backups/work-inbox-ESEMPIO.sqlite3 backups/ripristino-prova.sqlite3
```

Per aprire la copia, avvia un’istanza locale puntando `WORK_INBOX_DATABASE_PATH` al file ripristinato. Il comando rifiuta destinazioni esistenti. Per ripristinare una revisione precedente riconosciuta usa la procedura di recupero qui sotto.

La conservazione delle bozze e quella dei backup sono configurabili separatamente in **Impostazioni**. Lascia vuoto per conservarli senza scadenza. Le bozze scadute sono rimosse dal controllo periodico. Per i backup, `uv run --locked python -m app.services.storage prune` mostra il conteggio dei file scaduti e `prune --apply` li rimuove dalla directory di backup. La conservazione automatica della Fase 1D riguarda le bozze, mentre attività e fonti restano nel registro.

## Checklist di rilascio locale MVP

- [ ] Applicare la migrazione e verificare `/health`.
- [ ] Creare una nota o caricare gli esempi sintetici, confermare una proposta e verificare le transizioni in Attività e nel briefing.
- [ ] Attivare lo scheduler solo se desiderato, controllare le bozze e verificare che al riavvio non si duplichino.
- [ ] Creare un backup, ripristinarlo su un file nuovo e verificare che task, fonti e decisioni siano presenti.
- [ ] Conservare le copie in una directory privata e verificare i limiti di conservazione prima di rimuovere file.

## Importare gli oggetti della casella aziendale

Il perimetro approvato è **INBOX**, **gli ultimi sette giorni** e **solo oggetto e data di ricezione**. Il comando esamina tutti i risultati della finestra, in blocchi da 100 UID. Ogni blocco salva cursore, fonti e proposte nella stessa transazione. Una seconda esecuzione riprende dal cursore. Un cambio di UIDVALIDITY riesamina la finestra con chiavi di origine distinte.

Ferma il backend prima della migrazione. Da `backend/`, aggiornalo e, dopo il test diagnostico facoltativo, avvia l’importazione.

```bash
uv run --locked alembic upgrade head
read -r -p "Server DNS IMAP approvato: " work_inbox_imap_host
uv run --locked python -m app.imap.dry_run --approved --host "$work_inbox_imap_host"
uv run --locked python -m app.imap.import_real --approved --host "$work_inbox_imap_host"
```

Per l’importazione digita `IMPORTA` al prompt, poi inserisci account e password nel terminale. Le credenziali non sono salvate e l’account è rappresentato in SQLite da un identificatore derivato. Il comando non stampa oggetti o date. Non acquisisce corpi, indirizzi o allegati e non usa Ollama o servizi remoti per la classificazione.

Riavviando l’app, verifica **Impostazioni → Email aziendale** e apri **Inbox → Email**. Le proposte importate sono etichettate **Email aziendale** e richiedono revisione. Il pannello non può avviare connessioni reali e lo scheduler continua a gestire solo le fonti simulate. Tratta database e backup come dati aziendali e conservali in uno spazio privato.

## GitHub in sola lettura

Dopo la migrazione, da **Impostazioni → GitHub in sola lettura** usa **Sincronizza GitHub sintetico**. Sul database di prova, il simulatore acquisisce un’issue e una pull request in due pagine. Ripetendo il comando ottieni zero nuove proposte. **Simula chiusura issue** crea un suggerimento di aggiornamento. **Simula accesso negato** mostra l’errore senza avanzare il cursore. Nell’Inbox GitHub puoi associare la fonte a un’attività. Una chiusura esterna richiede una decisione sulla relativa attività locale.

Per verificare la deduplicazione tra fonti, carica anche gli esempi sintetici nell’Inbox. L’email sul raster e l’issue del simulatore si suggeriscono a vicenda per somiglianza. Un riferimento esplicito, come `owner/repo#123` nell’oggetto della mail, consente anche il confronto esatto.

### Accesso reale facoltativo

La prova reale è riservata al titolare, dopo aver individuato un repository autorizzato. Dalla directory `backend/`, indica un solo repository per esecuzione. Usa un token fine-grained a breve scadenza, limitato a quel repository con **Issues** e **Pull requests** in sola lettura. Il terminale chiede il token senza mostrarlo e l’app non lo salva. Il connettore ChatGPT è indipendente da quello dell’app. [API Issues e permessi](https://docs.github.com/en/rest/issues/issues#list-repository-issues)

```bash
uv run --locked python -m app.github.import_readonly --approved --repo OWNER/REPO --dry-run
```

Sostituisci `OWNER/REPO` con il repository approvato. Il dry-run mostra solo il conteggio e lascia intatto SQLite. Se l’esito è positivo e l’importazione di quel repository è autorizzata, puoi ripetere il comando senza `--dry-run`. Il criterio predefinito è il repository selezionato. Per restringerlo usa `--criterion assigned --login LOGIN` oppure `--criterion mentioned --login LOGIN`.

La prima acquisizione considera gli elementi aggiornati negli ultimi sette giorni. Le successive rileggono cinque minuti di sovrapposizione, sempre entro sette giorni. Il connettore usa solo GET verso `api.github.com`, mostra i link nativi validati e si ferma in caso di accesso negato o quota. Dopo un errore il cursore resta all’ultimo successo e le revisioni già salvate sono riutilizzate. Legge i commenti recenti della conversazione associata agli elementi selezionati, escluse le discussioni inline di revisione. Conserva solo riferimenti ed estratti limitati. [Paginazione REST](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api) · [Commenti di issue e pull request](https://docs.github.com/en/rest/issues/comments)

## Microsoft Teams in sola lettura

Usa un database di prova come descritto nel flusso di accettazione, migra con `uv run --locked alembic upgrade head` e apri **Impostazioni → Microsoft Teams in sola lettura**.

1. Seleziona **Canale sintetico** e premi **Sincronizza Teams sintetico**. Sul database vuoto il risultato è di quattro messaggi recenti e due proposte, una dal messaggio iniziale e una dalla risposta. Il messaggio di otto giorni fa, le citazioni e la conversazione informativa non generano proposte.
2. Apri **Inbox Teams** per vedere i riferimenti al thread e le proposte correlate. Ripeti la sincronizzazione e verifica zero nuove proposte. **Simula modifica** produce una nuova revisione che sostituisce la proposta precedente se era ancora da rivedere.
3. Prova **Chat sintetica** per verificare il cursore separato. **Simula accesso negato** mostra l’errore e conserva l’ultimo successo. **Simula quota raggiunta** indica da quando puoi riprovare. **Inserisci una nota manuale** apre l’inserimento locale.

La simulazione acquisisce solo messaggi e risposte creati negli ultimi sette giorni. Il cursore per ambito considera le modifiche con cinque minuti di sovrapposizione, sempre entro la finestra. Le proposte richiedono revisione. I riferimenti dei thread sintetici sono locali.

Il collegamento reale è segnato come non disponibile. La Fase 3 non usa credenziali, rete Microsoft, allegati o chiamate di scrittura. Prima di attivare un accesso reale occorre verificare registrazione e consenso nel tenant, ambiti autorizzati e rispetto della finestra anche lato lettura. Microsoft Graph indica `Chat.Read` per le chat e `ChannelMessage.Read.All` per i canali con permessi delegati. Per le chat consente un filtro temporale su `lastModifiedDateTime`, mentre l’elenco dei messaggi dei canali non offre un filtro per data. [Documentazione Graph per le chat](https://learn.microsoft.com/en-us/graph/api/chat-list-messages?view=graph-rest-1.0), [documentazione Graph per i canali](https://learn.microsoft.com/en-us/graph/api/channel-list-messages?view=graph-rest-1.0).

## Settimana, priorità e ricontatti

Per provare la Fase 4, avvia l’app con un database di prova separato e applica la migrazione `0009`.

1. In **Attività**, crea un’attività sintetica con scadenza oggi e priorità P0. Nel dettaglio imposta la stima e lascia il giorno pianificato vuoto. In **Settimana**, verifica il motivo della priorità e scegli **Pianifica** su un blocco suggerito. Riapri l’attività per verificare che la data sia stata salvata.
2. Crea un’attività in attesa, registra il motivo, il referente nel campo **In attesa di** e il ricontatto per oggi. In **Dashboard Oggi → Ricontatti da fare** deve apparire una sola volta, anche dopo più aggiornamenti. Posticipa il ricontatto o riprendi l’attività per farlo uscire dai promemoria.
3. Completa un’attività pianificata con una durata effettiva diversa dalla stima. Il riepilogo mostra il carico per giorno e per settimana, gli eventi del registro, i conteggi per progetto e la copertura parziale delle fonti. Le attività completate senza durata sono conteggiate a parte.
4. Filtra **Settimana** per progetto oppure apri **Filtra le attività del giorno**. In **Attività** puoi cercare anche per referente, richiedente o riferimento alla fonte.

I periodi vanno da lunedì a domenica nel fuso dell’app. I conteggi usano le attività e la cronologia in SQLite. Una riapertura può far comparire la stessa attività tra le completate della settimana e tra le ancora aperte. Le bloccate sono le attività esplicitamente **In attesa** e rientrano tra le aperte. Il carico stimato segue il giorno pianificato. Il tempo effettivo è inserito a mano e attribuito all’ultimo completamento della settimana per attività. Titolo, progetto e durate riflettono i valori correnti del registro anche consultando una settimana precedente.

I suggerimenti propongono giorno e durata dal lunedì al venerdì, tenendo conto del carico stimato di tutti i progetti. La capacità iniziale è 480 minuti al giorno ed è regolabile nella vista. La conferma salva una data locale dell’attività. Il promemoria per una data senza ora appare dal giorno indicato, mentre quello con ora appare quando l’orario è raggiunto. I promemoria sono visibili nella dashboard locale.

## Aggiornamento e recupero

Ferma il backend prima di aggiornare SQLite. Da `backend/`, identifica il database in uso e mantieni lo stesso percorso in tutti i comandi. Se l’app usa già un file esistente, verifica che sia personale e che i permessi di file e directory siano privati. I file SQLite creati da Work Inbox hanno permessi `0600`. La migrazione crea la directory di destinazione con permessi `0700` se manca.

Se esiste un database, crea una copia verificata prima di aggiornarlo. `--previous-schema` accetta anche le revisioni precedenti riconosciute dalle migrazioni locali.

```bash
uv run --locked python -m app.services.storage backup --previous-schema
uv run --locked alembic upgrade head
uv run --locked alembic current
```

Se la migrazione fallisce, conserva il file originale e ripristina il backup in un file nuovo. Sostituisci il nome di esempio con il percorso restituito dal comando di backup.

```bash
uv run --locked python -m app.services.storage restore --previous-schema backups/work-inbox-ESEMPIO.sqlite3 backups/recupero.sqlite3
export WORK_INBOX_DATABASE_PATH="$PWD/backups/recupero.sqlite3"
uv run --locked alembic upgrade head
uv run --locked alembic check
```

Avvia il backend sulla copia e verifica `/health`, attività e fonti. Puoi mantenere la copia come database operativo impostando lo stesso percorso agli avvii successivi. La copia contiene i dati del registro, quindi va conservata come il database originale.

## Prima prova operativa

Usa un database dedicato per tenere separati i dati operativi dalla prova sintetica. Nei terminali che eseguono il backend o un import, parti da `backend/` e imposta lo stesso percorso. Dopo la migrazione, avvia entrambi i servizi come nella sezione [Avvio locale](#avvio-locale). Se il backend è già avviato con questo percorso, per l’import basta esportare la stessa variabile nel terminale.

```bash
umask 077
export WORK_INBOX_DATABASE_PATH="$PWD/data/operativo.sqlite3"
uv run --locked alembic upgrade head
```

- **Email aziendale**. Esegui il [diagnostico IMAP e poi l’importazione](#importare-gli-oggetti-della-casella-aziendale) dal terminale. La lettura è limitata a INBOX, agli ultimi sette giorni e a oggetto e data di ricezione, senza tetto complessivo di messaggi. Esamina le proposte in **Inbox → Email**.
- **GitHub**. Esegui il [dry-run GitHub](#accesso-reale-facoltativo) su un repository autorizzato. Se riesce, ripeti il comando senza `--dry-run` e apri **Inbox → GitHub**. Per contenere la prima importazione puoi usare il criterio `assigned` o `mentioned` con il tuo login.
- **Microsoft Teams**. La versione 1.0.0 riporta **Collegamento reale non disponibile**. Per il primo collegamento servono una app Microsoft Graph consentita nel tenant e una chat o un canale esplicitamente autorizzati. Per una singola chat Graph documenta il filtro sulle modifiche negli ultimi sette giorni e il permesso delegato `Chat.Read`. Per un canale va verificato un endpoint approvato che rispetti anche il limite di lettura. Nel frattempo è disponibile **Inserisci una nota manuale**. [Permessi e filtri Graph per le chat](https://learn.microsoft.com/en-us/graph/api/chat-list-messages?view=graph-rest-1.0) · [Permessi e filtri Graph per i canali](https://learn.microsoft.com/en-us/graph/api/channel-list-messages?view=graph-rest-1.0)

Inserisci password e token solo quando il terminale li chiede. Dopo un import, verifica lo stato in **Impostazioni**, rivedi e conferma le proposte nell’**Inbox**, quindi apri **Settimana** per pianificare le attività confermate. IMAP e GitHub non richiedono che il frontend sia avviato durante l’importazione.
