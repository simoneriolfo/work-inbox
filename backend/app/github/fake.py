from datetime import timedelta

from app.github.adapter import API_HOST, Scope

DEMO_REPO = "work-inbox-fixture/atlas"


class FakeReader:
    def __init__(self, seed, closed_at, scenario):
        self.now = seed
        self.closed_at = closed_at
        self.scenario = scenario

    def get(self, path, params):
        if self.scenario == "access":
            return 403, {}, None
        if self.scenario == "quota":
            return 429, {"retry-after": "5"}, None
        scope = Scope(DEMO_REPO)
        endpoint = f"/repos/{scope.repository}/issues"
        if path.endswith("/comments"):
            return (
                200,
                {},
                [
                    {
                        "id": 9,
                        "updated_at": (self.now - timedelta(seconds=30)).isoformat(),
                        "body": "Nota sintetica per @collaudatore",
                    }
                ],
            )
        assert path == endpoint
        number = params["page"]
        assert number in (1, 2)
        pull = number == 2
        closed = self.closed_at is not None and not pull
        updated = self.closed_at if closed else self.now - timedelta(seconds=30)
        suffix = "pull/124" if pull else "issues/123"
        issue = {
            "number": 123 if not pull else 124,
            "title": "Verificare il raster della cartografia di prova"
            if not pull
            else "Aggiornare la legenda",
            "state": "closed" if closed else "open",
            "body": "Esempio per @collaudatore. Richiesta sintetica.",
            "updated_at": updated.isoformat(),
            "assignees": [{"login": "collaudatore"}] if not pull else [],
            "html_url": f"https://github.com/{scope.repository}/{suffix}",
        }
        if pull:
            issue["pull_request"] = {}
        headers = (
            {"link": f'<https://{API_HOST}{endpoint}?page=2>; rel="next"'}
            if number == 1
            else {}
        )
        return 200, headers, [issue]
