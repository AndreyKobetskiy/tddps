"""Load selected CSV partitions and prepare a self-contained dashboard dataset."""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass
from itertools import groupby, islice
from pathlib import Path

from detect import CurrentHistory, LATHE, SUPPORTED, detect_partition, read_rows
from equipment import EQUIPMENT
from telemetry_modes import MODES, detect_events
from telemetry_dashboard.predictions import prediction_index


SPECS = {spec.kind: spec for spec in EQUIPMENT}
NAMES = {
    "lathe": "Токарный станок", "pump": "Насос", "compressor": "Компрессор",
    "furnace": "Печь", "conveyor": "Конвейер", "chiller": "Чиллер",
}
FIELD_NAMES = {
    "speed_rpm": "Скорость шпинделя", "load_pct": "Нагрузка",
    "motor_temp_c": "Температура двигателя", "current_a": "Ток",
    "voltage_v": "Напряжение", "power_kw": "Мощность", "case_temp_c": "Температура корпуса",
    "vibration_x_mm_s": "Вибрация X", "vibration_y_mm_s": "Вибрация Y",
    "vibration_z_mm_s": "Вибрация Z", "flow_l_min": "Расход жидкости",
    "outlet_pressure_bar": "Давление на выходе", "inlet_pressure_bar": "Давление на входе",
    "impeller_speed_rpm": "Скорость крыльчатки", "fluid_temp_c": "Температура жидкости",
    "vibration_mm_s": "Виброскорость", "discharge_pressure_bar": "Давление нагнетания",
    "airflow_m3_min": "Расход воздуха", "discharge_temp_c": "Температура нагнетания",
    "intake_temp_c": "Температура на входе", "shaft_speed_rpm": "Скорость вала",
    "oil_pressure_bar": "Давление масла", "dew_point_c": "Точка росы",
    "chamber_temp_c": "Температура камеры", "heater_power_kw": "Мощность нагревателя",
    "exhaust_temp_c": "Температура выхлопа", "wall_temp_c": "Температура стенки",
    "fan_speed_rpm": "Скорость вентилятора", "oxygen_pct": "Доля кислорода",
    "door_surface_temp_c": "Температура дверцы", "belt_speed_m_s": "Скорость ленты",
    "payload_kg": "Масса груза", "drive_temp_c": "Температура привода",
    "belt_tension_n": "Натяжение ленты", "drive_torque_nm": "Крутящий момент привода",
    "drive_power_kw": "Мощность привода", "roller_vibration_mm_s": "Вибрация ролика",
    "tracking_offset_mm": "Смещение ленты", "throughput_kg_min": "Производительность",
    "supply_temp_c": "Температура подачи", "return_temp_c": "Температура обратки",
    "coolant_flow_l_min": "Расход теплоносителя",
    "evaporator_pressure_bar": "Давление испарения",
    "condenser_pressure_bar": "Давление конденсации", "cooling_capacity_kw": "Холодопроизводительность",
}
UNITS = (
    ("_mm_s", "мм/с"), ("_m_s", "м/с"), ("_kg_min", "кг/мин"), ("_m3_min", "м³/мин"),
    ("_l_min", "л/мин"), ("_rpm", "об/мин"), ("_pct", "%"), ("_bar", "бар"),
    ("_kw", "кВт"), ("_kg", "кг"), ("_nm", "Н·м"), ("_mm", "мм"), ("_n", "Н"),
    ("_c", "°C"), ("_v", "В"), ("_a", "А"),
)


@dataclass(frozen=True)
class Partition:
    number: int
    truth: Path
    observations: Path
    labels: Path


def partition_number(path):
    return int(path.stem.removeprefix("part-"))


def discover(root, kinds, limit):
    observations = root / "observations"
    paths = []
    for kind in kinds:
        paths.extend((observations / kind).glob("part-*.csv"))
    if not paths:
        paths = list(observations.glob("part-*.csv"))
    paths.sort(key=lambda path: (partition_number(path), path))
    numbers = set(sorted({partition_number(path) for path in paths})[:limit])
    parts = []
    for path in paths:
        number = partition_number(path)
        if number in numbers:
            relative = path.relative_to(observations)
            parts.append(Partition(number, root / "ground_truth" / relative, path,
                                   root / "anomaly_labels" / relative))
    return parts


