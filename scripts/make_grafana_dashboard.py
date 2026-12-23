# make_grafana_dashboard.py
import json
from pathlib import Path

from src.simulation.simulator import catalog

TRANSFORMS = [
    # MQTT adds Time (receipt). The payload time is the simulation clock.
    {
        "id": "filterByValue",
        "options": {
            "type": "exclude",
            "match": "any",
            "filters": [
                {"fieldName": "Time", "config": {"id": "isNull", "options": {}}},
            ],
        },
    },
    {
        "id": "organize",
        "options": {
            "excludeByName": {"time": True, "anomaly": True},
            "indexByName": {},
            "renameByName": {
                "ref": "Эталон",
                "twin_current_a": "Цифровой двойник",
            },
        },
    },
    {
        "id": "renameByRegex",
        "options": {
            "regex": r"^obs_(\d+)$",
            "renamePattern": "Наблюдатель $1",
        },
    },
    {
        "id": "renameByRegex",
        "options": {
            "regex": r"^anomaly_(\d+)$",
            "renamePattern": "Аномалия · $1",
        },
    },
]


def make_panel(panel_id, title, topic, unit, x, y):
    return {
        "datasource": {"type": "grafana-mqtt-datasource", "uid": "mqtt-local"},
        "fieldConfig": {
            "defaults": {
                "unit": f"suffix:{unit}" if unit else "none",
                "custom": {
                    "drawStyle": "line",
                    "lineWidth": 1,
                },
            },
            "overrides": [
                {
                    "matcher": {"id": "byRegexp", "options": r"^Аномалия · \d+$"},
                    "properties": [
                        {"id": "custom.drawStyle", "value": "points"},
                        {"id": "custom.showPoints", "value": "always"},
                        {"id": "custom.pointSize", "value": 9},
                        {"id": "custom.lineWidth", "value": 0},
                        {"id": "color", "value": {"mode": "fixed", "fixedColor": "#FF3030"}},
                    ],
                },
                {
                    "matcher": {"id": "byName", "options": "Эталон"},
                    "properties": [
                        {
                            "id": "custom.lineStyle",
                            "value": {"fill": "dash", "dash": [10, 10]},
                        }
                    ],
                }
            ],
        },
        "gridPos": {"h": 8, "w": 12, "x": x, "y": y},
        "id": panel_id,
        "options": {
            "legend": {"displayMode": "list", "placement": "bottom"},
            "tooltip": {"mode": "multi", "sort": "none"},
        },
        "targets": [
            {
                "refId": "A",
                "datasource": {
                    "type": "grafana-mqtt-datasource",
                    "uid": "mqtt-local",
                },
                "topic": topic,
            }
        ],
        "title": title,
        "type": "timeseries",
        "transformations": TRANSFORMS,
    }


def build():
    panels = []
    panel_id = 1
    y_cursor = 0

    for index, machine in enumerate(catalog(seed=42)):
        mid = machine["id"]
        collapsed = index != 0  # Раскрыт только «Токарный станок»

        fields = [
            field
            for field in machine["fields"]
            if not field.get("categories")
        ]

        row_id = panel_id
        panel_id += 1

        row_panels = []
        for i, field in enumerate(fields):
            topic = f"telemetry/{mid}/{field['id']}"
            title = f"{machine['name']} — {field['name']}"
            x = (i % 2) * 12
            local_y = (i // 2) * 8
            row_panels.append(
                make_panel(
                    panel_id + i,
                    title,
                    topic,
                    field.get("unit", ""),
                    x,
                    local_y,
                )
            )
        panel_id += len(fields)

        row = {
            "collapsed": collapsed,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": y_cursor},
            "id": row_id,
            "panels": [],
            "title": machine["name"],
            "type": "row",
        }
        y_cursor += 1

        if collapsed:
            # Панели внутри свёрнутой строки имеют локальные y, начиная с 1
            for p in row_panels:
                p["gridPos"]["y"] += 1
            row["panels"] = row_panels
            panels.append(row)
        else:
            # Панели раскрытой строки — на абсолютных координатах под строкой
            for p in row_panels:
                p["gridPos"]["y"] += y_cursor
            panels.append(row)
            panels.extend(row_panels)
            rows_count = (len(row_panels) + 1) // 2
            y_cursor += rows_count * 8

    dashboard = {
        "annotations": {"list": []},
        "editable": False,
        "fiscalYearStartMonth": 0,
        "graphTooltip": 0,
        "id": None,
        "links": [{
            "type": "link",
            "title": "Последняя минута",
            "url": "/d/telemetry-live/telemetry-live?from=now-1m&to=now&refresh=5s",
            "keepTime": False,
            "targetBlank": False,
        }],
        "panels": panels,
        "refresh": "5s",
        "schemaVersion": 39,
        "tags": ["telemetry", "mqtt"],
        "templating": {"list": []},
        "time": {"from": "now-1m", "to": "now"},
        "timepicker": {},
        "timezone": "",
        "title": "Telemetry live",
        "uid": "telemetry-live",
        "version": 1,
        "weekStart": "",
    }

    out = Path(__file__).resolve().parents[1] / "config/grafana/provisioning/dashboards/telemetry.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(dashboard, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"written {out}")


if __name__ == "__main__":
    build()