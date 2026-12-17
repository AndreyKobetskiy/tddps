"""Replay a generated telemetry dataset to the live dashboard."""
import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, nargs="?", help="Папка с CSV датасетом")
    parser.add_argument("--simulate", action="store_true",
                        help="Использовать генерацию телеметрии на лету вместо CSV")
    parser.add_argument("--seed", type=int, default=42, help="Seed live-симуляции")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.simulate and args.dataset:
        parser.error("Укажите датасет или --simulate, но не оба варианта")
    if not args.simulate and not args.dataset:
        parser.error("Укажите папку датасета или включите --simulate")
    if args.dataset and not (args.dataset / "observations").is_dir():
        parser.error("В каталоге нет observations/")
    try:
        import uvicorn
        from telemetry_dashboard.live import create_app
    except ImportError as error:
        parser.error(f"Установите зависимости: python -m pip install -r live-requirements.txt ({error})")
    uvicorn.run(create_app(args.dataset, simulate=args.simulate, seed=args.seed),
                host=args.host, port=args.port)


if __name__ == "__main__":
    main()
