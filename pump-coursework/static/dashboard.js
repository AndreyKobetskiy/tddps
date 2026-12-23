import {createViewer} from "./viewer.js";

const parts = {
  inlet: ["Вход", ["inlet_kpa", "flow_lpm"]],
  housing: ["Корпус", ["inlet_kpa", "outlet_kpa", "delta_kpa"]],
  rotor: ["Ротор", ["rpm", "delta_kpa", "hydraulic_w", "head_loss_pct"]],
  outlet: ["Выход", ["outlet_kpa", "flow_lpm"]],
};
const metrics = {
  rpm: ["Обороты", "об/мин", 0],
  flow_lpm: ["Расход", "л/мин", 2],
  inlet_kpa: ["Давление на входе", "кПа", 2],
  outlet_kpa: ["Давление на выходе", "кПа", 2],
  delta_kpa: ["Перепад давления", "кПа", 2],
  hydraulic_w: ["Гидравлическая мощность", "Вт", 2],
  head_loss_pct: ["Снижение напора", "%", 1],
};
const chartScales = {rpm: 4000, flow_lpm: 8, delta_kpa: 60};
const chartColors = {rpm: "#29748f", flow_lpm: "#0f8373", delta_kpa: "#af6b15"};
const history = [];
const charts = [...document.querySelectorAll("canvas[data-series]")];
const buttons = [...document.querySelectorAll("button[data-part]")];
const connection = document.querySelector("#connection");
const speed = document.querySelector("#speed");
const valve = document.querySelector("#valve");
const power = document.querySelector("#power");
const throttle = document.querySelector("#throttle");
const demoButton = document.querySelector("#demo");
const damageButton = document.querySelector("#damage");
const demoState = document.querySelector("#demo-state");
const demoPhase = document.querySelector("#demo-phase");
const demoProgress = document.querySelector("#demo-progress");
const faultStatus = document.querySelector("#fault-status");
const glass = document.querySelector("#glass");
const readouts = new Map();
const emptyFrame = {};
const manual = {enabled: false, speed: speed.valueAsNumber, valve: valve.valueAsNumber, damaged: false};
let snapshot = emptyFrame;
let demo = false;
let active = "rotor";
let socket;
let viewer;

const number = (value, digits = 2) => value.toLocaleString("ru-RU", {maximumFractionDigits: digits});

function showPart(id) {
  active = id;
  const [title, fields] = parts[id];
  document.querySelector("#part-title").textContent = title;
  const list = document.querySelector("#metrics");
  list.replaceChildren();
  readouts.clear();
  for (const key of fields) {
    const row = document.createElement("div");
    const name = document.createElement("dt");
    const value = document.createElement("dd");
    row.className = "metric";
    name.textContent = metrics[key][0];
    row.append(name, value);
    list.append(row);
    readouts.set(key, value);
  }
  for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.part === id));
  viewer?.select(id);
  renderMetrics();
}

function renderMetrics() {
  for (const [key, node] of readouts) {
    const [, unit, digits] = metrics[key];
    const value = snapshot[key];
    node.textContent = Number.isFinite(value) ? `${number(value, digits)} ${unit}` : "—";
  }
}

function updateControls() {
  const phase = demo ? snapshot.demo : null;
  const connected = socket?.readyState === WebSocket.OPEN;
  demoButton.disabled = !connected;
  for (const control of [speed, valve, power, throttle, damageButton]) control.disabled = !connected || demo;
  speed.value = phase?.speed ?? manual.speed;
  valve.value = phase?.valve ?? manual.valve;
  document.querySelector("#speed-value").value = `${number(speed.valueAsNumber, 0)} об/мин`;
  const actual = snapshot.valve_pct;
  document.querySelector("#valve-value").value = Number.isFinite(actual)
    ? `${valve.value}% / ${number(actual, 0)}% факт.` : `${valve.value}%`;
  power.textContent = manual.enabled ? "Остановить" : "Запустить";
  throttle.textContent = manual.valve > 45 ? "Прикрыть клапан" : "Открыть клапан";
  demoButton.textContent = demo ? "Остановить автоцикл" : "Запустить автоцикл";
  demoButton.setAttribute("aria-pressed", String(demo));
  damageButton.textContent = manual.damaged ? "Сбросить поломку" : "Вызвать поломку";
  damageButton.setAttribute("aria-pressed", String(manual.damaged));
  demoState.hidden = !phase;
  if (phase) {
    const label = `Цикл ${phase.cycle} · ${phase.title}`;
    if (demoPhase.textContent !== label) demoPhase.textContent = label;
    demoProgress.max = phase.duration_s;
    demoProgress.value = phase.elapsed_s;
  }
  faultStatus.hidden = !snapshot.damaged && !(snapshot.head_loss_pct >= .5);
  if (!faultStatus.hidden) {
    const label = `Повреждение рабочего колеса · снижение напора ${number(snapshot.head_loss_pct, 0)}%`;
    if (faultStatus.textContent !== label) faultStatus.textContent = label;
  }
}

