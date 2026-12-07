import { t } from "./i18n.js";
import { el } from "./ui.js";

const formats = () => [
  ["bold", t("Bold"), "B", "**", "b"],
  ["italic", t("Italic"), "I", "*", "i"],
  ["underline", t("Underline"), "U", "<u>", "u"],
  ["strike", t("Strikethrough"), "S", "~~", "shift+x"],
  ["code", t("Inline code"), "</>", "`", "e"],
  ["block", t("Code block"), "{ }", "```", "shift+c"],
  ["math", t("Inline equation"), "ƒx", "$", "shift+m"],
];

function fenceFor(text, minimum) {
  let length = minimum;
  for (const run of text.matchAll(/`+/g))
    length = Math.max(length, run[0].length + 1);
  return "`".repeat(length);
}

// Return one edit and the selection to restore. Both views edit identical Markdown offsets.
function formatText(text, from, to, kind, marker) {
  if (kind === "block") {
    from = text.slice(0, from).lastIndexOf("\n") + 1;
    const end = text.indexOf("\n", Math.max(from, to - 1));
    to = end < 0 ? text.length : end;
  }
  let picked = text.slice(from, to);
  let open = marker,
    close = kind === "underline" ? "</u>" : marker;
  if (kind === "block") {
    const entire = /^(`{3,}|~{3,})[^\n]*\n([\s\S]*)\n\1$/.exec(picked);
    if (entire) return [from, to, entire[2], from, from + entire[2].length];
    const before = /(?:^|\n)(`{3,}|~{3,})[^\n]*\n$/.exec(text.slice(0, from));
    if (before && text.slice(to).startsWith("\n" + before[1])) {
      const start = from - before[0].trimStart().length;
      return [
        start,
        to + before[1].length + 1,
        picked,
        start,
        start + picked.length,
      ];
    }
    const fence = fenceFor(picked, 3);
    open = fence + "\n";
    close = "\n" + fence;
  } else {
    if (
      picked.length >= open.length + close.length &&
      picked.startsWith(open) &&
      picked.endsWith(close)
    ) {
      const inner = picked.slice(open.length, -close.length);
      return [from, to, inner, from, from + inner.length];
    }
    if (
      from >= open.length &&
      text.slice(from - open.length, from) === open &&
      text.startsWith(close, to)
    ) {
      const start = from - open.length;
      return [start, to + close.length, picked, start, start + picked.length];
    }
    if (
      from === to &&
      from >= open.length &&
      text.startsWith(close, to) &&
      text.lastIndexOf(open, from - open.length) >= 0
    ) {
      return [from, to, "", to + close.length, to + close.length];
    }
    if (kind === "code" && picked.includes("`")) {
      const fence = fenceFor(picked, 1);
      open = fence + " ";
      close = " " + fence;
    } else if (picked.trim()) {
      from += picked.length - picked.trimStart().length;
      to -= picked.length - picked.trimEnd().length;
      picked = text.slice(from, to);
    }
  }
  const start = from + open.length;
  return [from, to, open + picked + close, start, start + picked.length];
}

class RichInput extends HTMLElement {
  constructor() {
    super();
    this.addEventListener("focusin", () => this.showTools());
    this.addEventListener("focusout", (event) => {
      if (!this.contains(event.relatedTarget)) this.hideTools();
    });
    this.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || this.palette.hidden) return;
      event.preventDefault();
      event.stopPropagation();
      if (this.palette.contains(event.target)) {
        if (this.view) this.view.focus();
        else this.querySelector("textarea").focus();
      }
      this.hideTools();
    });
    this.addEventListener("click", () => {
      if (this.contains(document.activeElement)) this.showTools();
    });
  }

  showTools() {
    const bar = this.palette;
    if (!bar.hidden) return;
    bar.hidden = false;
    if (!bar.showPopover) return;
    bar.showPopover();
    const viewport = window.visualViewport;
    const place = () => {
      const box = this.getBoundingClientRect();
      const left = viewport?.offsetLeft ?? 0,
        top = viewport?.offsetTop ?? 0;
      const right =
        left + (viewport?.width ?? document.documentElement.clientWidth);
      const bottom = top + (viewport?.height ?? window.innerHeight);
      const gap = 6;
      bar.style.maxWidth = Math.max(0, right - left - 2 * gap) + "px";
      const height = bar.offsetHeight;
      const below = bottom - box.bottom,
        above = box.top - top;
      const y =
        below >= height + 2 * gap || below >= above
          ? box.bottom + gap
          : box.top - height - gap;
      bar.style.top =
        Math.max(top + gap, Math.min(y, bottom - height - gap)) + "px";
      bar.style.left =
        Math.max(
          left + gap,
          Math.min(box.left, right - bar.offsetWidth - gap),
        ) + "px";
    };
    place();
    // Observe only the active field, including scrolls inside a table and the mobile keyboard.
    const events = new AbortController();
    const options = { signal: events.signal, passive: true };
    window.addEventListener("scroll", place, { ...options, capture: true });
    window.addEventListener("resize", place, options);
    viewport?.addEventListener("resize", place, options);
    viewport?.addEventListener("scroll", place, options);
    const size = new ResizeObserver(place);
    size.observe(this);
    size.observe(bar);
    const visibility = new IntersectionObserver(([entry]) => {
      bar.style.visibility = entry.isIntersecting ? "" : "hidden";
    });
    visibility.observe(this);
    this.stopTracking = () => {
      events.abort();
      size.disconnect();
      visibility.disconnect();
    };
  }

  hideTools() {
    if (!this.palette || this.palette.hidden) return;
    this.stopTracking?.();
    this.stopTracking = null;
    this.palette.hidePopover?.();
    this.palette.hidden = true;
    this.palette.style.visibility = "";
  }

  disconnectedCallback() {
    this.hideTools();
    this.view?.destroy();
    this.view = null;
  }
}
customElements.define("exam-rich-input", RichInput);

