"""Reduced-order dynamics of the FDA benchmark pump in a closed test loop."""
from dataclasses import dataclass
from math import ceil, exp


RPM_REFERENCE = 3500
PA_PER_MMHG = 133.322
LPM_PER_CUBIC_METRE_PER_SECOND = 60_000
CALIBRATION = ((2.5, 355.0), (4.5, 325.0), (6.0, 270.0))
CHECK_POINT = (2500, 2.5, 170.0)

DRIVE_TIME_S = 0.65
VALVE_TIME_S = 0.35
DAMAGE_TIME_S = 0.8
MAX_HEAD_LOSS = 0.35
INERTANCE = 2.4e8  # Pa·s²/m³
SUCTION_INERTANCE_FRACTION = 0.25
SUCTION_RESISTANCE = 3.0e11  # Pa·s²/m⁶
RETURN_RESISTANCE = 1.8e12
VALVE_RESISTANCE = 1.2e12
MAX_STEP_S = 0.01


def interpolate_head(flow_lpm):
    """Interpolate the 3500 RPM pressure characteristic in mmHg."""
    i = 0 if flow_lpm < CALIBRATION[1][0] else 1
    (x0, y0), (x1, y1) = CALIBRATION[i:i + 2]
    return max(0.0, y0 + (y1 - y0) * (flow_lpm - x0) / (x1 - x0))


def pump_pressure(rpm, flow_m3_s, damage=0.0):
    """Return pressure gain in Pa, using the affinity relation for speed."""
    if rpm <= 0:
        return 0.0
    ratio = rpm / RPM_REFERENCE
    equivalent_flow = flow_m3_s * LPM_PER_CUBIC_METRE_PER_SECOND / ratio
    return PA_PER_MMHG * ratio**2 * interpolate_head(equivalent_flow) * (1 - MAX_HEAD_LOSS * damage)


def valve_resistance(opening):
    return VALVE_RESISTANCE / opening**2


def acceleration(rpm, opening, flow, damage):
    resistance = SUCTION_RESISTANCE + RETURN_RESISTANCE + valve_resistance(opening)
    return (pump_pressure(rpm, flow, damage) - resistance * flow**2) / INERTANCE


def approach(value, target, step, time_constant):
    return target + (value - target) * exp(-step / time_constant)


@dataclass
class PumpLoop:
    rpm: float = 0.0
    opening: float = 1.0
    flow: float = 0.0
    time: float = 0.0
    damage: float = 0.0

    def advance(self, target_rpm, target_opening, duration, *, damaged=False):
        steps = max(1, ceil(duration / MAX_STEP_S))
        step = duration / steps
        half = step / 2
        target_damage = float(damaged)
        for _ in range(steps):
            rpm_mid = approach(self.rpm, target_rpm, half, DRIVE_TIME_S)
            valve_mid = approach(self.opening, target_opening, half, VALVE_TIME_S)
            damage_mid = approach(self.damage, target_damage, half, DAMAGE_TIME_S)
            rate = acceleration(rpm_mid, valve_mid, self.flow, damage_mid)
            flow_mid = max(0.0, self.flow + half * rate)
            self.flow = max(0.0, self.flow + step * acceleration(rpm_mid, valve_mid, flow_mid, damage_mid))
            self.rpm = approach(rpm_mid, target_rpm, half, DRIVE_TIME_S)
            self.opening = approach(valve_mid, target_opening, half, VALVE_TIME_S)
            self.damage = approach(damage_mid, target_damage, half, DAMAGE_TIME_S)
        self.time += duration

    def snapshot(self):
        gain = pump_pressure(self.rpm, self.flow, self.damage)
        rate = acceleration(self.rpm, self.opening, self.flow, self.damage)
        inlet = -(SUCTION_INERTANCE_FRACTION * INERTANCE * rate + SUCTION_RESISTANCE * self.flow**2)
        flow_lpm = self.flow * LPM_PER_CUBIC_METRE_PER_SECOND
        equivalent_lpm = flow_lpm * RPM_REFERENCE / self.rpm if self.rpm >= 1 else None
        return {
            "time_s": self.time,
            "rpm": self.rpm,
            "valve_pct": 100 * self.opening,
            "flow_lpm": flow_lpm,
            "inlet_kpa": inlet / 1000,
            "outlet_kpa": (inlet + gain) / 1000,
            "delta_kpa": gain / 1000,
            "valve_drop_kpa": valve_resistance(self.opening) * self.flow**2 / 1000,
            "hydraulic_w": gain * self.flow,
            "head_loss_pct": 100 * MAX_HEAD_LOSS * self.damage,
            "damage": self.damage,
            "extrapolated": equivalent_lpm is not None
            and not CALIBRATION[0][0] <= equivalent_lpm <= CALIBRATION[-1][0],
        }


def reference_results():
    points = [(RPM_REFERENCE, flow, pressure, "Калибровка") for flow, pressure in CALIBRATION]
    points.append((*CHECK_POINT, "Проверка"))
    results = []
    for rpm, flow, measured, purpose in points:
        predicted = pump_pressure(rpm, flow / LPM_PER_CUBIC_METRE_PER_SECOND) / PA_PER_MMHG
        results.append({
            "rpm": rpm, "flow_lpm": flow, "measured_mmhg": measured,
            "predicted_mmhg": predicted, "error_pct": 100 * (predicted - measured) / measured,
            "purpose": purpose,
        })
    return results
