import { t } from "./i18n.js";
const paths = {
  plus: "M12 5v14M5 12h14",
  close: "m6 6 12 12M18 6 6 18",
  left: "m14 6-6 6 6 6",
  right: "m10 6 6 6-6 6",
  up: "m6 14 6-6 6 6",
  down: "m6 10 6 6 6-6",
  upload: "M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  save: "M4 3h13l4 4v14H3V3zm3 0v6h9V3M7 21v-8h10v8",
  print: "M7 8V3h10v5M7 17H3V9h18v8h-4M7 14h10v7H7zM17 11h1",
  folder: "M3 6h7l2 3h9v11H3z",
  "folder-open":
    "M3 17V6a2 2 0 0 1 2-2h4l2.5 3H17a2 2 0 0 1 2 2v1M5 20a2 2 0 0 1-1.9-2.6l1.8-6A2 2 0 0 1 6.8 10h13.1a1.5 1.5 0 0 1 1.4 2l-2.1 6.6a2 2 0 0 1-1.9 1.4Z",
  book: "M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3zM12 6v14",
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 8 0 0 1 16 0",
  info: "M5 3h10l4 4v14H5zM14 3v5h5M8 12h8M8 16h6",
  list: "M4 5h3v3H4zm6 1h10M4 11h3v3H4zm6 1h10M4 17h3v3H4zm6 1h10",
  text: "M4 5h16M4 10h16M4 15h12M4 20h9",
  image: "M3 3h18v18H3zM4 18l5-6 4 4 3-4 4 6M9 8h.01",
  style: "M4 5h16v6H4zM6 15h5v5H6zm8 0h4v5h-4z",
  sliders: "M3 6h5m4 0h9M8 3v6M3 17h10m4 0h4M15 14v6",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5m-4-14-2 18",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12m13 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  refresh: "M20 10a8 8 0 1 0-1 7M20 4v6h-6",
  copy: "M8 8h12v13H8zM4 16H3V3h13v2",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  check: "m4 12 5 5L20 6",
  users:
    "M14 8a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0M3 20a7.5 7.5 0 0 1 15 0M17 5a3 3 0 0 1 0 6m2 3a6 6 0 0 1 3 6",
};
export function icons(root = document) {
  for (const node of root.querySelectorAll("i[data-icon]:empty")) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", paths[node.dataset.icon] || paths.info);
    svg.append(path);
    node.append(svg);
  }
}
export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "class") node.className = value;
    else if (key in node && !key.startsWith("aria")) node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((v) => v !== undefined && v !== null));
  return node;
}
export const icon = (name) => el("i", { "data-icon": name });
export const btn = (label, fn, symbol, cls = "btn") =>
  el(
    "button",
    {
      type: "button",
      class: cls,
      onclick: fn,
      title: label,
      "aria-label": label,
    },
    symbol ? icon(symbol) : null,
    cls === "icon-button" ? null : label,
  );
export const panel = (...children) =>
  el("div", { class: "panel" }, ...children);
export const fields = (...children) =>
  el("div", { class: "fields" }, ...children);
export function field(label, value, set, options = {}) {
  const {
    type = "text",
    wide = false,
    choices,
    placeholder = "",
    rows = 3,
    min,
    max,
    step,
  } = options;
  let input;
  if (choices) {
    input = el(
      "select",
      {},
      ...choices.map((item) => {
        const [v, text] = Array.isArray(item) ? item : [item, item];
        return el("option", { value: v }, text);
      }),
    );
    input.value = value ?? "";
    input.addEventListener("change", () => set(input.value));
  } else {
    input =
      type === "area"
        ? el("textarea", { rows, placeholder })
        : el("input", { type, placeholder, min, max, step });
    input.value = value ?? "";
    input.addEventListener("input", () =>
      set(
        type === "number"
          ? input.value === ""
            ? null
            : input.valueAsNumber
          : input.value,
      ),
    );
  }
  input.setAttribute("aria-label", label);
  return el(
    "label",
    { class: "field" + (wide ? " wide" : "") },
    el("span", {}, label),
    input,
  );
}
export const check = (label, value, set) =>
  el(
    "label",
    { class: "check" },
    el("input", {
      type: "checkbox",
      checked: !!value,
      onchange: (e) => set(e.target.checked),
    }),
    label,
  );
export const section = (title, ...children) =>
  el(
    "details",
    { class: "editor-box" },
    el("summary", {}, title),
    el("div", { class: "section-body" }, ...children),
  );
export const heading = (title, symbol) =>
  el("h3", {}, symbol ? icon(symbol) : null, title);
export function assign(object, key, value) {
  if (value === null || value === "") delete object[key];
  else
    Object.defineProperty(object, key, {
      value,
      writable: true,
      enumerable: true,
      configurable: true,
    });
}
export function saveFile(blob, name) {
  const url = URL.createObjectURL(blob),
    a = el("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function readBase64(file) {
  return new Promise((ok, bad) => {
    const reader = new FileReader();
    reader.onload = () => ok(reader.result.split(",")[1]);
    reader.onerror = () => bad(Error(t("Could not read the image.")));
    reader.readAsDataURL(file);
  });
}