export function richField(
  label,
  value,
  set,
  { rows = 2, wide = false, compact = false } = {},
) {
  const root = el("exam-rich-input", {
    class: "rich-field" + (wide ? " wide" : "") + (compact ? " compact" : ""),
    role: "group",
    "aria-label": t("{label} editor", { label }),
  });
  const source = el("textarea", {
    rows,
    "aria-label": label,
    value: value ?? "",
    oninput: () => set(source.value),
  });
  const host = el("div", { class: "rich-surface", hidden: true });
  const error = el("p", { class: "error", role: "alert", hidden: true });
  const actions = el("div", {
    class: "rich-tools",
    role: "group",
    "aria-label": t("Formatting"),
  });
  const commands = new Map();
  for (const [kind, name, glyph, marker, key] of formats()) {
    const apply = () => {
      const { from, to } = root.view?.selection() ?? {
        from: source.selectionStart,
        to: source.selectionEnd,
      };
      const edit = formatText(source.value, from, to, kind, marker);
      if (root.view) root.view.replace(...edit);
      else {
        const [start, end, insert, anchor, head] = edit;
        source.focus();
        if (source.value.slice(start, end) !== insert) {
          source.setSelectionRange(start, end);
          // Native insertion joins the textarea's undo history and emits input.
          if (!document.execCommand("insertText", false, insert)) {
            source.setRangeText(insert, start, end);
            set(source.value);
          }
        }
        source.setSelectionRange(anchor, head);
      }
    };
    commands.set(key, apply);
    const mod = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl+";
    const title =
      name +
      " (" +
      mod +
      key.replace("shift+", "Shift+").replace(/.$/, (s) => s.toUpperCase()) +
      ")";
    actions.append(
      el(
        "button",
        {
          type: "button",
          class: "tool-" + kind,
          title,
          "aria-label": name,
          onmousedown: (e) => e.preventDefault(),
          onclick: apply,
        },
        glyph,
      ),
    );
  }
  root.addEventListener(
    "keydown",
    (e) => {
      if (
        (!e.ctrlKey && !e.metaKey) ||
        e.altKey ||
        e.isComposing ||
        !(e.target === source || host.contains(e.target))
      )
        return;
      const prefix = e.shiftKey ? "shift+" : "";
      const command =
        commands.get(prefix + e.key.toLowerCase()) ??
        commands.get(prefix + e.code.replace(/^Key/, "").toLowerCase());
      if (command) {
        e.preventDefault();
        e.stopPropagation();
        command();
      }
    },
    true,
  );

  const rawButton = el(
    "button",
    { type: "button", "aria-pressed": "true", onclick: rawMode },
    t("Source"),
  );
  const styleButton = el(
    "button",
    { type: "button", "aria-pressed": "false", onclick: styleMode },
    t("Styled"),
  );
  function display(styled) {
    source.hidden = styled;
    host.hidden = !styled;
    rawButton.setAttribute("aria-pressed", String(!styled));
    styleButton.setAttribute("aria-pressed", String(styled));
    root.classList.toggle("is-styled", styled);
  }
  async function styleMode(focus = true, previousSelection = null) {
    if (root.view) {
      root.view.focus();
      return;
    }
    styleButton.disabled = true;
    try {
      const { createEditor } = await import("./styled-editor.js");
      if (!root.isConnected) return;
      display(true);
      source.removeAttribute("aria-label");
      const selection = previousSelection ?? {
        anchor: source.selectionStart,
        head: source.selectionEnd,
      };
      root.view = createEditor(host, source.value, selection, label, (text) => {
        source.value = text;
        set(text);
      });
      error.hidden = true;
      if (focus) root.view.focus();
    } catch {
      display(false);
      source.setAttribute("aria-label", label);
      error.textContent = t("Could not open the styled editor. Try again.");
      error.hidden = false;
    } finally {
      styleButton.disabled = false;
    }
  }
  root.restoreStyled = (selection) => styleMode(false, selection);
  function rawMode() {
    const selection = root.view?.selection();
    root.view?.destroy();
    root.view = null;
    display(false);
    source.setAttribute("aria-label", label);
    source.focus();
    if (selection) source.setSelectionRange(selection.from, selection.to);
  }
  const modes = el("div", { class: "segments" }, rawButton, styleButton);
  root.palette = el(
    "div",
    { class: "format-palette", popover: "manual", hidden: true },
    compact ? modes : null,
    actions,
  );
  if (!compact) {
    root.append(
      el("div", { class: "rich-heading" }, el("span", { class: "field-label" }, label), modes),
    );
  }
  root.append(source, host, root.palette, error);
  return root;
}
