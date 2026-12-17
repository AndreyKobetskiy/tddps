"use strict";

(() => {
  function element(tag, text, attributes = {}) {
    const node = document.createElement(tag);
    if (text !== null && text !== undefined) node.textContent = text;
    Object.entries(attributes).forEach(([name, value]) => node.setAttribute(name, value));
    return node;
  }

  function button(text, action) {
    const node = element("button", text, { type: "button" });
    node.addEventListener("click", action);
    return node;
  }

  function select(entries, selected, title, action) {
    const node = element("select", null, { "aria-label": title });
    for (const [value, label] of entries) node.append(element("option", label, { value }));
    node.value = selected;
    node.addEventListener("change", () => action(node.value));
    return node;
  }

  function label(title, input) {
    const node = element("label", title);
    node.append(input);
    return node;
  }

  function panel(title) {
    const node = element("section", null, { class: "panel" });
    if (title) node.append(element("h3", title));
    return node;
  }

  window.TelemetryUI = { element, button, select, label, panel };
})();
