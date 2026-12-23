"""Check a running Compose stack with an isolated WebDashboard and simulator."""
import base64
import hashlib
import json
import os
import subprocess
import sys
import time
from urllib.request import Request, urlopen

from websockets.sync.client import connect


port = int(os.getenv("TDDPS_GRAFANA_PORT", "3000"))
broker_port = os.getenv("TDDPS_MQTT_PORT", "1883")
auth = base64.b64encode(("admin:" + os.getenv("GRAFANA_PASSWORD", "admin")).encode()).decode()
headers = {"Authorization": "Basic " + auth, "Content-Type": "application/json"}


def api(path, data=None):
    body = json.dumps(data).encode() if data else None
    with urlopen(Request(f"http://127.0.0.1:{port}/api/" + path, body, headers), timeout=5) as response:
        return json.load(response)


def check():
    dashboard = api("dashboards/uid/telemetry-live")["dashboard"]
    target = next(t for panel in dashboard["panels"] for t in panel.get("targets", [])
                  if t.get("topic") == "telemetry/1/speed_rpm")
    # Mirror the MQTT plugin query preparation before calling Grafana Live.
    namespace = api("frontend/settings")["namespace"]
    data = json.dumps({"topic": target["topic"]}, separators=(",", ":")).encode()
    key = hashlib.sha1(data, usedforsecurity=False).hexdigest()[:16]
    target["streamingKey"] = f"{target['datasource']['uid']}/{key}/{namespace}"
    target["topic"] = base64.urlsafe_b64encode(target["topic"].encode()).decode().rstrip("=")
    result = api("ds/query", {"queries": [target]})
    channel = result["results"][target["refId"]]["frames"][0]["schema"]["meta"]["channel"]
    with connect(f"ws://127.0.0.1:{port}/api/live/ws", additional_headers=headers) as ws:
        ws.send(json.dumps({"id": 1, "connect": {}}))
        response = json.loads(ws.recv(timeout=5))
        assert "error" not in response, response
        ws.send(json.dumps({"id": 2, "subscribe": {"channel": namespace + "/" + channel}}))
        response = json.loads(ws.recv(timeout=5))
        assert "error" not in response, response
        with urlopen("http://127.0.0.1:18080/api/stream?machine_id=1&field=speed_rpm", timeout=8) as stream:
            time.sleep(0.5)
            sim = subprocess.Popen([sys.executable, "-m", "scripts.mqtt_simulate", "--port", broker_port, "--interval", "0.2"])
            try:
                point = json.loads(stream.readline().decode().removeprefix("data: "))
                frame = json.loads(ws.recv(timeout=6))["push"]["pub"]["data"]
                names = [field["name"] for field in frame["schema"]["fields"]]
                columns = dict(zip(names, frame["data"]["values"], strict=True))
                index = columns["time"].index(point["t"])
                assert columns["ref"][index] == point["ref"]
                for observer, value in point["readings"].items():
                    assert columns[f"obs_{observer}"][index] == value
                assert point["events"] and "anomaly" not in columns
                for event in point["events"]:
                    oid = event["observer"]
                    assert columns[f"anomaly_{oid}"][index] == columns[f"obs_{oid}"][index] == event["value"]
                print("Grafana Live and WebDashboard match:", point["t"])
            finally:
                sim.terminate()
                sim.wait()


if __name__ == "__main__":
    server = subprocess.Popen([sys.executable, "-m", "scripts.live_dashboard", "--simulate", "--port", "18080"])
    try:
        time.sleep(1)
        assert server.poll() is None
        check()
    finally:
        server.terminate()
        server.wait()
