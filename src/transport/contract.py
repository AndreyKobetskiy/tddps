"""MQTT wire formats shared by replay, simulation and the live bridge."""
import json


LIVE_TOPIC = "dashboard/+/+"


def flatten_point(point):
    """Преобразовать вложенный point в плоский JSON для Grafana MQTT."""
    payload = {
        "time": point["t"],
        "ref": point["ref"],
    }
    if "twin" in point:
        payload["twin_current_a"] = point["twin"]["current_a"]
    for oid, value in point.get("readings", {}).items():
        if value is not None:
            payload[f"obs_{oid}"] = value
    for event in point.get("events", []):
        oid = event["observer"]
        value = event.get("value")
        if value is not None:
            payload[f"anomaly_{oid}"] = value
    return payload


def publish_frame(client, frame, *, run_id=None, wait=True):
    suffix = f"{frame['machine_id']}/{frame['field']}"
    if run_id is not None:
        frame = {**frame, "point": {**frame["point"], "run_id": run_id}}
    messages = (("telemetry", flatten_point(frame["point"])), ("dashboard", frame))
    pending = []
    for prefix, payload in messages:
        body = json.dumps(payload, separators=(",", ":"), allow_nan=False)
        pending.append(client.publish(f"{prefix}/{suffix}", body, qos=1))
    if not wait:
        return pending
    for info in pending:
        info.wait_for_publish()


def decode_frame(topic, body):
    """Accept full frames only, with routing consistent with their topic."""
    frame = json.loads(body)
    if not isinstance(frame, dict):
        return None
    machine = str(frame.get("machine_id", ""))
    field = frame.get("field")
    point = frame.get("point")
    if (not machine.isdecimal() or not isinstance(field, str) or not field
            or topic != f"dashboard/{machine}/{field}"
            or not isinstance(point, dict) or "ref" not in point
            or not isinstance(point.get("t"), (int, float))
            or not isinstance(point.get("readings"), dict)
            or not isinstance(point.get("events"), list)
            or any(not isinstance(event, dict) for event in point["events"])):
        return None
    return machine, field, point
