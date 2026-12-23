"""Accelerated fault profiles. All durations are in simulated 100 ms ticks."""
from dataclasses import dataclass
from math import exp, sin

from src.simulation.telemetry_modes import MODES, reference_state


@dataclass(frozen=True)
class Fault:
    kind: str
    title: str
    # Absolute targets at peak severity, in the equipment schema's units.
    targets: dict


FAULTS = {
    "motor_overheating": Fault("lathe", "Отказ охлаждения двигателя",
        dict(motor_temp_c=105, case_temp_c=76, current_a=15, power_kw=9, speed_rpm=700)),
    "bearing_wear": Fault("lathe", "Износ подшипника",
        dict(vibration_x_mm_s=12, vibration_y_mm_s=8, vibration_z_mm_s=6,
             motor_temp_c=86, current_a=14, speed_rpm=800)),
    "cavitation": Fault("pump", "Кавитация",
        dict(inlet_pressure_bar=.25, outlet_pressure_bar=1, flow_l_min=12, vibration_mm_s=10)),
    "clogged_filter": Fault("pump", "Засорение фильтра",
        dict(inlet_pressure_bar=.35, flow_l_min=5, outlet_pressure_bar=.8, motor_temp_c=80)),
    "compressor_overheating": Fault("compressor", "Перегрев компрессора",
        dict(discharge_temp_c=130, airflow_m3_min=.5, oil_pressure_bar=.7)),
    "air_leak": Fault("compressor", "Утечка воздуха",
        dict(discharge_pressure_bar=1, airflow_m3_min=.3, power_kw=15, discharge_temp_c=94)),
    "heater_failure": Fault("furnace", "Отказ нагревателя",
        dict(heater_power_kw=0, chamber_temp_c=150, exhaust_temp_c=70, wall_temp_c=42)),
    "insulation_loss": Fault("furnace", "Нарушение теплоизоляции",
        dict(wall_temp_c=310, door_surface_temp_c=165, heater_power_kw=42, chamber_temp_c=200)),
    "roller_jam": Fault("conveyor", "Заклинивание ролика",
        dict(belt_speed_m_s=0, drive_torque_nm=90, roller_vibration_mm_s=9,
             drive_temp_c=95, throughput_kg_min=0)),
    "belt_drift": Fault("conveyor", "Смещение ленты",
        dict(tracking_offset_mm=35, roller_vibration_mm_s=7, belt_tension_n=850)),
    "refrigerant_leak": Fault("chiller", "Утечка хладагента",
        dict(evaporator_pressure_bar=.5, cooling_capacity_kw=0, supply_temp_c=19, return_temp_c=22)),
    "fan_failure": Fault("chiller", "Отказ вентилятора",
        dict(fan_speed_rpm=0, condenser_pressure_bar=21, cooling_capacity_kw=1,
             supply_temp_c=16, return_temp_c=20)),
}

STOP = {
    "lathe": "speed_rpm load_pct current_a power_kw vibration_x_mm_s vibration_y_mm_s vibration_z_mm_s",
    "pump": "flow_l_min impeller_speed_rpm power_kw vibration_mm_s",
    "compressor": "airflow_m3_min shaft_speed_rpm power_kw vibration_mm_s",
    "furnace": "heater_power_kw",
    "conveyor": "belt_speed_m_s drive_torque_nm drive_power_kw roller_vibration_mm_s throughput_kg_min",
    "chiller": "fan_speed_rpm cooling_capacity_kw power_kw",
}

PHASES = ((0, "degrading", "Развитие неисправности"), (100, "warning", "Предупреждение"),
          (200, "critical", "Критическое состояние"), (300, "tripped", "Аварийная остановка"),
          (330, "cooling", "Остывание"), (600, "reset", "Ожидание сброса"),
          (650, "recovering", "Пуск после ремонта"))
DURATION = 750


def apply_fault(name, spec, machine_id, step, age, normal):
    """Compute a repeatable trajectory even when playback begins mid-incident."""
    fault = FAULTS[name]
    if spec.kind != fault.kind or not 0 <= age < DURATION:
        return normal[0], normal[1], None
    # Hold the initial operating point so scheduled mode changes cannot mask a fault.
    initial, mode = reference_state(spec, machine_id, step - age)
    values = dict(zip(spec.fields, initial, strict=True))
    progress = min(1., age / 300)
    for field, target in fault.targets.items():
        fraction = progress
        if name in ("fan_failure", "heater_failure") and field in ("fan_speed_rpm", "heater_power_kw"):
            fraction = min(1., age / 10)
        elif field.endswith("_temp_c"):
            fraction = progress ** 1.5
        values[field] += (target - values[field]) * fraction
    if name == "cavitation":
        values["outlet_pressure_bar"] += .35 * progress * sin(age * 1.3)
    if age >= 300:
        mode = MODES[spec.kind][1][0]
        for field in STOP[spec.kind].split():
            values[field] = 0.
        for field, value in values.items():
            if field.endswith("_temp_c") and value > 25:
                values[field] = 25 + (value - 25) * exp(-(age - 300) / 140)
    if age >= 650:
        fraction = (age - 650) / (DURATION - 650)
        mode = normal[1]
        for field, target in zip(spec.fields, normal[0], strict=True):
            values[field] += (target - values[field]) * fraction
    _, phase, label = next(item for item in reversed(PHASES) if age >= item[0])
    incident = dict(id=name, title=fault.title, phase=phase, label=label, elapsed_s=age / 10)
    return [values[field] for field in spec.fields], mode, incident
