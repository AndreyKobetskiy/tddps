"""Aggregate the two experiment CSV files, counting each healthy window once."""
import csv
from statistics import median
from scripts.experiment import RESULTS, GROUPS, FAULTS


def summarize(rows):
    healthy = {}
    for r in rows:
        key = FAULTS[r['scenario']].kind, r['seed'], r['start_s']
        assert healthy.setdefault(key, r['control_alarm_ticks']) == r['control_alarm_ticks']
    delays = [float(r['first_extra_s']) for r in rows if r['first_extra_s']]
    return [len(rows), sum(bool(r['first_s']) for r in rows), len(delays),
            round(median(delays), 2) if delays else '', len(healthy),
            sum(int(ticks) > 0 for ticks in healthy.values())]


def main():
    for series in ("clean", "noisy"):
        path = RESULTS / f"comparison_{series}.csv"
        if not path.is_file():
            raise FileNotFoundError(path)
    with open(RESULTS / 'comparison_summary.csv', 'w', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['series','scenario','method','runs','raw_hits','paired_hits',
                         'median_paired_s','healthy_windows','windows_with_alarm'])
        for series in ('clean', 'noisy'):
            with open(RESULTS / f'comparison_{series}.csv') as f:
                rows = list(csv.DictReader(f))
            assert len(rows) == 108 * len(GROUPS)
            for scenario in ['all', *FAULTS]:
                for method in GROUPS:
                    subset = [r for r in rows if r['method'] == method and
                              (scenario == 'all' or scenario == r['scenario'])]
                    writer.writerow([series, scenario, method, *summarize(subset)])


if __name__ == '__main__':
    main()