function sendControls() {
  updateControls();
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({...manual, demo}));
  }
}

function plot(canvas) {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const key = canvas.dataset.series;
  const limit = chartScales[key];
  const left = 32, bottom = height - 19, right = width - 8, top = 7;
  const y = value => bottom - (bottom - top) * value / limit;
  const end = Math.max(20, history.at(-1)?.time_s || 0);
  const x = time => left + (right - left) * (time - end + 20) / 20;
  ctx.font = "10px Segoe UI, sans-serif";
  ctx.strokeStyle = "#dbe6e7";
  ctx.fillStyle = "#526771";
  for (const value of [0, limit / 2, limit]) {
    ctx.beginPath();
    ctx.moveTo(left, y(value));
    ctx.lineTo(right, y(value));
    ctx.stroke();
    ctx.fillText(String(value), 1, y(value) + 4);
  }
  ctx.fillText(number(end - 20, 0) + " с", left, height - 3);
  ctx.textAlign = "right";
  ctx.fillText(number(end, 0) + " с", right, height - 3);
  ctx.textAlign = "left";
  ctx.save();
  ctx.beginPath();
  ctx.rect(left, top, right - left, bottom - top + 1);
  ctx.clip();
  ctx.strokeStyle = chartColors[key];
  ctx.lineWidth = 2;
  ctx.beginPath();
  history.forEach((point, index) => {
    if (index === 0) ctx.moveTo(x(point.time_s), y(point[key]));
    else ctx.lineTo(x(point.time_s), y(point[key]));
  });
  ctx.stroke();
  ctx.restore();
}

function connect() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  socket = new WebSocket(`${protocol}//${location.host}/stream`);
  socket.addEventListener("open", () => {
    history.length = 0;
    connection.dataset.online = "true";
    sendControls();
  });
  socket.addEventListener("message", event => {
    snapshot = JSON.parse(event.data);
    connection.textContent = snapshot.extrapolated
      ? "Модель подключена · экстраполяция характеристики"
      : "Модель подключена";
    history.push(snapshot);
    if (history.length > 420) history.shift();
    viewer?.setState(snapshot.rpm, snapshot.damage);
    updateControls();
    renderMetrics();
    charts.forEach(plot);
  });
  socket.addEventListener("close", () => {
    snapshot = emptyFrame;
    connection.textContent = "Переподключение…";
    connection.dataset.online = "false";
    viewer?.setState(0, 0);
    updateControls();
    renderMetrics();
    setTimeout(connect, 1000);
  });
}

for (const button of buttons) button.addEventListener("click", () => showPart(button.dataset.part));
speed.addEventListener("input", () => {
  manual.speed = speed.valueAsNumber;
  sendControls();
});
valve.addEventListener("input", () => {
  manual.valve = valve.valueAsNumber;
  sendControls();
});
power.addEventListener("click", () => {
  manual.enabled = !manual.enabled;
  sendControls();
});
throttle.addEventListener("click", () => {
  manual.valve = manual.valve > 45 ? 35 : 80;
  sendControls();
});
damageButton.addEventListener("click", () => {
  manual.damaged = !manual.damaged;
  sendControls();
});
demoButton.addEventListener("click", () => {
  demo = !demo;
  manual.enabled = false;
  manual.damaged = false;
  sendControls();
});
glass.addEventListener("change", () => viewer?.setGlass(glass.checked));
const plotResize = new ResizeObserver(() => charts.forEach(plot));
charts.forEach(canvas => plotResize.observe(canvas));
showPart(active);
updateControls();
connect();

const status = document.querySelector("#scene-status");
createViewer(document.querySelector("#viewport"), showPart).then(result => {
  viewer = result;
  viewer.select(active);
  viewer.setGlass(glass.checked);
  viewer.setState(snapshot.rpm || 0, snapshot.damage || 0);
  status.hidden = true;
}).catch(error => {
  status.textContent = "3D-модель недоступна в этом браузере.";
  console.error(error);
});

async function showReference() {
  const body = document.querySelector("#reference-points");
  try {
    const response = await fetch("/api/reference");
    if (!response.ok) throw new Error(response.statusText);
    for (const point of await response.json()) {
      const row = document.createElement("tr");
      for (const value of [point.purpose, number(point.rpm, 0), number(point.flow_lpm),
                          number(point.measured_mmhg), number(point.predicted_mmhg),
                          `${number(point.error_pct)}%`]) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.append(cell);
      }
      body.append(row);
    }
  } catch {
    const cell = body.insertRow().insertCell();
    cell.colSpan = 6;
    cell.textContent = "Не удалось получить контрольные точки.";
  }
}
showReference();
