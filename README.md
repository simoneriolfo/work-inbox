# Work Inbox

Work Inbox è un’applicazione locale per organizzare richieste di lavoro e attività personali. La Fase 1A comprende il registro delle attività, i progetti, le etichette, la dashboard e la vista In attesa. Il registro parte vuoto. Le attività e le note inserite a mano vengono salvate in SQLite e le integrazioni esterne sono disattivate.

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

Aprire [Work Inbox](http://127.0.0.1:4200). In sviluppo Angular inoltra `/health` e `/api/` a FastAPI sulla porta 8000. Per arrestare l’app, usare Ctrl+C nei due terminali. SQLite rimane sul disco. Dalla Fase 0, eseguire `uv run --locked alembic upgrade head` per applicare la revisione `0002` al database esistente.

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

Dopo la migrazione `0002`, le richieste restituiscono HTTP 200 con `{"status":"ok"}`. Un database indisponibile o con una revisione precedente produce HTTP 503. Per confrontare lo schema SQLite con i modelli, eseguire `uv run --locked alembic check` dalla directory `backend` dopo la migrazione.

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

Le attività senza progetto compaiono come **Da classificare**. Archiviare un progetto conserva le sue attività e lo rende indisponibile per nuove assegnazioni. La rimozione di un’attività è logica e conserva la cronologia nel database. L’import manuale crea direttamente l’attività e conserva il testo come nota. Inbox e classificazione sono previste nella Fase 1B.

Le scritture via API richiedono l’header `X-Work-Inbox: 1`. Se presente, l’origine deve coincidere con quella della richiesta. Per aggiornare un’attività, passare la sua `version` corrente. In caso di conflitto HTTP 409, ricaricare il dettaglio prima di riprovare.
