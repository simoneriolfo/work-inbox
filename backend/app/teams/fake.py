from datetime import timedelta

from app.teams.adapter import GRAPH, Scope

SCOPES = {
    "channel": Scope(
        "Canale sintetico", "channel", "19:demo-channel@thread.tacv2", "demo-team"
    ),
    "chat": Scope("Chat sintetica", "chat", "19:demo-chat@thread.v2"),
}


class FakeGraph:
    def __init__(self, scope, seed, edited, scenario):
        self.scope = scope
        self.seed = seed
        self.edited = edited
        self.scenario = scenario

    def get(self, path, params):
        if self.scenario == "access":
            return 403, {}, None
        if self.scenario == "quota":
            return 429, {"retry-after": "5"}, None

        def row(ident, text, *, reply=None, age=0, update=None):
            date = self.seed - timedelta(seconds=30, days=age)
            return {
                "id": str(ident),
                "replyToId": str(reply) if reply is not None else None,
                "createdDateTime": date.isoformat(),
                "lastModifiedDateTime": (update or date).isoformat(),
                "body": {"contentType": "html", "content": text},
            }

        endpoint = self.scope.path
        if path == endpoint:
            if self.scope.kind == "chat":
                rows = [
                    row(100, "<p>Richiesta: Controllare il grafico di prova</p>"),
                    row(120, "Solo una nota informativa"),
                ]
                return 200, {}, {"value": rows}
            text = (
                "Richiesta: Verificare anche la legenda aggiornata"
                if self.edited
                else "Richiesta: Verificare la legenda sintetica"
            )
            root = row(100, f"<p>{text}</p>", update=self.edited)
            if params.get("$skiptoken") == "demo-2":
                return 200, {}, {"value": [root, row(300, "Richiesta: Esclusa", age=8)]}
            return (
                200,
                {},
                {
                    "value": [root, row(200, "<p>Grazie per la nota.</p>")],
                    "@odata.nextLink": f"https://{GRAPH}{endpoint}?%24skiptoken=demo-2",
                },
            )
        if path == f"{endpoint}/100/replies":
            return (
                200,
                {},
                {
                    "value": [
                        row(
                            101,
                            "<p>Richiesta: Controllare i colori di prova</p>",
                            reply=100,
                        ),
                        row(
                            102,
                            "<blockquote>Richiesta: Testo citato</blockquote>Ricevuto",
                            reply=100,
                        ),
                    ]
                },
            )
        assert path in {f"{endpoint}/200/replies", f"{endpoint}/300/replies"}
        return 200, {}, {"value": []}
