"""One independent analysis history per machine and run."""
from src.detection.detection import OnlineDetector
from src.detection.diagnosis import Classifier
from src.detection.twin import attach_current_twin
from src.models.equipment import EQUIPMENT


class Analyzer:
    def __init__(self, mid):
        self.spec = EQUIPMENT[mid - 1]
        self.detector = OnlineDetector()
        self.classifier = Classifier()

    def predict(self, timestamp, readings):
        predictions = self.detector.predict(self.spec, timestamp, readings)
        diagnosis = self.classifier.predict(self.spec.kind, readings, predictions)
        points = {}
        for field, values in readings.items():
            point = {"readings": values}
            if predictions[field]:
                point["predictions"] = predictions[field]
            if diagnosis:
                point["diagnosis"] = diagnosis
            if field == "current_a":
                attach_current_twin(self.spec.kind, readings["load_pct"], point)
            points[field] = point
        return points


def display_frames(mid, timestamp, analysis, truth):
    for field, result in analysis.items():
        point = dict(result, t=timestamp, ref=truth["reference"][field],
                     events=truth["events"][field])
        if truth["incident"]:
            point["incident"] = truth["incident"]
        yield {"machine_id": mid, "field": field, "point": point}
