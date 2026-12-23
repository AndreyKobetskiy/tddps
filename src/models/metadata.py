"""Display names and units for equipment measurements."""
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


