"""Generate telemetry frames continuously without writing CSV files."""
import random
from datetime import datetime, timezone

from src.simulation.schedule import RandomSchedule
from src.detection.diagnosis import Classifier
from src.detection.detection import OnlineDetector
from src.simulation.accidents import apply_fault, DURATION
from src.detection.twin import attach_current_twin
from src.models.equipment import EQUIPMENT
from src.models.metadata import FIELD_NAMES, NAMES, UNITS
from src.simulation.telemetry_modes import MODES, observer_masks, reference_state


EPOCH_MS = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)


def catalog(seed=42):
    layout_rng = random.Random(seed)
    machines = []
    observer_id = 1
    for machine_id, spec in enumerate(EQUIPMENT, 1):
        masks = observer_masks(spec, layout_rng)
        mode_field = MODES[spec.kind][0]
        mode_readers = set(layout_rng.sample(range(spec.observers), 2))
        fields = [{"id": field, "name": FIELD_NAMES.get(field, field),
                   "unit": next((unit for suffix, unit in UNITS if field.endswith(suffix)), "")}
                  for field in spec.fields]
        if mode_field:
            fields.append({"id": mode_field, "name": "Режим работы", "unit": "",
                           "categories": list(MODES[spec.kind][1])})
        machines.append({"id": machine_id, "name": NAMES[spec.kind],
                         "kind": spec.kind, "fields": fields,
                         "observers": [(observer_id + local_id,
                                        mask, local_id in mode_readers)
                                       for local_id, mask in enumerate(masks)]})
        observer_id += spec.observers
    return machines


def iter_ticks(seed=42, start_step=0, *, scenario=None, delay=100, repeat=False,
               error_rate=.07, only_machine=None, accident_interval=(150, 450)):
    """Yield all machines' field frames for each synthetic 100 ms tick."""
    machines = catalog(seed)
    schedule = (RandomSchedule(machines, seed, delay, accident_interval)
                if scenario == "random" else None)
    detector = OnlineDetector()
    classifiers = {machine["id"]: Classifier() for machine in machines}
    rng = random.Random(seed + 1)
    step = start_step
    while True:
        timestamp = EPOCH_MS + 100 * step
        frames = []
        active = schedule.advance(step) if schedule else {}
        for machine in machines:
            spec = EQUIPMENT[machine["id"] - 1]
            mode_field, modes, _signal = MODES[spec.kind]
            normal = reference_state(spec, machine["id"], step)
            values, mode = normal
            incident = None
            if machine["id"] in active:
                profile, started = active[machine["id"]]
                values, mode, incident = apply_fault(
                    profile, spec, machine["id"], step, step - started, normal)
            elif scenario and schedule is None:
                cycle_step = step % (delay + DURATION) if repeat else step
                values, mode, incident = apply_fault(
                    scenario, spec, machine["id"], step, cycle_step - delay, normal)
            readings_by_field = {field: {} for field in spec.fields}
            if mode_field:
                readings_by_field[mode_field] = {}
            events_by_field = {field: [] for field in readings_by_field}

            for observer_id, mask, reads_mode in machine["observers"]:
                readings = {}
                for index in mask:
                    field = spec.fields[index]
                    readings[field] = values[index] + rng.gauss(0, spec.noise[index])
                if reads_mode:
                    readings[mode_field] = mode

                available = [spec.fields[index] for index in mask]
                if reads_mode:
                    available.append(mode_field)
                if rng.random() < error_rate:
                    field = rng.choice(available)
                    if field == mode_field:
                        before = mode
                        after = rng.choice([category for category in modes if category != mode])
                        readings[field] = after
                    else:
                        index = spec.fields.index(field)
                        before = readings[field]
                        after = before + rng.choice((-1, 1)) * rng.uniform(8, 16) * spec.noise[index]
                        readings[field] = after
                    events_by_field[field].append({"observer": observer_id,
                                                   "value": readings[field],
                                                   "label": True, "pred": False})

                for field, value in readings.items():
                    readings_by_field[field][observer_id] = value

            # Filter only after sampling to preserve the shared random sequence.
            if only_machine is not None and machine["id"] != only_machine:
                continue
            predictions = detector.predict(spec, timestamp, readings_by_field)
            diagnosis = classifiers[machine["id"]].predict(spec.kind, readings_by_field, predictions)
            reference = dict(zip(spec.fields, values, strict=True))
            reference[mode_field] = mode
            for field, readings in readings_by_field.items():
                point = {"t": timestamp, "ref": reference[field],
                         "readings": readings, "events": events_by_field[field]}
                if predictions[field]:
                    point["predictions"] = predictions[field]
                if diagnosis:
                    point["diagnosis"] = diagnosis
                if incident:
                    point["incident"] = incident
                if field == "current_a":
                    attach_current_twin(machine["kind"], readings_by_field["load_pct"], point)
                frames.append({
                    "machine_id": machine["id"], "field": field,
                    "point": point,
                })
        yield timestamp, frames
        step += 1
