"use strict";

const machineSelect = document.querySelector("#machine");
const fieldSelect = document.querySelector("#field");
const connection = document.querySelector("#connection");
const canvas = document.querySelector("#chart");
const ctx = canvas.getContext("2d");
const points = [];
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
  const values = points.flatMap(point => [point.ref, ...Object.values(point.readings)])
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
  renderLegend(observers);
  ctx.save(); ctx.beginPath(); ctx.rect(left, top, right - left, bottom - top); ctx.clip();
  for (let i = 0; i < points.length; i++) for (const event of points[i].events) {
    const value = numeric(event.value);
    if (!Number.isFinite(value)) continue;
    ctx.fillStyle = "#fff"; ctx.strokeStyle = "#c65339"; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(x(i), y(value), 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  }
  ctx.restore();
}

function renderLegend(observers) {
  const legend = document.querySelector("#legend");
  const key = observers.join(",");
  if (legend.dataset.observers === key) return;
  legend.dataset.observers = key;
  const item = (name, color) => {
    const entry = document.createElement("span"); entry.className = "legend-item";
    const swatch = document.createElement("i"); swatch.className = "legend-swatch";
    swatch.style.setProperty("--swatch", color);
    entry.append(swatch, document.createTextNode(name)); return entry;
  };
  legend.replaceChildren(item("Эталон", "#203942"), ...observers.map((id, index) =>
    item("Наблюдатель " + id, palette[index % palette.length])));
}

function start() {
  stop(); points.length = 0; draw();
  document.querySelector("#events").replaceChildren();
  document.querySelector("#event-count").textContent = "0";
  const machine = catalog.find(item => String(item.id) === machineSelect.value);
  const field = machine.fields.find(item => item.id === fieldSelect.value);
  activeCategories = field.categories || [];
  document.querySelector("#legend").dataset.observers = "";
  document.querySelector("#unit").textContent = field.unit || (activeCategories.length ? "режим" : "");
  const params = new URLSearchParams({ machine_id: machineSelect.value, field: fieldSelect.value });
  source = new EventSource("/api/stream?" + params);
  source.onopen = () => {
    connection.textContent = "Ожидание данных из MQTT…";
    connection.className = "connection waiting";
  };
  source.onmessage = message => {
    connection.textContent = "Данные поступают";
    connection.className = "connection live";
    const point = JSON.parse(message.data); points.push(point); if (points.length > 300) points.shift(); draw();
    document.querySelector("#clock").textContent = "Время: " + new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }).format((point.t - window.REPLAY_ORIGIN) / 1000) + " с";
    for (const event of point.events) {
      const item = document.createElement("li");
      item.textContent = `Наблюдатель ${event.observer} · ${event.pred ? "срабатывание детектора" : "внесено искажение"}`;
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

function fillFields() {
  const machine = catalog.find(item => String(item.id) === machineSelect.value);
  fieldSelect.replaceChildren(...machine.fields.map(field => new Option(field.name, field.id)));
}

fetch("/api/catalog").then(response => response.json()).then(items => {
  catalog = items;
  machineSelect.replaceChildren(...catalog.map(machine => new Option(machine.name, machine.id)));
  fillFields();
});
machineSelect.addEventListener("change", fillFields);
document.querySelector("#start").addEventListener("click", start);
document.querySelector("#stop").addEventListener("click", () => stop());
window.addEventListener("resize", fitCanvas);
fitCanvas();
