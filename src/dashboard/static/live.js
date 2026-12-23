"use strict";

const machineSelect = document.querySelector("#machine");
const fieldSelect = document.querySelector("#field");
const connection = document.querySelector("#connection");
const canvas = document.querySelector("#chart");
const ctx = canvas.getContext("2d");
const points = [];
const ruleNames = { peer_median: "расхождение датчиков", load_residual: "отклонение тока",
                    mode_mismatch: "несоответствие режима", range_detector: "выход за границы",
                    rate_of_change: "скорость изменения", model_residual: "отклонение от модели",
                    cusum: "накопленное отклонение" };
function chartEvents(point) {
  return point.events.concat(point.predictions || []);
}
let source = null;
let catalog = [];
let activeCategories = [];
const palette = ["#147bac", "#bc6725", "#6f56a3", "#32834f"];

function fitCanvas() {
  const scale = window.devicePixelRatio || 1;
  canvas.width = canvas.clientWidth * scale;
  canvas.height = canvas.clientHeight * scale;
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  draw();
}

function draw() {
  const width = canvas.clientWidth, height = canvas.clientHeight;
  ctx.clearRect(0, 0, width, height);
  if (!points.length) {
    ctx.fillStyle = "#718387"; ctx.font = "14px Segoe UI, sans-serif"; ctx.textAlign = "center";
    ctx.fillText("Нажмите «Запустить поток», чтобы увидеть измерения", width / 2, height / 2);
    return;
  }
  const numeric = value => activeCategories.length ? activeCategories.indexOf(value) : Number(value);
  const values = points.flatMap(point => [point.ref, point.twin?.current_a, ...Object.values(point.readings)])
    .filter(value => value !== null && value !== undefined).map(numeric).filter(Number.isFinite);
  if (!values.length) return;
  let min = Math.min(...values), max = Math.max(...values);
  if (activeCategories.length) { min = -.35; max = activeCategories.length - .65; }
  else {
    const pad = (max - min) * .1 || Math.max(.001, Math.abs(min) * .02);
    min -= pad; max += pad;
  }
  const left = activeCategories.length ? 112 : 78, right = width - 16, top = 16, bottom = height - 48;
  const x = i => left + i / Math.max(1, points.length - 1) * (right - left);
  const y = v => bottom - (v - min) / (max - min) * (bottom - top);
  const grid = (x1, y1, x2, y2, color = "#e7edec") => {
    ctx.strokeStyle = color; ctx.lineWidth = 1; ctx.beginPath();
    ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  };
  const format = value => new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 3 }).format(value);
  const yTicks = activeCategories.length
    ? activeCategories.map((category, index) => [index, category])
    : Array.from({ length: 5 }, (_, index) => {
      const value = max - (max - min) * index / 4;
      return [value, format(value)];
    });
  ctx.font = "12px Segoe UI, sans-serif"; ctx.fillStyle = "#627579"; ctx.textAlign = "right";
  yTicks.forEach(([value, label]) => {
    const py = y(value); grid(left, py, right, py);
    ctx.fillText(label, left - 10, py + 4, left - 16);
  });
  ctx.textAlign = "center";
  for (let tick = 0; tick <= 4; tick++) {
    const index = Math.round((points.length - 1) * tick / 4), px = x(index);
    grid(px, top, px, bottom, "#f0f3f2");
    const elapsed = (points[index].t - window.REPLAY_ORIGIN) / 1000;
    ctx.fillStyle = "#718387";
    ctx.fillText(format(elapsed) + " с", px, height - 17);
  }
  grid(left, bottom, right, bottom, "#cbd7d5");
  const drawLine = (selector, color, widthPx) => {
    ctx.strokeStyle = color; ctx.lineWidth = widthPx; ctx.beginPath(); let begun = false;
    ctx.save(); ctx.beginPath(); ctx.rect(left, top, right - left, bottom - top); ctx.clip();
    points.forEach((point, i) => {
      const raw = selector(point);
      const value = raw === null || raw === undefined ? null : numeric(raw);
      if (value === null || value === undefined || !Number.isFinite(value)) { begun = false; return; }
      if (!begun) { ctx.moveTo(x(i), y(value)); begun = true; } else ctx.lineTo(x(i), y(value));
    }); ctx.stroke();
    ctx.restore();
  };
  drawLine(point => point.ref, "#203942", 2);
  const observers = [...new Set(points.flatMap(point => Object.keys(point.readings)))];
  observers.forEach((observer, index) => drawLine(point => point.readings[observer], palette[index % palette.length], 1.35));
  const hasTwin = points.some(point => point.twin);
  if (hasTwin) {
    ctx.setLineDash([6, 4]);
    drawLine(point => point.twin?.current_a, "#843bc4", 2.5);
    ctx.setLineDash([]);
  }
  renderLegend(observers, hasTwin);
  ctx.save(); ctx.beginPath(); ctx.rect(left, top, right - left, bottom - top); ctx.clip();
  for (let i = 0; i < points.length; i++) for (const event of chartEvents(points[i])) {
    if (event.value == null) continue;
    const value = numeric(event.value);
    if (!Number.isFinite(value)) continue;
    ctx.fillStyle = event.method ? "#7541bd" : "#FF3030"; ctx.strokeStyle = "#fff"; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.arc(x(i), y(value), 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  }
  ctx.restore();
}

