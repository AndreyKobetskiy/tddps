"""Run the existing CSV rules on a single simultaneous set of sensor readings."""
from collections import defaultdict

from src.detection.process_rules import ProcessRules
from src.detection.detect import CurrentHistory, THRESHOLD
from src.simulation.telemetry_modes import MODES, detect_events


class OnlineCurrentHistory(CurrentHistory):
    """Keep the live current baseline free of sustained abnormal residuals."""

    def score(self, timestamp, residual):
        score = super().score(timestamp, residual)
        if score > THRESHOLD:
            self.residuals.pop()
        return score


class OnlineDetector:
    def __init__(self):
        self.histories = defaultdict(OnlineCurrentHistory)
        self.process = defaultdict(ProcessRules)

    def predict(self, spec, timestamp, readings):
        # Project only measured fields. The CSV rules expect empty cells for
        # missing sensors and nonempty strings even for measured zeros.
        mode = MODES[spec.kind][0]
        rows = []
        for oid in readings[spec.fields[0]]:
            row = {"observer_id": oid}
            for field in (*spec.fields, mode):
                row[field] = str(readings[field].get(oid, ""))
            rows.append(row)
        predictions = defaultdict(list)
        for (oid, _, field), score, method in detect_events(
                spec, {timestamp: rows}, self.histories):
            predictions[field].append(dict(observer=oid, method=method, score=score,
                                           value=readings[field][oid]))
        for field, event in self.process[spec.kind].predict(spec, timestamp, readings):
            predictions[field].append(event)
        return predictions
