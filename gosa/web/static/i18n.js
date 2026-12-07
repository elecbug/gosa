const korean = JSON.parse(document.getElementById("ui-messages").textContent);

export function t(message, values = {}) {
  const template =
    document.documentElement.lang === "ko" ? korean[message] : message;
  return template.replace(/\{(\w+)\}/g, (_, key) => String(values[key]));
}

export function setLanguage(language) {
  document.documentElement.lang = language === "en" ? "en" : "ko";
  for (const node of document.querySelectorAll("[data-ui]")) {
    node.textContent = t(node.dataset.ui);
  }
  for (const attr of ["title", "aria-label", "alt"]) {
    for (const node of document.querySelectorAll("[data-ui-" + attr + "]")) {
      node.setAttribute(attr, t(node.getAttribute("data-ui-" + attr)));
    }
  }
}