def key(row):
    return int(row["observer_id"]), int(row["timestamp_ms"]), row["field"]


def field_info(field, spec, has_modes, external):
    mode_field, modes, _ = MODES.get(spec.kind, ("", (), ""))
    categorical = field == mode_field
    supported = field in (SUPPORTED if spec.kind == "lathe" else spec.fields[:3])
    return {
        "id": field, "name": "Режим работы" if categorical else FIELD_NAMES.get(field, field),
        "unit": next((unit for suffix, unit in UNITS if field.endswith(suffix)), ""),
        "categories": list(modes) if categorical else [],
        "supported": None if external else supported or (has_modes and categorical),
    }


def load_catalogs(root, selected):
    machines = {}
    for row in read_rows(root / "machines.csv"):
        mid = int(row["machine_id"])
        if selected and mid not in selected:
            continue
        kind = row.get("kind") or "lathe"
        machines[mid] = {
            "id": mid, "kind": kind, "name": row.get("name") or NAMES.get(kind, kind),
            "observers": {}, "fields": {}, "segments": [], "events": [], "rows": 0,
            "labeledRows": 0, "missingLabels": [],
        }
    unknown = selected - machines.keys()
    if unknown:
        raise ValueError(f"Неизвестные machine_id: {', '.join(map(str, sorted(unknown)))}")
    observer_machine = {}
    for row in read_rows(root / "observers.csv"):
        mid, oid = int(row["machine_id"]), int(row["observer_id"])
        observer_machine[oid] = mid
        if mid in machines:
            machines[mid]["observers"][oid] = {
                "id": oid, "name": row.get("observer_type") or str(oid),
                "fields": row["observed_fields"].split("|"),
            }
    return machines, observer_machine


def value(text, field):
    if not text:
        return None
    if field["categories"]:
        if text not in field["categories"]:
            field["categories"].append(text)
        return field["categories"].index(text)
    return float(text)


def mode_detections(path, machines, specs, observer_machine, histories):
    for timestamp, rows in groupby(read_rows(path), key=lambda row: int(row["timestamp_ms"])):
        batches = defaultdict(list)
        for row in rows:
            mid = observer_machine[int(row["observer_id"])]
            if mid in machines:
                batches[mid].append(row)
        for mid, batch in batches.items():
            yield from detect_events(specs[mid], {timestamp: batch}, histories)


def prepare_partition(part, machines, observer_machine, requested, stride, external,
                      auto, histories):
    truth = defaultdict(dict)
    for row in read_rows(part.truth):
        mid = int(row["machine_id"])
        if mid in machines:
            truth[mid][int(row["timestamp_ms"])] = row
    if not truth:
        return
    specs = {mid: SPECS.get(machines[mid]["kind"], LATHE) for mid in truth}
    segments = {}
    indices = {}
    modes = set()
    for mid, rows in truth.items():
        machine = machines[mid]
        spec = specs[mid]
        mode_field = MODES.get(spec.kind, ("",))[0]
        columns = [column for column in next(iter(rows.values()))
                   if column not in ("machine_id", "timestamp_ms")]
        if mode_field in columns:
            modes.add(mid)
        columns = [column for column in columns if not requested or column in requested]
        if not columns:
            continue
        for column in columns:
            machine["fields"].setdefault(column, field_info(column, spec, mid in modes, external is not None))
        timeline = sorted(rows)
        if len(timeline) > 1:
            machine.setdefault("stepMs", timeline[1] - timeline[0])
        times = set(timeline[::stride])
        times.add(timeline[-1])
        if mode_field in columns:
            previous = None
            for ts in timeline:
                state = rows[ts][mode_field]
                if state != previous:
                    times.add(ts)
                    previous = state
        times = sorted(times)
        indices[mid] = {ts: i for i, ts in enumerate(times)}
        series = {
            column: {"ref": [value(rows[ts][column], machine["fields"][column]) for ts in times],
                     "obs": {oid: [None] * len(times) for oid, observer in machine["observers"].items()
                             if column in observer["fields"]}}
            for column in columns
        }
        segments[mid] = {"part": part.number, "t": times, "series": series}
        if not part.labels.is_file():
            machine["missingLabels"].append(part.number)
    if not segments:
        return
    has_labels = part.labels.is_file()
    labels = {key(row): row for row in read_rows(part.labels)} if has_labels else {}
    if external is not None:
        bounds = [(oid, segment["t"][0], segment["t"][-1])
                  for mid, segment in segments.items() for oid in machines[mid]["observers"]]
        predictions = external(bounds)
    elif auto:
        if modes:
            detected = mode_detections(part.observations, truth, specs, observer_machine, histories)
        else:
            detected = detect_partition(part.observations, observer_machine, histories,
                                        next(iter(specs.values())))
        predictions = {event: (score, method) for event, score, method in detected
                       if not requested or event[2] in requested}
    else:
        predictions = {}

    for row in read_rows(part.observations):
        oid, ts = int(row["observer_id"]), int(row["timestamp_ms"])
        mid = observer_machine[oid]
        if mid not in segments or ts not in truth[mid]:
            continue
        machine = machines[mid]
        machine["rows"] += 1
        machine["labeledRows"] += has_labels
        index = indices[mid].get(ts)
        for column, series in segments[mid]["series"].items():
            raw = row.get(column)
            if not raw:
                continue
            field = machine["fields"][column]
            machine["counts"][column, oid] += 1
            if has_labels:
                machine["labeledCounts"][column, oid] += 1
            event = (oid, ts, column)
            label, prediction = labels.get(event), predictions.get(event)
            if index is None and label is None and prediction is None:
                continue
            reading = value(raw, field)
            if index is not None:
                series["obs"][oid][index] = reading
            if label is not None or prediction is not None:
                score, method = prediction or (None, "")
                machine["events"].append({
                    "t": ts, "o": oid, "f": column, "v": reading,
                    "ref": value(truth[mid][ts][column], field),
                    "label": None if not has_labels else label is not None,
                    "pred": prediction is not None, "score": score, "method": method,
                    "delta": float(label["delta"]) if label and label.get("delta") else None,
                    "before": (label.get("before") or None) if label else None,
                    "after": (label.get("after") or None) if label else None,
                })

    for mid, segment in segments.items():
        machines[mid]["segments"].append(segment)


