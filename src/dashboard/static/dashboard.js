const data = JSON.parse(document.querySelector("#report-data").textContent);
const fmt = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 4 });
const number = value => value === null || value === undefined ? "—" : fmt.format(value);
const seconds = timestamp => number((timestamp - data.origin) / 1000);
const percent = (part, total) => total ? number(Math.round(part / total * 10000) / 100) + "%" : "—";
const sourceTime = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
}).format(data.origin);
const state = {
  machine: data.machines[0], tab: "telemetry", field: "", observer: "",
  status: "", page: 0, range: null, hidden: new Set(), markers: new Set(Object.keys(OUTCOMES)),
};
const $ = selector => document.querySelector(selector);
const view = $("#view");
const { element, button, select, label, panel } = window.TelemetryUI;

function table(container, headers, rows, css = "") {
  const wrap = element("div", null, { class: "table-wrap" });
  const node = element("table", null, { class: css });
  const head = node.createTHead().insertRow();
  for (const text of headers) head.append(element("th", text, { scope: "col" }));
  const body = node.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    for (const value of row) {
      const td = tr.insertCell();
      if (value instanceof Node) td.append(value);
      else if (typeof value === "number") {
        td.classList.add("num");
        td.textContent = number(value);
      } else td.textContent = value;
    }
  }
  wrap.append(node);
  container.append(wrap);
}

