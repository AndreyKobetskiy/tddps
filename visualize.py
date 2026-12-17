"""Build an offline HTML report for equipment telemetry."""
import argparse
from pathlib import Path
from sqlite3 import Error as SQLiteError

from telemetry_dashboard.batches import write_batches
from telemetry_dashboard.data import build_dataset, iter_datasets
from telemetry_dashboard.report import write_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path, required=True, help="Папка для index.html")
    parser.add_argument("--partitions", type=int, help="Первые N партиций (без пакетного режима: 1)")
    parser.add_argument("--batch-size", type=int, help="Число партиций на HTML-отчёт")
    parser.add_argument("--stride", type=int, default=1, help="Каждый N-й обычный замер на графиках")
    parser.add_argument("--machine", type=int, action="append", default=[], help="machine_id, можно повторять")
    parser.add_argument("--field", action="append", default=[], help="Поле CSV, можно повторять")
    parser.add_argument("--no-overview", action="store_true", help="Скрыть карточки сводки")
    detector = parser.add_mutually_exclusive_group()
    detector.add_argument("--predictions", type=Path, help="CSV с результатами detect.py")
    detector.add_argument("--no-detector", action="store_true", help="Использовать только разметку")
    args = parser.parse_args()
    for option, value in (("--partitions", args.partitions), ("--batch-size", args.batch_size),
                          ("--stride", args.stride)):
        if value is not None and value < 1:
            parser.error(f"{option} должен быть положительным")
    limit = args.partitions if args.batch_size else args.partitions or 1
    selection = (args.dataset, limit, args.stride, set(args.machine), set(args.field),
                 args.predictions, not args.no_detector)
    try:
        if args.batch_size:
            datasets = iter_datasets(*selection, batch_size=args.batch_size)
            path = write_batches(args.output, datasets, not args.no_overview)
        else:
            dataset = build_dataset(*selection)
            dataset["overview"] = not args.no_overview
            path = write_report(args.output, dataset)
    except (OSError, KeyError, ValueError, SQLiteError) as error:
        parser.error(str(error))
    print(path.resolve())


if __name__ == "__main__":
    main()
