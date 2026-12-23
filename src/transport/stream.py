"""Convert prepared dashboard datasets into timestamped telemetry frames."""


from src.detection.twin import attach_current_twin


def iter_frames(dataset):
    """Yield one message per machine, field, and sample time."""
    prepared = []
    timestamps = set()
    for machine in dataset["machines"]:
        events_by_field_time = {}
        for event in machine["events"]:
            if event["label"] or event["pred"]:
                events_by_field_time.setdefault((event["f"], event["t"]), []).append({
                    "observer": event["o"], "value": event["v"],
                    "label": event["label"], "pred": event["pred"],
                })
        segments = []
        for segment in machine["segments"]:
            indices = {timestamp: index for index, timestamp in enumerate(segment["t"])}
            timestamps.update(indices)
            segments.append((segment["series"], indices))
        prepared.append((machine, events_by_field_time, segments))

    for timestamp in sorted(timestamps):
        for machine, events_by_field_time, segments in prepared:
            for fields, indices in segments:
                index = indices.get(timestamp)
                if index is None:
                    continue
                def readings(series):
                    return {observer: values[index] for observer, values in series["obs"].items()}

                for field_id, series in fields.items():
                    point = {
                        "t": timestamp, "ref": series["ref"][index],
                        "readings": readings(series),
                        "events": events_by_field_time.get((field_id, timestamp), []),
                    }
                    if field_id == "current_a" and "load_pct" in fields:
                        attach_current_twin(machine.get("kind"), readings(fields["load_pct"]), point)
                    yield {"machine_id": machine["id"], "field": field_id, "point": point}
