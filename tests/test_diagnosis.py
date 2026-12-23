import unittest

from src.detection.diagnosis import Classifier


class TestDiagnosis(unittest.TestCase):
    def setUp(self):
        self.classifier = Classifier()
        self.readings = {"motor_temp_c": {1: 90}, "case_temp_c": {2: 70}}
        self.signals = {field: [{"method": "model_residual", "expected": 50}]
                        for field in self.readings}

    def predict(self):
        return self.classifier.predict("lathe", self.readings, self.signals)

    def test_requires_persistent_confirmed_pair(self):
        for _ in range(4):
            self.assertIsNone(self.predict())
        self.assertEqual(self.predict()["id"], "motor_overheating")
        self.signals.clear()
        self.assertIsNone(self.predict())

    def test_direction_and_ambiguity(self):
        self.readings["case_temp_c"][2] = 45
        for _ in range(6):
            self.assertIsNone(self.predict())
        self.readings["case_temp_c"][2] = 80
        for field in ("vibration_x_mm_s", "vibration_y_mm_s"):
            self.readings[field] = {2: 7}
            self.signals[field] = [{"method": "model_residual", "expected": 1}]
        for _ in range(6):
            self.assertIsNone(self.predict())
