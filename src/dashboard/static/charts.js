"use strict";

const COLORS = ["#147bac", "#bc6725", "#6f56a3", "#32834f"];
const OUTCOMES = {
  tp: ["Совпадение", "#007b68"],
  fp: ["Ложное срабатывание", "#b44830"],
  fn: ["Пропуск", "#8751ae"],
  label: ["Внесённое искажение", "#8751ae"],
  unknown: ["Срабатывание без разметки", "#486483"],
};

function outcome(event, detector) {
  if (event.label === null) return "unknown";
  if (!event.pred) return detector ? "fn" : "label";
  return event.label ? "tp" : "fp";
}

function lowerBound(values, target) {
  let lo = 0;
  let hi = values.length;
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (values[mid] < target) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function lowerBoundMark(marks, target) {
  let lo = 0;
  let hi = marks.length;
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (marks[mid].event.t < target) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

function niceStep(span, count) {
  const scale = 10 ** Math.floor(Math.log10(span / count));
  return ([1, 2, 2.5, 5, 10].find(value => value >= span / count / scale) || 10) * scale;
}

function drawSymbol(ctx, x, y, status) {
  ctx.beginPath();
  if (status === "tp") {
    ctx.moveTo(x, y - 5);
    ctx.lineTo(x + 5, y);
    ctx.lineTo(x, y + 5);
    ctx.lineTo(x - 5, y);
    ctx.closePath();
  } else if (status === "fp" || status === "unknown") {
    ctx.rect(x - 4, y - 4, 8, 8);
  } else {
    ctx.moveTo(x - 4, y - 4);
    ctx.lineTo(x + 4, y + 4);
    ctx.moveTo(x + 4, y - 4);
    ctx.lineTo(x - 4, y + 4);
  }
  ctx.strokeStyle = OUTCOMES[status][1];
  ctx.lineWidth = 1.8;
  ctx.stroke();
}

function chart(root, field, segments, tracks, events, options) {
  const canvas = root.querySelector("canvas");
  const tip = root.querySelector(".tooltip");
  tip.hidden = true;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const pixelRatio = window.devicePixelRatio || 1;
  canvas.width = width * pixelRatio;
  canvas.height = height * pixelRatio;
  const ctx = canvas.getContext("2d");
  ctx.scale(pixelRatio, pixelRatio);
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, width, height);
  if (!width || !height) return;

  const categorical = field.categories.length > 0;
  const { residual, start, end, origin, detector } = options;
  const categories = residual ? ["Совпадает", "Различается"] : field.categories;
  const transform = (reading, reference) => {
    if (reading === null || reading === undefined) return null;
    if (!residual) return reading;
    if (reference === null || reference === undefined) return null;
    return categorical ? Number(reading !== reference) : reading - reference;
  };
  const display = value => categorical ? categories[value] : number(value);
  let min = Infinity;
  let max = -Infinity;
  function include(value) {
    if (value !== null) {
      min = Math.min(min, value);
      max = Math.max(max, value);
    }
  }

  const paths = tracks.map(track => ({
    ...track,
    chunks: segments.flatMap(segment => {
      const fieldSeries = segment.series[field.id];
      const values = track.id === "ref" ? fieldSeries.ref : fieldSeries.obs[track.id];
      if (!values || segment.t.at(-1) < start || segment.t[0] > end) return [];
      const from = Math.max(0, lowerBound(segment.t, start) - 1);
      const to = Math.min(values.length, lowerBound(segment.t, end) + 1);
      const points = [];
      for (let i = from; i < to; i++) {
        const y = transform(values[i], fieldSeries.ref[i]);
        include(y);
        points.push([segment.t[i], y]);
      }
      return [points];
    }),
  }));
  const marks = events.filter(event => event.t >= start && event.t <= end)
    .map(event => ({ event, y: transform(event.v, event.ref) })).filter(mark => mark.y !== null);
  marks.forEach(mark => include(mark.y));

  if (residual || min === Infinity) include(0);
  if (categorical) {
    min = -.35;
    max = categories.length - .65;
  } else {
    const pad = (max - min) * .10 || Math.max(.001, Math.abs(min) * .02);
    min -= pad;
    max += pad;
  }

  const left = categorical ? (residual ? 98 : 105) : 73;
  const right = width - 14;
  const top = 10;
  const bottom = height - 33;
  const x = t => left + (t - start) / (end - start || 100) * (right - left);
  const y = v => bottom - (v - min) / (max - min) * (bottom - top);
  ctx.font = "11px Segoe UI, sans-serif";
  ctx.textBaseline = "middle";
  function grid(x1, y1, x2, y2, color = "#e0e9e9") {
    ctx.strokeStyle = color;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }
  const dy = niceStep(max - min, 5);
  const ys = categorical ? categories.map((_, i) => i) : [];
  if (!categorical) {
    for (let tick = Math.ceil(min / dy) * dy; tick <= max + dy * 1e-8; tick += dy) {
      ys.push(Math.abs(tick) < dy * 1e-8 ? 0 : tick);
    }
  }
  ys.forEach(tick => {
    grid(left, y(tick), right, y(tick), residual && tick === 0 ? "#9badb4" : undefined);
    ctx.fillStyle = "#456069";
    ctx.textAlign = "right";
    ctx.fillText(display(tick), left - 8, y(tick), left - 10);
  });
  const dt = niceStep(Math.max(.1, (end - start) / 1000), Math.max(2, Math.floor((right - left) / 102)));
  for (let tick = Math.ceil((start - origin) / 1000 / dt - 1e-8) * dt;
       origin + tick * 1000 <= end + .001; tick += dt) {
    const px = x(origin + tick * 1000);
    grid(px, top, px, bottom);
    ctx.fillStyle = "#456069";
    ctx.textAlign = "center";
    ctx.fillText(number(tick) + " с", px, bottom + 16);
  }
  grid(left, bottom, right, bottom, "#a9bec2");
  ctx.save();
  ctx.beginPath();
  ctx.rect(left - 1, top, right - left + 2, bottom - top + 1);
  ctx.clip();
  for (const track of paths) {
    ctx.strokeStyle = track.color;
    ctx.fillStyle = track.color;
    ctx.lineWidth = track.id === "ref" ? 1.8 : 1;
    for (const points of track.chunks) {
      if (track.id !== "ref") {
        ctx.globalAlpha = .68;
        for (const [t, reading] of points) {
          if (reading !== null) ctx.fillRect(x(t) - 1.3, y(reading) - 1.3, 2.6, 2.6);
        }
        ctx.globalAlpha = 1;
        continue;
      }
      ctx.beginPath();
      let previous = null;
      for (const [t, reading] of points) {
        if (reading !== null) {
          if (previous === null) ctx.moveTo(x(t), y(reading));
          else {
            if (categorical) ctx.lineTo(x(t), y(previous));
            ctx.lineTo(x(t), y(reading));
          }
          if (points.length === 1) ctx.fillRect(x(t) - 2, y(reading) - 2, 4, 4);
        }
        previous = reading;
      }
      ctx.stroke();
    }
  }
  for (const mark of marks) {
    drawSymbol(ctx, x(mark.event.t), y(mark.y), outcome(mark.event, detector));
  }
  ctx.restore();

  canvas.onpointerleave = () => { tip.hidden = true; };
  canvas.onpointermove = pointer => {
    if (pointer.offsetX < left || pointer.offsetX > right || pointer.offsetY > bottom) {
      tip.hidden = true;
      return;
    }
    let nearest = null;
    let distance = 10;
    const timePerPixel = (end - start) / (right - left);
    const first = lowerBoundMark(marks, start + (pointer.offsetX - left - 10) * timePerPixel);
    for (let i = first; i < marks.length; i++) {
      const mark = marks[i];
      if (mark.event.t > start + (pointer.offsetX - left + 10) * timePerPixel) break;
      const d = Math.hypot(pointer.offsetX - x(mark.event.t), pointer.offsetY - y(mark.y));
      if (d < distance) {
        nearest = mark;
        distance = d;
      }
    }
    const contents = [];
    if (nearest) {
      const { event } = nearest;
      contents.push(seconds(event.t) + " с · Наблюдатель " + event.o,
        OUTCOMES[outcome(event, detector)][0] + " · " + display(nearest.y));
      if (event.score !== null) contents.push("Оценка " + number(event.score));
    } else {
      const t = start + (pointer.offsetX - left) / (right - left) * (end - start);
      const segment = segments.find(item => t >= item.t[0] - 1 && t <= item.t.at(-1) + 1);
      if (segment) {
        let i = Math.min(segment.t.length - 1, lowerBound(segment.t, t));
        if (i && t - segment.t[i - 1] < segment.t[i] - t) i--;
        const fieldSeries = segment.series[field.id];
        contents.push(seconds(segment.t[i]) + " с");
        for (const track of tracks) {
          const values = track.id === "ref" ? fieldSeries.ref : fieldSeries.obs[track.id];
          const reading = transform(values?.[i], fieldSeries.ref[i]);
          if (reading !== null) contents.push(track.name + " · " + display(reading));
        }
      }
    }
    tip.replaceChildren(...contents.map(line => element("div", line)));
    tip.hidden = !contents.length;
    if (!tip.hidden) {
      tip.style.left = Math.max(0, Math.min(pointer.offsetX + 12, width - tip.offsetWidth)) + "px";
      tip.style.top = Math.max(0, pointer.offsetY - tip.offsetHeight - 8) + "px";
    }
  };
}