function renderLegend(observers, hasTwin) {
  const legend = document.querySelector("#legend");
  const key = [hasTwin, ...observers].join(",");
  if (legend.dataset.observers === key) return;
  legend.dataset.observers = key;
  const item = (name, color) => {
    const entry = document.createElement("span"); entry.className = "legend-item";
    const swatch = document.createElement("i"); swatch.className = "legend-swatch";
    swatch.style.setProperty("--swatch", color);
    entry.append(swatch, document.createTextNode(name)); return entry;
  };
  legend.replaceChildren(item("Эталон", "#203942"), ...(hasTwin ? [item("Цифровой двойник", "#843bc4")] : []),
    ...observers.map((id, index) =>
    item("Наблюдатель " + id, palette[index % palette.length])));
}

let lastFrame = 0;
setInterval(() => {
  if (source && lastFrame && Date.now()-lastFrame > 4000) {
    connection.textContent = "Нет свежих данных";
    connection.className = "connection waiting";
    for (const id of ["diagnosis","incident","twin"]) document.getElementById(id).hidden = true;
  }
},500);
const histories = new Map();
function selectField(id) {
  fieldSelect.value = id;
  equipmentView.select(id);
  const machine = catalog.find(m => String(m.id) === machineSelect.value);
  const field = machine.fields.find(f => f.id === id);
  activeCategories = field.categories || [];
  points.length = 0;
  points.push(...(histories.get(id) || []));
  document.querySelector("#legend").dataset.observers = "";
  document.querySelector("#unit").textContent = field.unit || (activeCategories.length ? "режим" : "");
  document.querySelector("#chart-title").textContent = field.name;
  document.querySelector("#twin").hidden = true;
  document.querySelector("#events").replaceChildren();
  document.querySelector("#event-count").textContent = "0";
  draw();
}

function start() {
  const diagnosis = document.querySelector("#diagnosis");
  diagnosis.hidden = true;
  const banner = document.querySelector("#incident");
  banner.hidden = true;
  document.querySelector("#twin").hidden = true;
  stop();
  histories.clear();
  selectField(fieldSelect.value);
  const params = new URLSearchParams({ machine_id: machineSelect.value });
  source = new EventSource("/api/stream?" + params);
  source.onopen = () => {
    connection.textContent = "Ожидание данных из MQTT…";
    connection.className = "connection waiting";
  };
  source.onmessage = message => {
    connection.textContent = "Данные поступают";
    connection.className = "connection live";
    lastFrame = Date.now();
    const {field,point} = JSON.parse(message.data);
    equipmentView.update(field,point);
    if (!histories.has(field)) histories.set(field,[]);
    const samples = histories.get(field);
    if (samples.at(-1)?.t >= point.t) samples.length = 0;
    samples.push(point);
    if (samples.length > 300) samples.shift();
    if (field !== fieldSelect.value) return;
    if (points.at(-1)?.t >= point.t) points.length = 0;
    points.push(point); if (points.length > 300) points.shift(); draw();
    diagnosis.hidden = !point.diagnosis;
    if (point.diagnosis) {
      const signs = point.diagnosis.evidence.map(code => {
        const id = code.slice(1);
        const field = Array.from(fieldSelect.options).find(option => option.value === id);
        return (code[0] === "+" ? "↑ " : "↓ ") + (field?.text || id);
      });
      diagnosis.textContent = `Вероятная причина · ${point.diagnosis.title} · ${signs.join(" · ")}`;
    }
    const incident = point.incident;
    banner.hidden = !incident;
    if (incident) {
      banner.dataset.phase = incident.phase;
      banner.textContent = `Симуляция · ${incident.title} · ${incident.label}`;
    }
    if (!incident) banner.dataset.phase = "";
    const summary = document.querySelector("#twin");
    summary.hidden = !point.twin;
    if (point.twin) {
      const {load_pct, current_a, residuals_a} = point.twin;
      const differences = Object.entries(residuals_a).map(([id, delta]) =>
        `Δ №${id} ${delta >= 0 ? "+" : ""}${delta.toFixed(3)} А`);
      summary.textContent = [`Нагрузка ${load_pct.toFixed(2)} %`,
        `Ток двойника ${current_a.toFixed(3)} А`, ...differences].join(" · ");
    }
    document.querySelector("#clock").textContent = "Время: " + new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }).format((point.t - window.REPLAY_ORIGIN) / 1000) + " с";
    for (const event of chartEvents(point)) {
      const item = document.createElement("li");
      item.textContent = `${event.observer == null ? "Оборудование" : "Наблюдатель " + event.observer} · ${ruleNames[event.method] || (event.pred ? "срабатывание детектора" : "внесено искажение")}`;
      document.querySelector("#events").prepend(item);
      document.querySelector("#event-count").textContent =
        String(Number(document.querySelector("#event-count").textContent) + 1);
      while (document.querySelector("#events").children.length > 20) {
        document.querySelector("#events").lastElementChild.remove();
      }
    }
  };
  source.addEventListener("end", () => { connection.textContent = "Воспроизведение завершено"; stop(false); });
  source.onerror = () => {
    if (source) { connection.textContent = "Нет связи, переподключение…"; connection.className = "connection error"; }
  };
  document.querySelector("#start").disabled = true; document.querySelector("#stop").disabled = false;
  document.querySelector("#chart-title").textContent = fieldSelect.selectedOptions[0].textContent;
}

