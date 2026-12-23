"""Compare paired runs from the original and updated streaming rules."""
import csv
from statistics import median
from scripts.experiment import RESULTS
from src.simulation.accidents import FAULTS


def read_runs(version):
    with open(RESULTS / f"recovery_{version}.csv", newline="") as f:
        return {(r["scenario"], r["seed"], r["cycle"]): r for r in csv.DictReader(f)}


def main():
    after = read_runs("after")
    before = read_runs("before") if (RESULTS / "recovery_before.csv").exists() else None
    if before is not None and before.keys() != after.keys():
        raise ValueError("Контроль и эксперимент содержат разные наборы прогонов")
    with open(RESULTS / "recovery_summary.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["scenario","cycles","before_false_ticks","after_false_ticks",
                         "stable_cycles","median_s","max_s","new_episodes","pretrip_alarms"])
        for name in [*FAULTS, "all"]:
            keys = [k for k in after if name in (k[0],"all")]
            times = [float(after[k]["stable_s"]) for k in keys if after[k]["stable_s"]]
            writer.writerow([name,len(keys),sum(int(before[k]["false_ticks"]) for k in keys) if before else "",
                             sum(int(after[k]["false_ticks"]) for k in keys),len(times),
                             median(times) if times else "",max(times,default=""),
                             sum(int(after[k]["new_episodes"]) for k in keys),
                             sum(int(after[k]["pretrip_alarm"]) for k in keys)])


if __name__ == "__main__":
    main()
