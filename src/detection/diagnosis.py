"""Causal fault isolation from measured channels and current detector outputs."""
from statistics import median

# Every signed channel in a signature must agree. No fallback to the other
# class when a channel is unavailable or the evidence is ambiguous.
SIGNATURES = {
    "lathe": [
        ("motor_overheating", "Отказ охлаждения двигателя", "+motor_temp_c +case_temp_c"),
        ("bearing_wear", "Износ подшипника", "+vibration_x_mm_s +vibration_y_mm_s")],
    "pump": [
        ("cavitation", "Кавитация", "+vibration_mm_s -inlet_pressure_bar"),
        ("clogged_filter", "Засорение фильтра", "+motor_temp_c -inlet_pressure_bar")],
    "compressor": [
        ("compressor_overheating", "Перегрев компрессора", "+discharge_temp_c -oil_pressure_bar"),
        ("air_leak", "Утечка воздуха", "-discharge_pressure_bar +power_kw")],
    "furnace": [
        ("heater_failure", "Отказ нагревателя", "-heater_power_kw -chamber_temp_c"),
        ("insulation_loss", "Нарушение теплоизоляции", "+wall_temp_c +door_surface_temp_c")],
    "conveyor": [
        ("roller_jam", "Заклинивание ролика", "+drive_torque_nm +roller_vibration_mm_s"),
        ("belt_drift", "Смещение ленты", "+tracking_offset_mm +belt_tension_n")],
    "chiller": [
        ("refrigerant_leak", "Утечка хладагента", "-evaporator_pressure_bar -cooling_capacity_kw"),
        ("fan_failure", "Отказ вентилятора", "-fan_speed_rpm +condenser_pressure_bar")],
}


class Classifier:
    def __init__(self):
        self.pending = None
        self.count = 0

    def predict(self, kind, readings, predictions):
        signs = set()
        for field, events in predictions.items():
            samples = readings.get(field)
            if not samples:
                continue
            for event in events:
                if event["method"] == "model_residual":
                    delta = median(samples.values()) - event["expected"]
                    if delta:
                        signs.add(("+" if delta > 0 else "-") + field)
        matches = [rule for rule in SIGNATURES[kind] if signs.issuperset(rule[2].split())]
        candidate = matches[0] if len(matches) == 1 else None
        self.count = self.count + 1 if candidate == self.pending else 1
        self.pending = candidate
        if candidate is None or self.count < 5:
            return None
        code, title, fields = candidate
        return dict(id=code, title=title, evidence=fields.split())
