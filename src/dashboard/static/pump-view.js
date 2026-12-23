"use strict";
// Both views share equipmentView's samples, alarm state and selection callback.
const pumpView = (() => {
  const group = document.querySelector("#pump-views");
  const [flat, spatial] = group.querySelectorAll("button");
  const svg = document.querySelector("#illustration");
  const scene = document.querySelector("#pump-scene");
  const viewport = document.querySelector("#pump-viewport");
  const message = document.querySelector("#pump-message");
  const parts = [
    ["inlet", "Вход", ["inlet_pressure_bar"]],
    ["rotor", "Ротор", ["impeller_speed_rpm", "vibration_mm_s"]],
    ["housing", "Корпус", ["fluid_temp_c"]],
    ["outlet", "Выход", ["outlet_pressure_bar", "flow_l_min"]],
    // The reference GLB has no motor geometry.
    ["motor", "Двигатель", ["motor_temp_c", "power_kw"]]
  ];
  const buttons = new Map();
  let sensors, choose, show, hide, viewer, pending, selected;
  function target(part) {
    const ids = parts.find(([key]) => key === part)[2];
    const candidates = ids.map(id => sensors.get(id)).filter(Boolean);
    return candidates.sort((a,b) => b.status-a.status ||
      Number(b.field.id === selected)-Number(a.field.id === selected))[0];
  }
  function inspect(part, click) {
    if (scene.hidden) return;
    if (!part) { hide(); return; }
    const sensor = target(part);
    if (!sensor) return;
    if (click) choose(sensor.field.id);
    show(sensor, buttons.get(part));
  }
  for (const [key, label] of parts) {
    const button = document.createElement("button");
    button.dataset.part = key;
    button.textContent = label;
    button.onmouseenter = button.onfocus = () => inspect(key, false);
    button.onmouseleave = button.onblur = () => hide();
    button.onclick = () => inspect(key, true);
    button.onkeydown = e => { if (e.key === "Escape") hide(); };
    buttons.set(key, button);
    document.querySelector("#pump-parts").append(button);
  }

  function refresh(field) {
    selected = field;
    if (scene.hidden || !viewer) return;
    const levels = {};
    for (const [part, , ids] of parts) {
      const button = buttons.get(part);
      const sensor = target(part);
      levels[part] = sensor?.status || 0;
      button.dataset.status = levels[part];
      button.disabled = !sensor;
      button.setAttribute("aria-pressed", String(ids.includes(field)));
    }
    const speed = sensors.get("impeller_speed_rpm");
    viewer.telemetry(speed?.status ? Math.max(0, speed.samples.at(-1).v) : 0, levels);
  }
  function switchView(use3d) {
    hide();
    svg.hidden = use3d;
    scene.hidden = !use3d;
    flat.setAttribute("aria-pressed", String(!use3d));
    spatial.setAttribute("aria-pressed", String(use3d));
    message.hidden = true;
    viewer?.setVisible(use3d);
    refresh(selected);
  }
  flat.onclick = () => switchView(false);
  spatial.onclick = async () => {
    if (viewer) { switchView(true); return; }
    if (pending) return;
    pending = true;
    message.textContent = "Загрузка 3D-модели…";
    message.hidden = false;
    try {
      const {createViewer} = await import("/pump-cad/viewer.js");
      viewer = await createViewer(viewport, inspect, {live:true});
      if (!group.hidden && !message.hidden) switchView(true);
    } catch (error) {
      console.warn("Pump CAD:", error);
      viewport.replaceChildren();
      if (!group.hidden && !message.hidden) {
        message.textContent = "3D недоступно. Проверьте поддержку WebGL 2 и загрузку модели. Схема 2D остаётся доступной.";
      }
    } finally {
      pending = false;
    }
  };
  function mount(kind, data, onChoose, onShow, onHide) {
    sensors = data; choose = onChoose; show = onShow; hide = onHide;
    group.hidden = kind !== "pump";
    switchView(false);
  }
  return {mount, refresh};
})();
