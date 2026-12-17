"""Write the lightweight entry page for independently generated report batches."""
from collections import Counter
from contextlib import closing
from html import escape
from pathlib import Path
from shutil import rmtree
from tempfile import mkdtemp

from telemetry_dashboard.report import ASSETS, write_report


def summarize(dataset):
    counts = Counter()
    for machine in dataset["machines"]:
        counts["rows"] += machine["rows"]
        counts["labeled"] += machine["labeledRows"]
        for event in machine["events"]:
            counts["labels"] += bool(event["label"])
            if event["label"] is None:
                counts["unknown"] += event["pred"]
            elif event["pred"]:
                counts["tp" if event["label"] else "fp"] += 1
            elif event["label"]:
                counts["fn"] += 1
    return counts


def count(value):
    return format(value, ",").replace(",", "\u202f")


def metrics(counts):
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    return [
        f"{part / whole:.2%}".replace(".", ",") if whole else "—"
        for part, whole in ((tp, tp + fp), (tp, tp + fn), (2 * tp, 2 * tp + fp + fn))
    ]


def cells(counts, detector):
    stats = [count(counts["rows"]), count(counts["labeled"])]
    stats.append(count(counts["labels"]) if counts["labeled"] else "—")
    if detector:
        stats.extend(count(counts[key]) if counts["labeled"] else "—" for key in ("tp", "fp", "fn"))
        stats.append(count(counts["unknown"]))
        stats.extend(metrics(counts))
    return "".join(f"<td>{value}</td>" for value in stats)


def write_index(path, name, detector, batches):
    totals = Counter()
    rows = []
    for url, title, counts in batches:
        totals.update(counts)
        rows.append(f'<tr><th scope="row"><a href="{escape(url, quote=True)}">'
                    f'{escape(title)}</a></th>{cells(counts, detector)}</tr>')
    style = (ASSETS / "dashboard.css").read_text(encoding="utf-8")
    headers = ["Пакет", "Строки наблюдений", "Строки в размеченных партициях", "Искажения"]
    if detector:
        headers += ["TP", "FP", "FN", "Срабатывания без разметки", "Precision", "Recall", "F1"]
    header = "".join(f'<th scope="col">{text}</th>' for text in headers)
    note = (" Метрики рассчитаны по всем полям в партициях с разметкой."
            if detector else "")
    path.write_text(f'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Пакеты телеметрии</title>
<style>{style}</style>
</head>
<body>
<header class="masthead">
  <div class="frame heading"><div>
    <p class="project">Курсовой проект · Мониторинг оборудования</p>
    <h1>Пакеты телеметрии</h1>
  </div></div>
</header>
<main class="frame batch-overview">
  <section class="panel">
    <h2>{escape(name)}</h2>
    <p class="muted">Выберите пакет, чтобы открыть графики, журнал и метрики.{note}</p>
    <div class="table-wrap"><table>
      <thead><tr>{header}</tr></thead>
      <tbody>{''.join(rows)}</tbody>
      <tfoot><tr><th scope="row">Всего</th>{cells(totals, detector)}</tr></tfoot>
    </table></div>
  </section>
</main>
</body>
</html>
''', encoding="utf-8")


def write_batches(output, datasets, overview):
    output.mkdir(parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix="batches-", dir=output))
    batches = []
    try:
        with closing(datasets):
            for dataset in datasets:
                index = len(batches) + 1
                parts = sorted({segment["part"] for machine in dataset["machines"]
                                for segment in machine["segments"]})
                title = f"Пакет {index} · " + ", ".join(str(part) for part in parts)
                filename = f"batch-{index:05d}.html"
                name, detector = dataset["name"], dataset["detector"]
                dataset.update(overview=overview, batch={"title": title, "index": "../index.html"})
                write_report(directory, dataset, filename)
                counts = summarize(dataset)
                batches.append((f"{directory.name}/{filename}", title, counts))
                print(f"batch={index} partitions={','.join(map(str, parts))} "
                      f"observations={counts['rows']:,}", flush=True)
                del dataset
        index = output / "index.html"
        staged_index = directory / "index.html"
        write_index(staged_index, name, detector, batches)
        staged_index.replace(index)
        return index
    except BaseException:
        rmtree(directory, ignore_errors=True)
        raise