function download(url, filename) {
  const link = element("a", null, { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
}

function show(tab) {
  state.tab = tab;
  document.querySelectorAll("[data-tab]").forEach(node => {
    if (node.dataset.tab === tab) node.setAttribute("aria-current", "page");
    else node.removeAttribute("aria-current");
  });
  render();
}

function chooseMachine(machine) {
  state.machine = machine;
  state.field = state.tab === "anomalies" ? "" : Object.keys(machine.fields)[0];
  state.observer = "";
  state.status = "";
  state.page = 0;
  state.range = null;
  state.hidden.clear();
  renderMachine();
  render();
}

function renderMachine() {
  const machine = state.machine;
  $("#machines").replaceChildren(...data.machines.map(item => {
    const node = button("", () => chooseMachine(item));
    node.className = "machine";
    node.setAttribute("aria-current", String(item === machine));
    node.append(element("span", item.name), element("span", "№ " + item.id));
    return node;
  }));
  $("#asset-name").textContent = machine.name;
  const partitions = new Set(machine.segments.map(segment => segment.part)).size;
  $("#asset-note").textContent = [
    machine.kind + " / № " + machine.id,
    "Партиций " + number(partitions),
    "Интервал замеров " + (machine.stepMs ? number(machine.stepMs) + " мс" : "—"),
  ].join(" · ");
  const overview = $("#overview");
  overview.hidden = !data.overview;
  const labels = machine.events.filter(event => event.label).length;
  const predictions = machine.events.filter(event => event.pred).length;
  const coverage = machine.labeledRows === machine.rows ? "" : " в доступной разметке";
  const values = [
    [Object.keys(machine.observers).length, "Наблюдатели"],
    [machine.rows, "Строки наблюдений"],
    [machine.labeledRows ? labels : null, "Искажения" + coverage],
    [data.detector ? predictions : null, "Срабатывания детектора"],
  ];
  overview.replaceChildren(...values.map(([value, name]) => {
    const item = element("article");
    item.append(element("strong", number(value)), element("span", name, { class: "muted" }));
    return item;
  }));
}

function graphBlock(title, unit, secondary) {
  const box = panel("");
  const heading = element("div", null, { class: "panel-title" });
  heading.append(element("h3", title));
  if (unit) heading.append(element("span", unit, { class: "muted" }));
  const canvas = element("canvas", "График недоступен. Замеры аномалий приведены в журнале.",
    { role: "img", "aria-label": title });
  const graph = element("div", null, { class: secondary ? "chart secondary" : "chart" });
  const tip = element("div", null, { class: "tooltip", hidden: "" });
  graph.append(canvas, tip);
  box.append(heading);
  return { box, graph, canvas, heading };
}

let repaint = null;
function render() {
  repaint = null;
  view.replaceChildren();
  if (state.tab === "telemetry") telemetry();
  if (state.tab === "anomalies") anomalies();
  if (state.tab === "metrics") metrics();
}

function legendItem(name, color, checked, action) {
  const input = element("input", null, { type: "checkbox" });
  input.checked = checked;
  input.onchange = () => action(input.checked);
  const title = element("label");
  title.append(input, element("span", null, { class: "swatch", style: "--swatch:" + color }), name);
  return title;
}

function exportCharts(machine, field, bounds, images, legendLines) {
  const combined = element("canvas");
  const scale = window.devicePixelRatio || 1;
  const imageWidth = images[0].canvas.width;
  const width = Math.max(560, imageWidth / scale + 28);
  const padding = 14;
  const header = 74 + legendLines.length * 19;
  const plotHeight = images.reduce((total, item) => total + item.canvas.height / scale + 28, 0);
  combined.width = width * scale;
  combined.height = (header + plotHeight + padding) * scale;
  const ctx = combined.getContext("2d");
  ctx.scale(scale, scale);
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, width, header + plotHeight + padding);
  ctx.fillStyle = "#162b32";
  ctx.font = "600 21px Segoe UI, sans-serif";
  ctx.fillText(machine.name + " · " + field.name, padding, 28, width - 2 * padding);
  ctx.font = "13px Segoe UI, sans-serif";
  ctx.fillText([field.id, field.unit, seconds(bounds[0]) + "–" + seconds(bounds[1]) + " с"]
    .filter(Boolean).join(" · "), padding, 49);
  legendLines.forEach((items, i) => {
    let left = padding;
    for (const [name, color] of items) {
      ctx.fillStyle = color;
      ctx.fillText(name, left, 71 + i * 19, Math.max(0, width - left - padding));
      left += ctx.measureText(name).width + 15;
      if (left >= width - padding) break;
    }
  });
  let top = header;
  for (const { canvas, title } of images) {
    ctx.fillStyle = "#162b32";
    ctx.font = "600 15px Segoe UI, sans-serif";
    ctx.fillText(title, padding, top + 16);
    ctx.drawImage(canvas, padding, top + 23, canvas.width / scale, canvas.height / scale);
    top += canvas.height / scale + 28;
  }
  download(combined.toDataURL("image/png"), machine.kind + "-" + field.id + ".png");
}

function telemetry() {
  const machine = state.machine;
  const field = machine.fields[state.field];
  const segments = machine.segments.filter(segment => segment.series[field.id]);
  const start = segments[0].t[0];
  const finalStamp = segments.at(-1).t.at(-1);
  const end = Math.max(start + (machine.stepMs || 100), finalStamp);
  const tracks = [{ id: "ref", name: "Эталон", color: "#203942" }];
  const activeObservers = Object.values(machine.observers).filter(observer => observer.fields.includes(field.id));
  activeObservers.forEach((observer, i) => tracks.push({
    id: String(observer.id), name: "Наблюдатель " + observer.id, color: COLORS[i % COLORS.length],
  }));
  const events = machine.events.filter(event => event.f === field.id);

  const top = panel("");
  const controls = element("div", null, { class: "controls" });
  const choices = Object.values(machine.fields).map(item => [item.id, item.name]);
  controls.append(label("Параметр", select(choices, field.id, "Параметр", chosen => {
    state.field = chosen;
    state.range = null;
    render();
  })), element("span", field.id, { class: "muted" }));
  top.append(controls);

  const range = element("form", null, { class: "range" });
  const bounds = state.range || [start, end];
  const inputs = bounds.map(timestamp => {
    const input = element("input", null, { type: "number", step: "any", required: "" });
    input.value = (timestamp - data.origin) / 1000;
    return input;
  });
  const hint = element("span", null, { class: "muted", role: "status" });
  range.onsubmit = event => {
    event.preventDefault();
    const [from, to] = inputs.map(input => Math.round(input.valueAsNumber * 1000) + data.origin);
    if (from >= to || from < start || to > end) {
      hint.textContent = "Укажите интервал от " + seconds(start) + " до " + seconds(end) + " с.";
      return;
    }
    hint.textContent = "";
    state.range = [from, to];
    repaint();
  };
  range.append(label("От, с", inputs[0]), label("До, с", inputs[1]),
    element("button", "Показать", { type: "submit" }), button("Весь интервал", () => {
      state.range = null;
      render();
    }), hint);
  top.append(range);

  const readings = graphBlock("Эталон и показания", field.unit, false);
  const residualTitle = field.categories.length ? "Расхождение режимов" : "Показание − эталон";
  const residual = graphBlock(residualTitle, field.unit, true);
  const statuses = [...new Set(events.map(event => outcome(event, data.detector)))];
  const symbols = { tp: "◇", fp: "□", fn: "×", label: "×", unknown: "□" };
  readings.heading.append(button("Скачать PNG", () => {
    const activeTracks = tracks.filter(track => !state.hidden.has(track.id));
    const activeMarkers = statuses.filter(status => state.markers.has(status));
    const legend = [activeTracks.map(track => ["● " + track.name, track.color]),
      activeMarkers.map(status => [symbols[status] + " " + OUTCOMES[status][0], OUTCOMES[status][1]])];
    exportCharts(machine, field, state.range || [start, end], [
      { canvas: readings.canvas, title: "Эталон и показания" },
      { canvas: residual.canvas, title: residualTitle },
    ], legend.filter(items => items.length));
  }));
  const legend = element("div", null, { class: "legend" });
  for (const track of tracks) legend.append(legendItem(track.name, track.color,
    !state.hidden.has(track.id), checked => {
      if (checked) state.hidden.delete(track.id);
      else state.hidden.add(track.id);
      repaint();
    }));
  const markerLegend = element("div", null, { class: "legend" });
  for (const status of statuses) {
    const [name, color] = OUTCOMES[status];
    markerLegend.append(legendItem(symbols[status] + " " + name, color, state.markers.has(status), checked => {
      if (checked) state.markers.add(status);
      else state.markers.delete(status);
      repaint();
    }));
  }
  readings.box.append(legend, markerLegend, readings.graph);
  residual.box.append(residual.graph);
  view.append(top, readings.box, residual.box);
  repaint = () => {
    const [from, to] = state.range || [start, end];
    const options = { start: from, end: to, origin: data.origin, detector: data.detector };
    const visible = tracks.filter(track => !state.hidden.has(track.id));
    const marked = events.filter(event => !state.hidden.has(String(event.o))
      && state.markers.has(outcome(event, data.detector)));
    chart(readings.graph, field, segments, visible, marked, { ...options, residual: false });
    chart(residual.graph, field, segments, visible.filter(track => track.id !== "ref"),
      marked, { ...options, residual: true });
  };
  repaint();
}

function fieldValue(machine, event, member) {
  const value = event[member];
  if (value === null) return "—";
  return machine.fields[event.f].categories[value] ?? number(value);
}

function jump(machine, event) {
  state.field = event.f;
  state.hidden.clear();
  state.markers.add(outcome(event, data.detector));
  const segments = machine.segments.filter(segment => segment.series[event.f]);
  const start = segments[0].t[0];
  const end = Math.max(start + (machine.stepMs || 100), segments.at(-1).t.at(-1));
  state.range = [Math.max(start, event.t - 2500), Math.min(end, event.t + 2500)];
  show("telemetry");
  view.scrollIntoView({ block: "nearest" });
}

function eventCSV(machine, events) {
  const lines = [
    ["machine_id", "observer_id", "timestamp_ms", "field", "reference", "reading",
      "label", "prediction", "delta", "before", "after", "score", "method"],
    ...events.map(event => {
      const categories = machine.fields[event.f].categories;
      return [machine.id, event.o, event.t, event.f, categories[event.ref] ?? event.ref,
        categories[event.v] ?? event.v, event.label, event.pred, event.delta,
        event.before, event.after, event.score, event.method];
    }),
  ];
  const csv = lines.map(row => row.map(value =>
    '"' + String(value ?? "").replaceAll('"', '""') + '"').join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  download(url, "anomalies-" + machine.kind + ".csv");
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function matrix(machine) {
  const card = panel("Карта внесённых искажений");
  card.append(element("p", "Цвет показывает долю размеченных замеров с искажением. Нажмите на число, чтобы отфильтровать журнал.", { class: "muted" }));
  if (!machine.labeledRows) {
    card.append(element("p", "Разметка для выбранного объекта отсутствует.", { class: "empty-message" }));
    return card;
  }
  const obs = Object.values(machine.observers);
  const exposure = new Map(machine.counts.map(([field, oid, , total]) => [field + "/" + oid, total]));
  const labels = new Map();
  for (const event of machine.events) {
    if (event.label) {
      const key = event.f + "/" + event.o;
      labels.set(key, (labels.get(key) || 0) + 1);
    }
  }
  const maxRate = Math.max(0, ...[...labels].map(([key, count]) => count / exposure.get(key)));
  const rows = Object.values(machine.fields).map(field => [
    field.name,
    ...obs.map(observer => {
      const key = field.id + "/" + observer.id;
      const total = exposure.get(key) || 0;
      if (!total) return element("span", "—", { class: "muted", title: "Нет размеченных замеров" });
      const count = labels.get(key) || 0;
      const cell = button(number(count), () => {
        Object.assign(state, { field: field.id, observer: String(observer.id), status: "marked", page: 0 });
        render();
        $("#event-journal").scrollIntoView({ block: "nearest" });
      });
      const description = field.name + " · Наблюдатель " + observer.id + " · "
        + number(count) + " из " + number(total) + " (" + percent(count, total) + ")";
      cell.title = description;
      cell.setAttribute("aria-label", description);
      cell.style.backgroundColor = "rgba(0, 120, 106, " + (maxRate ? .32 * count / total / maxRate : 0) + ")";
      return cell;
    }),
  ]);
  table(card, ["Параметр", ...obs.map(observer => "Набл. " + observer.id)], rows, "matrix");
  return card;
}

function anomalies() {
  const machine = state.machine;
  const card = panel("Журнал событий");
  card.id = "event-journal";
  const controls = element("div", null, { class: "controls" });
  const filteredStatus = [
    ["", "Все события"], ["marked", "Все внесённые искажения"],
    ...Object.entries(OUTCOMES).filter(([id]) => data.detector ? id !== "label" : id === "label")
      .map(([id, [title]]) => [id, title]),
  ];
  const filters = [
    ["field", "Параметр", [["", "Все параметры"], ...Object.values(machine.fields).map(f => [f.id, f.name])]],
    ["observer", "Наблюдатель", [["", "Все наблюдатели"],
      ...Object.values(machine.observers).map(o => [o.id, "Наблюдатель " + o.id])]],
    ["status", "Событие", filteredStatus],
  ];
  for (const [key, title, entries] of filters) {
    controls.append(label(title, select(entries, state[key], title, selected => {
      state[key] = selected;
      state.page = 0;
      render();
    })));
  }
  const events = machine.events.filter(event => (!state.field || event.f === state.field)
    && (!state.observer || String(event.o) === state.observer)
    && (!state.status || (state.status === "marked" ? event.label : outcome(event, data.detector) === state.status)));
  const exportButton = button("Скачать CSV", () => eventCSV(machine, events));
  exportButton.disabled = !events.length;
  controls.append(exportButton);
  card.append(controls);
  if (events.length) {
    const pageSize = 25;
    const offset = state.page * pageSize;
    const methods = { peer_median: "Медиана наблюдателей", load_residual: "Остаток тока",
      mode_mismatch: "Расхождение режима" };
    table(card, ["Время, с", "Набл.", "Параметр", "Эталон → замер", "Искажение",
      "Событие", "Оценка / метод", ""], events.slice(offset, offset + pageSize).map(event => {
      const [name, color] = OUTCOMES[outcome(event, data.detector)];
      const badge = element("span", name, { class: "badge", style: "background:" + color });
      return [
        seconds(event.t), event.o, machine.fields[event.f].name,
        fieldValue(machine, event, "ref") + " → " + fieldValue(machine, event, "v"),
        event.delta !== null ? number(event.delta) : event.before ? event.before + " → " + event.after : "—",
        badge, event.pred ? [event.score === null ? "" : number(event.score),
          methods[event.method] || event.method].filter(Boolean).join(" · ") || "—" : "—",
        button("На график", () => jump(machine, event)),
      ];
    }));
    const pages = element("div", null, { class: "pagination" });
    const prev = button("Назад", () => { state.page--; render(); });
    const next = button("Вперёд", () => { state.page++; render(); });
    prev.disabled = state.page === 0;
    next.disabled = offset + pageSize >= events.length;
    pages.append(prev, element("span", number(offset + 1) + "–"
      + number(Math.min(offset + pageSize, events.length)) + " из " + number(events.length)), next);
    card.append(pages);
  } else {
    card.append(element("p", "По выбранным условиям событий нет.", { class: "empty-message" }));
  }
  view.append(card, matrix(machine));
}

function measure(machine, field = null) {
  const result = { tp: 0, fp: 0, fn: 0, supported: 0, supportedTP: 0, unknown: 0 };
  for (const event of machine.events) {
    if (field && event.f !== field) continue;
    result[outcome(event, true)]++;
    if (event.label && machine.fields[event.f].supported) {
      result.supported++;
      result.supportedTP += Number(event.pred);
    }
  }
  return result;
}

function metrics() {
  const machine = state.machine;
  const card = panel("Оценка качества по параметрам");
  if (!data.detector) {
    card.append(element("p", "Отчёт собран без детектора. В журнале доступна разметка.",
      { class: "empty-message" }));
    view.append(card);
    return;
  }
  const scores = measure(machine);
  const precision = result => percent(result.tp, result.tp + result.fp);
  const recall = result => percent(result.tp, result.tp + result.fn);
  const f1 = result => percent(2 * result.tp, 2 * result.tp + result.fp + result.fn);
  const detectorNote = machine.missingLabels.length
    ? " Разметка отсутствует в партициях " + machine.missingLabels.map(n => number(n)).join(", ")
      + ". Срабатываний в этих партициях: " + number(scores.unknown) + "."
    : "";
  card.append(element("p", "Событие сопоставляется по наблюдателю, времени и параметру."
    + " В метриках учитываются размеченные партиции." + detectorNote, { class: "muted" }));
  const overview = element("div", null, { class: "summary" });
  const overviewStats = [
    ["Precision", precision(scores)], ["Recall · все поля", recall(scores)], ["F1", f1(scores)],
  ];
  if (Object.values(machine.fields).some(field => field.supported !== null)) {
    overviewStats.splice(2, 0, ["Recall · поддерживаемые поля", percent(scores.supportedTP, scores.supported)]);
  }
  for (const [name, val] of overviewStats) {
    const item = element("article");
    item.append(element("strong", val), element("span", name, { class: "muted" }));
    overview.append(item);
  }
  card.append(overview);
  if (!machine.labeledRows) {
    card.append(element("p", "Для расчёта метрик нужна разметка.", { class: "empty-message" }));
  } else {
    const rows = Object.values(machine.fields).map(field => [field, measure(machine, field.id)]);
    const scale = Math.max(1, ...rows.map(([, r]) => r.tp + r.fp + r.fn));
    table(card, ["Параметр", "TP", "FP", "FN", "Precision", "Recall", "F1", "Число событий"],
      rows.map(([field, result]) => {
        const name = element("span", field.name);
        if (field.supported === false) {
          name.append(element("small", " · вне охвата", { class: "muted" }));
        }
        const bars = element("div", null, { class: "bar-track", "aria-hidden": "true" });
        for (const key of ["tp", "fp", "fn"]) bars.append(element("span", null, {
          style: "width:" + (100 * result[key] / scale) + "%;background:" + OUTCOMES[key][1],
        }));
        const holder = element("div", null, { class: "metric-bars" });
        holder.append(bars);
        return [name, result.tp, result.fp, result.fn, precision(result), recall(result), f1(result), holder];
      }));
    card.append(element("p", "TP — совпадения, FP — ложные срабатывания, FN — пропуски."
      + " Полнота по всем полям включает разметку параметров вне охвата встроенного детектора."
      + " Оценка срабатывания в журнале доступна для числовых методов.",
    { class: "muted" }));
  }
  const comparison = panel("Сравнение оборудования");
  table(comparison, ["Объект", "TP", "FP", "FN", "Без разметки", "Precision", "Recall", "F1"],
    data.machines.map(item => {
      const stats = measure(item);
      const scored = [stats.tp, stats.fp, stats.fn].map(value => item.labeledRows ? value : "—");
      return [button(item.name, () => chooseMachine(item)), ...scored, stats.unknown,
        precision(stats), recall(stats), f1(stats)];
    }));
  view.append(card, comparison);
}

if (data.batch) {
  const nav = $("#batch-nav");
  nav.querySelector("a").href = data.batch.index;
  nav.querySelector("span").textContent = data.batch.title;
  nav.hidden = false;
}

for (const [name, text] of [
  ["Набор данных", data.name], ["Начало (UTC)", sourceTime], ["Детектор", data.detector || "Выключен"],
]) $("#source").append(element("dt", name), element("dd", text));
$("#dataset-note").textContent = data.stride === 1 ? "На графиках показаны все замеры."
  : "Графики показывают каждый " + data.stride + "-й замер, сохраняя события и смены режима эталона.";
document.querySelectorAll("[data-tab]").forEach(node => node.onclick = () => {
  if (node.dataset.tab === "anomalies" && state.tab !== "anomalies") {
    Object.assign(state, { field: "", observer: "", status: "", page: 0 });
  }
  if (node.dataset.tab === "telemetry" && !state.field) {
    state.field = Object.keys(state.machine.fields)[0];
  }
  if (node.dataset.tab === "telemetry") state.range = null;
  show(node.dataset.tab);
});
window.addEventListener("resize", () => repaint?.());
chooseMachine(state.machine);
show("telemetry");
