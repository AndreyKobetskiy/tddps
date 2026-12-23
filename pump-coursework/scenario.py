"""Repeating sequence of pump and valve commands for the live demonstration."""
from dataclasses import dataclass

from model import RPM_REFERENCE


@dataclass(frozen=True)
class Phase:
    title: str
    duration: int
    speed: int = RPM_REFERENCE
    valve: int = 80
    damaged: bool = False


PHASES = (
    Phase("Пуск", 4),
    Phase("Штатная работа", 4),
    Phase("Прикрытие клапана", 5, valve=35),
    Phase("Открытие клапана", 5),
    Phase("Повреждение рабочего колеса", 7, damaged=True),
    Phase("Остановка", 5, speed=0, damaged=True),
    Phase("Пауза и сброс повреждения", 5, speed=0),
)
CYCLE_SECONDS = sum(phase.duration for phase in PHASES)


def demo_phase(elapsed):
    cycle, offset = divmod(elapsed, CYCLE_SECONDS)
    for phase in PHASES:
        if offset < phase.duration:
            return phase, int(cycle) + 1, offset
        offset -= phase.duration
    raise AssertionError("Offset is outside the demonstration cycle")
