"use strict";

const parts = {
  inlet: ["Вход", ["inlet_pressure_bar", "flow_l_min"]],
  impeller: ["Рабочее колесо", ["impeller_speed_rpm", "head_m", "flow_l_min"]],
  outlet: ["Выход", ["outlet_pressure_bar", "flow_l_min"]],
  motor: ["Двигатель", ["impeller_speed_rpm", "power_kw"]],
};
const metrics = {
  inlet_pressure_bar: ["Давление на входе", "бар (изб.)", 2],
  outlet_pressure_bar: ["Давление на выходе", "бар (изб.)", 2],
  flow_l_min: ["Расход", "л/мин", 1],
  impeller_speed_rpm: ["Обороты", "об/мин", 0],
  head_m: ["Напор", "м", 2],
  power_kw: ["Потребляемая мощность", "кВт", 3],
};

const zones = [...document.querySelectorAll(".zone")];
const metricList = document.querySelector("#metrics");
const partTitle = document.querySelector("#part-title");
const connection = document.querySelector("#connection");
const speed = document.querySelector("#speed");
const resistance = document.querySelector("#resistance");
const motor = document.querySelector("#motor");
const readouts = new Map();
let snapshot = {};
let socket;
let running = true;

const format = (value, digits) => value.toLocaleString("ru-RU", {maximumFractionDigits: digits});

function renderMetrics() {
  for (const [id, node] of readouts) {
    const [, unit, digits] = metrics[id];
    const value = snapshot[id];
    node.textContent = Number.isFinite(value) ? `${format(value, digits)} ${unit}` : "—";
  }
}

function selectPart(id) {
  const [title, fields] = parts[id];
  partTitle.textContent = title;
  readouts.clear();
  metricList.replaceChildren();
  for (const field of fields) {
    const line = document.createElement("div");
    const label = document.createElement("dt");
    const value = document.createElement("dd");
    line.className = "metric";
    label.textContent = metrics[field][0];
    readouts.set(field, value);
    line.append(label, value);
    metricList.append(line);
  }
  for (const zone of zones) {
    zone.setAttribute("aria-pressed", String(zone.dataset.part === id));
  }
  renderMetrics();
}

function sendControls() {
  document.querySelector("#speed-label").value = `${format(speed.valueAsNumber, 0)} об/мин`;
  document.querySelector("#resistance-label").value = `×${format(resistance.valueAsNumber, 1)}`;
  motor.textContent = running ? "Остановить насос" : "Запустить насос";
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({running, rpm: speed.valueAsNumber, resistance: resistance.valueAsNumber}));
  }
}

function connect() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  socket = new WebSocket(`${protocol}//${location.host}/stream`);
  socket.addEventListener("open", () => {
    connection.textContent = "Модель подключена";
    motor.disabled = false;
    sendControls();
  });
  socket.addEventListener("message", event => {
    snapshot = JSON.parse(event.data);
    renderMetrics();
  });
  socket.addEventListener("close", () => {
    connection.textContent = "Переподключение…";
    motor.disabled = true;
    snapshot = {};
    renderMetrics();
    setTimeout(connect, 1000);
  });
}

document.querySelector("#illustration").innerHTML = equipmentView.miniature("pump");
for (const zone of zones) {
  const choose = () => selectPart(zone.dataset.part);
  zone.addEventListener("pointerenter", choose);
  zone.addEventListener("focus", choose);
  zone.addEventListener("click", choose);
}
for (const input of [speed, resistance]) input.addEventListener("input", sendControls);
motor.addEventListener("click", () => {
  running = !running;
  sendControls();
});
selectPart("impeller");
sendControls();
connect();
