# Work Inbox

Work Inbox è un’applicazione locale per organizzare richieste di lavoro e attività personali. Il registro comprende attività, progetti, etichette, dashboard e vista In attesa. La Fase 1B aggiunge l’Inbox con esempi sintetici, classificazione simulata e revisione delle proposte. Il database SQLite parte vuoto e le integrazioni reali sono disattivate.

Gli esiti delle verifiche sono in [STATUS.md](STATUS.md). I riferimenti di progetto sono [requisiti](REQUISITI.md), [architettura](ARCHITETTURA.md), [piano di sviluppo](PIANO_SVILUPPO_CODEX.md) e [istruzioni di sviluppo](AGENTS.md).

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

Aprire [Work Inbox](http://127.0.0.1:4200). In sviluppo Angular inoltra `/health` e `/api/` a FastAPI sulla porta 8000. Per arrestare l’app, usare Ctrl+C nei due terminali. SQLite rimane sul disco. Per aggiornare un’installazione precedente, fermare l’app, eseguire `uv run --locked alembic upgrade head` e riavviare. La revisione `0004` aggiunge lo stato IMAP simulato e conserva la coda e il registro esistenti.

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

Dopo la migrazione `0004`, le richieste restituiscono HTTP 200 con `{"status":"ok"}`. Un database indisponibile o con una revisione precedente produce HTTP 503. Per confrontare lo schema SQLite con i modelli, eseguire `uv run --locked alembic check` dalla directory `backend` dopo la migrazione.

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
2. Aprire **Inbox**, selezionare **Email sintetica** e verificare le due proposte. Le attività vengono create solo dopo conferma umana.
3. Sincronizzare di nuovo. Il cursore avanza solo dopo aver salvato fonti e proposte, quindi la nuova sincronizzazione mostra zero nuove fonti. **Disattiva simulazione** conserva il cursore.
4. In caso di errore il pannello indica l’ultimo tentativo e quando si può riprovare. L’attesa parte da cinque secondi e raddoppia fino a cinque minuti. L’ultimo successo e il cursore precedente restano disponibili.

La lettura è limitata a `INBOX`, agli ultimi sette giorni e a un massimo di 100 intestazioni per esecuzione. Il cursore usa `UIDVALIDITY` e UID. Se cambia la validità, la scansione riparte da una finestra di sette giorni; i riferimenti di vecchia e nuova generazione restano distinti.

### Diagnostica reale facoltativa

Solo dopo autorizzazione esplicita per server, account e INBOX, il titolare può eseguire dal proprio terminale un dry-run. Il comando usa IMAP su TLS con verifica del certificato e del nome host. Richiede conferma interattiva e legge account e password senza mostrarli. Mostra soltanto esito e conteggio; non scrive nel database e non invoca il classificatore. Il pannello dell’app resta riservato alla simulazione.

```bash
cd backend
uv run --locked python -m app.imap.dry_run --approved --host imap.example.invalid --limit 10
```

Sostituire il server di esempio con quello autorizzato. L’adattatore usa `EXAMINE`, `UID SEARCH` e `UID FETCH` con `BODY.PEEK` sulla sola intestazione dell’oggetto. Non carica corpi, HTML o allegati. [Protocollo IMAP](https://www.rfc-editor.org/rfc/rfc9051.html) · [Client Python](https://docs.python.org/3.12/library/imaplib.html)