function stop(update = true) {
  if (source) source.close(); source = null;
  document.querySelector("#start").disabled = false; document.querySelector("#stop").disabled = true;
  if (update) connection.textContent = "Остановлено";
  connection.className = "connection idle";
}

fieldSelect.addEventListener("change", () => selectField(fieldSelect.value));
function fillFields() {
  const running = Boolean(source);
  stop();
  histories.clear();
  document.querySelector("#diagnosis").hidden = true;
  document.querySelector("#incident").hidden = true;
  document.querySelector("#clock").textContent = "Ожидание запуска";
  const machine = catalog.find(item => String(item.id) === machineSelect.value);
  fieldSelect.replaceChildren(...machine.fields.map(field => new Option(field.name, field.id)));
  equipmentView.mount(machine,selectField);
  selectField(fieldSelect.value);
  if (running) start();
}

fetch("/api/catalog").then(response => response.json()).then(items => {
  catalog = items;
  setupOverview();
  machineSelect.replaceChildren(...catalog.map(machine => new Option(machine.name, machine.id)));
  fillFields();
});
machineSelect.addEventListener("change", fillFields);
document.querySelector("#start").addEventListener("click", start);
document.querySelector("#stop").addEventListener("click", () => stop());
window.addEventListener("resize", fitCanvas);
fitCanvas();

function setupOverview() {
  const fleet = document.querySelector("#fleet");
  const totals = document.querySelector("#totals");
  const cards = catalog.map(machine => {
    const card = document.createElement("button");
    card.dataset.machine = machine.id;
    card.innerHTML = `<strong></strong><small></small><div class="reading">${equipmentView.miniature(machine.kind)}<span></span></div>`;
    card.querySelector("strong").textContent = machine.name;
    fleet.append(card);
    const status = card.querySelector("small"), reason = card.querySelector("span");
    let target;
    card.onclick = () => {
      if (machineSelect.value !== String(machine.id)) {
        machineSelect.value = machine.id;
        fillFields();
      }
      if (!source) start();
      if (target && machine.fields.some(f => f.id === target)) selectField(target);
      const detail = document.querySelector("#detail");
      detail.focus({preventScroll:true});
      detail.scrollIntoView();
    };
    return snapshot => {
      const current = snapshot[machine.id];
      const diagnosis = current?.diagnosis;
      const state = !current ? "offline" : diagnosis ? "fault" : current.fields.length ? "warning" : "normal";
      target = diagnosis?.evidence?.[0]?.slice(1) || current?.fields[0];
      const name = machine.fields.find(f => f.id === target)?.name;
      const text = diagnosis?.title || (state === "offline" ? "Нет свежих данных" :
        state === "warning" ? `${name || "Отклонение"} · причина не определена` : "Отклонений нет");
      if (card.dataset.state !== state || reason.textContent !== text) {
        card.dataset.state = state;
        status.textContent = {offline:"Нет связи",normal:"Норма",warning:"Сигнал",fault:"Авария"}[state];
        reason.textContent = text;
      }
      return state;
    };
  });
  function render(snapshot) {
    const counts = {normal:0, fault:0, warning:0, offline:0};
    for (const update of cards) counts[update(snapshot)]++;
    const text = `Аварии: ${counts.fault} · Сигналы: ${counts.warning} · Норма: ${counts.normal} · Без данных: ${counts.offline}`;
    if (totals.textContent !== text) totals.textContent = text;
  }
  render({});
  const overview = new EventSource("/api/overview");
  let last = Date.now();
  overview.onmessage = event => { last = Date.now(); render(JSON.parse(event.data)); };
  overview.onerror = () => render({});
  setInterval(() => { if (Date.now()-last > 4000) render({}); },1000);
  document.querySelector("#back").onclick = () => {
    document.querySelector("#overview").scrollIntoView();
    fleet.querySelector(`[data-machine="${machineSelect.value}"]`)?.focus({preventScroll:true});
  };
}
