import json
from pathlib import Path

from telemetry_dashboard.simulator import catalog

TRANSFORMS = [
    {"id": "extractFields", "options": {"source": "point", "format": "json", "replace": False}},
    {"id": "extractFields", "options": {"source": "readings", "format": "json", "replace": False}},
    {
        "id": "organize",
        "options": {
            "excludeByName": {
                "machine_id": True, "field": True, "point": True,
                "readings": True, "events": True, "t": True,
            },
            "indexByName": {},
            "renameByName": {"ref": "Эталон"},
        },
    },
    {
        "id": "renameByRegex",
        "options": {"regex": r"^(\d+)$", "renamePattern": "Наблюдатель $1"},
    },
]


def make_panel(panel_id, title, topic, unit, x, y):
    return {
        "datasource": {"type": "grafana-mqtt-datasource", "uid": "mqtt-local"},
        "fieldConfig": {
            "defaults": {
                "unit": f"suffix:{unit}" if unit else "none",
                "custom": {"drawStyle": "line", "lineWidth": 1},
            },
            "overrides": [
                {
                    "matcher": {"id": "byName", "options": "Эталон"},
                    "properties": [
                        {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}}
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
                "datasource": {"type": "grafana-mqtt-datasource", "uid": "mqtt-local"},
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

    for machine in catalog(seed=42):
        mid = machine["id"]
        collapsed = mid != 1  # Токарный раскрыт, остальные свёрнуты

        row_panels = []
        for field in machine["fields"]:
            if field.get("categories"):
                continue
            row_panels.append({
                "topic": f"telemetry/{mid}/{field['id']}",
                "title": f"{machine['name']} — {field['name']}",
                "unit": field.get("unit", ""),
            })

        row_panel_id = panel_id + len(row_panels)
        panel_id += len(row_panels) + 1

        row = {
            "collapsed": collapsed,
            "gridPos": {"h": 1, "w": 24, "x": 0, "y": y_cursor},
            "id": row_panel_id,
            "panels": [],
            "title": machine["name"],
            "type": "row",
        }
        y_cursor += 1

        built_panels = []
        for i, p in enumerate(row_panels):
            x = (i % 2) * 12
            y = (i // 2) * 8
            built_panels.append(make_panel(panel_id + i, p["title"], p["topic"], p["unit"], x, y))

        if collapsed:
            row["panels"] = built_panels
            panels.append(row)
            # Свёрнутая строка занимает 1 единицу по высоте
        else:
            panels.append(row)
            for p in built_panels:
                p["gridPos"]["y"] += y_cursor  # сдвигаем под строку
                panels.append(p)
            rows_count = (len(built_panels) + 1) // 2
            y_cursor += rows_count * 8

        panel_id += len(row_panels)

    dashboard = {
        "annotations": {"list": []},
        "editable": False,
        "fiscalYearStartMonth": 0,
        "graphTooltip": 0,
        "id": None,
        "links": [],
        "panels": panels,
        "refresh": "1s",
        "schemaVersion": 39,
        "tags": ["telemetry", "mqtt"],
        "templating": {"list": []},
        "time": {"from": "now-15m", "to": "now"},
        "timepicker": {},
        "timezone": "",
        "title": "Telemetry live",
        "uid": "telemetry-live",
        "version": 1,
        "weekStart": "",
    }

    out = Path("grafana/provisioning/dashboards/telemetry.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dashboard, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"written {out}")


if __name__ == "__main__":
    build()