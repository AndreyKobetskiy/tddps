"""Quasi-steady water circulation through a centrifugal pump and a pipe loop."""
from dataclasses import dataclass
from math import exp, sqrt


NOMINAL_RPM = 2900
DENSITY_KG_M3 = 998
GRAVITY_M_S2 = 9.81
SHUTOFF_HEAD_M = 24
FREE_FLOW_M3_S = 0.0033
PUMP_CURVE_COEFFICIENT = SHUTOFF_HEAD_M / FREE_FLOW_M3_S**2
SUCTION_LOSS_COEFFICIENT = 300_000
RETURN_LOSS_COEFFICIENT = 1_900_000
SUCTION_STATIC_HEAD_M = 0.8
WIRE_TO_WATER_EFFICIENCY = 0.62
RAMP_TIME_CONSTANT_S = 0.8


@dataclass
class Pump:
    rpm: float = 0.0

    def advance(self, target_rpm, resistance, elapsed_s):
        # The motor approaches its setpoint continuously during start and stop.
        self.rpm += (target_rpm - self.rpm) * (1 - exp(-elapsed_s / RAMP_TIME_CONSTANT_S))
        if abs(target_rpm - self.rpm) < 0.5:
            self.rpm = target_rpm

        # Intersect H_pump = H0 * (rpm / nominal)^2 - A * Q^2 with H_loop = K * Q^2.
        loop_coefficient = SUCTION_LOSS_COEFFICIENT + RETURN_LOSS_COEFFICIENT * resistance
        shutoff_head = SHUTOFF_HEAD_M * (self.rpm / NOMINAL_RPM)**2
        flow_m3_s = sqrt(shutoff_head / (PUMP_CURVE_COEFFICIENT + loop_coefficient))
        head_m = loop_coefficient * flow_m3_s**2

        pascals_per_m = DENSITY_KG_M3 * GRAVITY_M_S2
        inlet_pa = pascals_per_m * (SUCTION_STATIC_HEAD_M - SUCTION_LOSS_COEFFICIENT * flow_m3_s**2)
        hydraulic_power_w = pascals_per_m * head_m * flow_m3_s
        return {
            "impeller_speed_rpm": self.rpm,
            "flow_l_min": flow_m3_s * 60_000,
            "inlet_pressure_bar": inlet_pa / 100_000,
            "outlet_pressure_bar": (inlet_pa + pascals_per_m * head_m) / 100_000,
            "head_m": head_m,
            "power_kw": hydraulic_power_w / WIRE_TO_WATER_EFFICIENCY / 1000,
        }
