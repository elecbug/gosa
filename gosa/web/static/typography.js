import { t } from "./i18n.js";
import { assign, btn, el, field, fields, heading } from "./ui.js";

// Keep the active element across form redraws and language changes, outside the stylesheet.
let role = "body";

function fontChoices(fonts, current) {
  const choices = [
    ["sans", t("Sans serif")],
    ["serif", t("Serif")],
    ["mono", t("Monospace")],
  ];
  if (role !== "body") choices.unshift(["body", t("Use body font")]);
  const preferred = ["Noto Sans CJK KR", "Noto Serif CJK KR", "Noto Sans Mono CJK KR"];
  for (const name of preferred) if (fonts.includes(name)) choices.push([name, name]);
  for (const name of fonts) if (!preferred.includes(name)) choices.push([name, name]);
  if (current && !choices.some(([name]) => name === current))
    choices.push([current, t("{name} (unavailable)", { name: current })]);
  return choices;
}

export function textStyles(c, labels) {
  const style = c.p.style;
  const names = {
    ...labels,
    question_info: t("Unit and difficulty"),
    question_number: t("Question number"),
    shared_passage: t("Shared passages"),
    code: t("Code"),
    choice_number: t("Choice number"),
    question_id: t("Question ID"),
    answer_label: t("Answer label"),
    answer: t("Model answer"),
    explanation: t("Explanation"),
    rubric: t("Scoring rubric"),
  };
  const groups = [
    [t("General"), ["body"]],
    [t("Header"), ["title", "organization", "date", "document_label", "exam_details", "candidate_fields", "instructions"]],
    [t("Questions"), ["section_title", "question_info", "question_number", "prompt", "points", "passage",
      "shared_passage", "blocks", "table", "code", "choice_number", "choices"]],
    [t("Teacher answer key"), ["question_id", "answer_label", "answer", "explanation", "rubric"]],
    [t("Footer"), ["footer_subject", "page_numbers"]],
  ];
  const attributes = ["font_family", "font_size_pt", "font_weight", "font_style", "tracking_pt", "font_color"];
  const panel = el("div", { class: "style-group" });
  const target = el("select", { "aria-label": t("Text element") },
    ...groups.map(([label, keys]) => el("optgroup", { label },
      ...keys.map((key) => el("option", { value: key }, names[key])))));
  target.value = role;
  target.onchange = () => {
    role = target.value;
    render();
  };

  function update(group, value) {
    const settings = style[group] ??= {};
    assign(settings, role, value);
    if (!Object.keys(settings).length) delete style[group];
  }
  const reset = btn(t("Reset this text style"), () => {
    for (const group of attributes) update(group, null);
    c.touch();
    render();
  }, "refresh");

  function render() {
    const value = (group) => style[group]?.[role] ?? c.defaults[group][role];
    const change = (group) => (v) => {
      update(group, v);
      reset.disabled = false;
      c.touch();
    };
    const select = (group, label, choices) => {
      if (c.defaults[group][role] == null) choices.unshift(["", t("Automatic")]);
      return field(label, value(group), (v) => change(group)(group === "font_weight" && v ? Number(v) : v), { choices });
    };
    const weights = [
      [100, "100"], [200, "200"], [300, "300"], [400, t("400 · Regular")], [500, "500"],
      [600, "600"], [700, t("700 · Bold")], [800, "800"], [900, "900"],
    ];
    const color = value("font_color");
    const custom = color?.startsWith("#");
    const palette = { ...c.defaults.colors, ...style.colors };
    const source = field(t("Text color"), custom ? "custom" : color, (v) => {
      const inherited = style.font_color?.body ?? "text";
      const base = color ?? (role === "choice_number" ? "accent" : inherited);
      change("font_color")(v === "custom" ? palette[base] ?? base : v);
      render();
    }, { choices: [
      ...(c.defaults.font_color[role] == null ? [["", t("Automatic")]] : []),
      ["text", labels.text], ["accent", labels.accent], ["muted", labels.muted], ["custom", t("Custom color")],
    ] });
    reset.disabled = !attributes.some((group) => Object.hasOwn(style[group] ?? {}, role));
    panel.replaceChildren(
      select("font_family", t("Font family"), fontChoices(c.fonts, value("font_family"))),
      fields(
        field(t("Font size (pt)"), value("font_size_pt"), change("font_size_pt"),
          { type: "number", min: 0, step: "any", placeholder: t("Automatic") }),
        select("font_weight", t("Weight"), weights),
        select("font_style", t("Font style"), [["normal", t("Upright")], ["italic", t("Italic")]]),
        field(t("Letter spacing (pt)"), value("tracking_pt"), change("tracking_pt"),
          { type: "number", step: "any", placeholder: t("Automatic") }),
        source,
        custom ? field(t("Custom color"), color, change("font_color"), { type: "color" }) : null,
      ),
      reset,
      el("p", { class: "muted" }, role === "body"
        ? t("Other text uses the body settings unless it has its own style.")
        : t("Automatic uses the default for this element. Clear a number to restore its default.")),
    );
  }
  render();
  return el("div", { class: "style-group" },
    heading(t("Fonts and text styles")),
    el("label", { class: "field" }, el("span", {}, t("Text element")), target),
    panel,
  );
}
