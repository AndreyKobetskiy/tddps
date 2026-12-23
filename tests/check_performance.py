"""Run each provisioned performance query through Grafana's PostgreSQL datasource."""
import base64
import json
import os
from urllib.request import Request, urlopen


def api(path, data=None):
    port = int(os.getenv("TDDPS_GRAFANA_PORT", "3000"))
    auth = base64.b64encode(("admin:" + os.getenv("GRAFANA_PASSWORD", "admin")).encode()).decode()
    headers = {"Authorization": "Basic " + auth, "Content-Type": "application/json"}
    body = json.dumps(data).encode() if data else None
    with urlopen(Request(f"http://127.0.0.1:{port}/api/" + path, body, headers), timeout=30) as response:
        return json.load(response)


def main():
    dashboard = api("dashboards/uid/tddps-performance")["dashboard"]
    variable = dashboard["templating"]["list"][0]
    queries = [{"refId": "runs", "rawSql": variable["query"], "format": "table",
                "datasource": variable["datasource"]}]
    for panel in dashboard["panels"]:
        target = panel["targets"][0]
        queries.append(dict(target, refId=str(panel["id"]), datasource=panel["datasource"],
                            rawSql=target["rawSql"].replace("${run:sqlstring}", "'latest'")))
    results = api("ds/query", {"queries": queries, "from": "now-3h", "to": "now"})["results"]
    for query in queries:
        result = results[query["refId"]]
        assert not result.get("error"), result["error"]
    print(f"Grafana PostgreSQL OK: {len(queries)} queries")


if __name__ == "__main__":
    main()