def prepare_batch(parts, machines, observer_machine, requested, stride, external, auto, histories):
    for machine in machines.values():
        machine["counts"] = Counter()
        machine["labeledCounts"] = Counter()
    for part in parts:
        prepare_partition(part, machines, observer_machine, requested, stride, external, auto, histories)
    active = [machine for machine in machines.values() if machine["segments"] and machine["fields"]]
    for machine in active:
        machine["counts"] = [[field, oid, total, machine["labeledCounts"][field, oid]]
                             for (field, oid), total in machine["counts"].items()]
        del machine["labeledCounts"]
        machine["events"].sort(key=lambda event: (event["t"], event["o"], event["f"]))
    return active


def iter_datasets(root, limit, stride, selected, requested, predictions, auto, batch_size=None):
    catalog, observer_machine = load_catalogs(root, selected)
    parts = discover(root, {machine["kind"] for machine in catalog.values()}, limit)
    if not parts:
        raise ValueError(f"В {root / 'observations'} нет CSV-партиций. Сгенерируйте датасет.")
    groups = (list(group) for _, group in groupby(parts, key=lambda part: part.number))
    histories = defaultdict(CurrentHistory)
    observer_ids = {oid for machine in catalog.values() for oid in machine["observers"]}
    found = set()
    origin = None
    name = root.resolve().name
    detector = predictions.name if predictions else "Встроенный" if auto else None
    with prediction_index(predictions, observer_ids, requested) as external:
        while chunk := list(islice(groups, batch_size)):
            active = prepare_batch((part for group in chunk for part in group),
                                   deepcopy(catalog), observer_machine, requested, stride,
                                   external, auto, histories)
            if not active:
                continue
            if origin is None:
                origin = min(segment["t"][0] for machine in active for segment in machine["segments"])
            found.update(field for machine in active for field in machine["fields"])
            yield {
                "name": name, "stride": stride, "origin": origin, "machines": active,
                "detector": detector,
            }
            del active
    if requested - found:
        raise ValueError(f"Нет полей в выбранных данных: {', '.join(sorted(requested - found))}")
    if origin is None:
        raise ValueError("Нет телеметрии для выбранных объектов.")


def build_dataset(root, limit, stride, selected, requested, predictions, auto):
    dataset, = iter_datasets(root, limit, stride, selected, requested, predictions, auto)
    return dataset
