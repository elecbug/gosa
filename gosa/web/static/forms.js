import { t } from "./i18n.js";
import {
  el,
  icon,
  btn,
  field,
  check,
  section,
  heading,
  fields,
  panel,
  assign,
  readBase64,
} from "./ui.js";
import { richField } from "./rich-input.js";
import { textStyles } from "./typography.js";

export const tabs = () => [
  ["metadata", t("Exam details"), "info"],
  ["questions", t("Question bank"), "list"],
  ["passages", t("Shared passages"), "text"],
  ["figures", t("Images"), "image"],
  ["style", t("Style"), "style"],
  ["selection", t("Selection"), "sliders"],
];
export const docNames = () => ({
  exam: t("Exam"),
  "answer-key": t("Teacher answer key"),
  "answer-sheet": t("Student answer sheet"),
  bundle: t("Document bundle"),
});
const numeric = { type: "number", min: 0 },
  area = { rich: true, wide: true, rows: 3 };
const choiceLayouts = () => [
  ["vertical", t("Vertical")],
  ["horizontal", t("Horizontal")],
  ["two-column", t("Two columns")],
  ["auto", t("Automatic")],
];
const styleLabels = () => ({
  choice_layout: t("Choice layout"),
  question_number_style: t("Question numbering"),
  choice_number_style: t("Choice numbering"),
  layout: t("Page layout"),
  columns: t("Columns"),
  column_fill: t("Column fill"),
  candidate_fields_position: t("Candidate field position"),
  candidate_fields_columns: t("Candidate field columns"),
  margins_mm: t("Margins (mm)"),
  top: t("Top"),
  right: t("Right"),
  bottom: t("Bottom"),
  left: t("Left"),
  spacing_mm: t("Spacing (mm)"),
  candidate_fields_top: t("Space above candidate fields"),
  candidate_row_gap: t("Candidate row gap"),
  candidate_column_gap: t("Candidate column gap"),
  header_bottom: t("Space below header"),
  instructions_top: t("Space above instructions"),
  choice_column_gap: t("Choice column gap"),
  blocks: t("Content blocks"),
  subquestions: t("Subquestions"),
  passage_indent: t("Passage indent"),
  stroke_pt: t("Line widths (pt)"),
  header: t("Header rule"),
  footer: t("Footer rule"),
  table: t("Table"),
  typography: t("Line and block spacing"),
  leading_em: t("Line gap (em)"),
  block_spacing_pt: t("Block spacing (pt)"),
  questions: t("Questions"),
  choices: t("Choices"),
  answer_lines: t("Answer lines"),
  work_space: t("Written workspace (mm)"),
  body: t("Body text"),
  title: t("Title"),
  colors: t("Colors"),
  text: t("Body text"),
  accent: t("Accent"),
  muted: t("Secondary text"),
  rule: t("Rules"),
  instruction_background: t("Instruction background"),
  alignment: t("Alignment"),
  document_label: t("Document label"),
  exam_details: t("Exam summary"),
  section_title: t("Section and passage headings"),
  footer_subject: t("Footer subject"),
  prompt: t("Prompt"),
  passage: t("Passage"),
  figures: t("Figures"),
  width_percent: t("Default image width (%)"),
  show: t("Visibility"),
  organization: t("Organization"),
  subject: t("Subject"),
  date: t("Date"),
  duration_minutes: t("Duration"),
  instructions: t("Instructions"),
  question_count: t("Question count"),
  candidate_fields: t("Candidate fields"),
  page_numbers: t("Page numbers"),
  points: t("Points"),
  unit: t("Unit above question"),
  difficulty: t("Difficulty above question"),
  column_divider: t("Column divider"),
});
function valueField(c, obj, key, label, options = {}) {
  const render = options.rich ? richField : field;
  return render(
    label,
    obj[key],
    (v) => {
      assign(obj, key, v);
      c.touch();
    },
    options,
  );
}
function mutate(c, fn) {
  fn();
  c.touch();
  c.redraw();
}
function moves(c, list, i) {
  const shift = (offset) =>
    mutate(c, () => {
      [list[i], list[i + offset]] = [list[i + offset], list[i]];
    });
  const up = btn(t("Move up"), () => shift(-1), "up", "icon-button"),
    down = btn(t("Move down"), () => shift(1), "down", "icon-button");
  up.disabled = i === 0;
  down.disabled = i === list.length - 1;
  return el(
    "div",
    { class: "row-actions" },
    up,
    down,
    btn(
      t("Remove item"),
      () => mutate(c, () => list.splice(i, 1)),
      "trash",
      "icon-button",
    ),
  );
}
function metaForm(c) {
  const m = c.p.metadata,
    labels = m.candidate_fields ?? [];
  const add = el("input", {
    placeholder: t("Field name"),
    "aria-label": t("New candidate field"),
    "data-draft": "candidate-field",
  });
  function append() {
    if (add.value.trim())
      mutate(c, () => {
        (m.candidate_fields ??= []).push(add.value.trim());
      });
  }
  add.addEventListener("keydown", (e) => {
    if (e.key === "Enter") append();
  });
  return [
    panel(
      fields(
        valueField(c, m, "title", t("Exam title"), {
          rich: true,
          wide: true,
          rows: 1,
        }),
        valueField(c, m, "organization", t("School or organization"), {
          rich: true,
          rows: 1,
        }),
        valueField(c, m, "subject", t("Subject"), { rich: true, rows: 1 }),
        valueField(c, m, "date", t("Exam date"), { rich: true, rows: 1 }),
        valueField(c, m, "duration_minutes", t("Duration (minutes)"), {
          ...numeric,
          min: 1,
        }),
        valueField(c, m, "instructions", t("Instructions"), {
          ...area,
          rows: 3,
        }),
        field(
          t("Print language"),
          m.language ?? "ko",
          (v) => {
            m.language = v;
            c.touch();
          },
          {
            choices: [
              ["ko", t("Korean")],
              ["en", "English"],
            ],
          },
        ),
      ),
    ),
    panel(
      heading(t("Candidate fields"), "users"),
      el(
        "div",
        { class: "tags" },
        ...labels.map((name, i) =>
          el(
            "span",
            { class: "tag" },
            name,
            btn(
              t("Remove {name}", { name }),
              () => mutate(c, () => labels.splice(i, 1)),
              "close",
              "icon-button",
            ),
          ),
        ),
      ),
      el(
        "div",
        { class: "tag-input" },
        add,
        btn(t("Add field"), append, "plus"),
      ),
    ),
    panel(
      heading(t("Exam sections")),
      ...Object.entries(m.sections ?? {}).map(([key, spec]) =>
        el(
          "div",
          { class: "nested" },
          heading(key),
          fields(
            valueField(c, spec, "title", t("Section title")),
            field(
              t("Section columns"),
              String(spec.columns ?? ""),
              (v) => {
                assign(spec, "columns", v ? Number(v) : null);
                c.touch();
              },
              {
                choices: [
                  ["", t("Use stylesheet")],
                  ["1", t("One column")],
                  ["2", t("Two-column layout")],
                ],
              },
            ),
          ),
          btn(
            t("Delete section"),
            () =>
              mutate(c, () => {
                delete m.sections[key];
                for (const q of c.p.questions)
                  if (q.section === key) delete q.section;
              }),
            "trash",
          ),
        ),
      ),
      btn(
        t("Add section"),
        () =>
          mutate(c, () => {
            const sections = (m.sections ??= {});
            let i = 1;
            while (Object.hasOwn(sections, "section-" + i)) i++;
            sections["section-" + i] = { title: t("Section {n}", { n: i }) };
          }),
        "plus",
      ),
    ),
  ];
}
function imageFields(c, fig, update) {
  const names = Object.keys(c.p.figures),
    unit = "width_mm" in fig ? "width_mm" : "width_percent";
  if (fig.file && !names.includes(fig.file)) names.push(fig.file);
  const picker = field(
    t("Images"),
    fig.file ?? "",
    (v) => {
      fig.file = v;
      update();
    },
    { wide: true, choices: [["", t("Choose image")], ...names] },
  );
  picker.classList.add("image-choice");
  picker.append(icon("image"));
  return fields(
    picker,
    field(
      t("Width unit"),
      unit,
      (v) =>
        mutate(c, () => {
          delete fig[unit];
          fig[v] = v === "width_mm" ? 40 : 100;
          update();
        }),
      {
        choices: [
          ["width_percent", t("Column width (%)")],
          ["width_mm", t("Print width (mm)")],
        ],
      },
    ),
    field(
      t("Width"),
      fig[unit],
      (v) => {
        assign(fig, unit, v);
        update();
      },
      {
        ...numeric,
        min: 0.1,
        step: "any",
        placeholder: unit === "width_percent" ? t("Stylesheet default") : "",
      },
    ),
  );
}
function tableEditor(c, block) {
  const rows = block.rows;
  const columns = rows[0].length;
  const body = el(
    "tbody",
    {},
    ...rows.map((row, y) =>
      el(
        "tr",
        {},
        ...row.map((value, x) =>
          el(
            "td",
            {},
            richField(
              t("Row {row}, column {col}", { row: y + 1, col: x + 1 }),
              value,
              (text) => {
                row[x] = text;
                c.touch();
              },
              { compact: true, rows: 1 },
            ),
          ),
        ),
      ),
    ),
  );
  const removeRow = btn(t("Remove last row"), () =>
    mutate(c, () => rows.pop()),
  );
  const removeColumn = btn(t("Remove last column"), () =>
    mutate(c, () => rows.forEach((row) => row.pop())),
  );
  removeRow.disabled = rows.length < 2;
  removeColumn.disabled = columns < 2;
  return el(
    "div",
    { class: "stack" },
    el(
      "div",
      { class: "table-scroll" },
      el("table", { class: "matrix" }, body),
    ),
    el(
      "div",
      { class: "toolbar" },
      btn(
        t("Add row"),
        () => mutate(c, () => rows.push(Array(columns).fill(""))),
        "plus",
      ),
      btn(
        t("Add column"),
        () => mutate(c, () => rows.forEach((row) => row.push(""))),
        "plus",
      ),
      removeRow,
      removeColumn,
    ),
    check(t("Use first row as header"), block.header, (value) => {
      block.header = value;
      c.touch();
    }),
  );
}
function blocksEditor(c, blocks, attach = () => {}) {
  const kinds = {
    text: t("Text"),
    math: t("Equation"),
    code: t("Code block"),
    table: t("Table"),
    image: t("Images"),
  };
  const kind = el(
    "select",
    { "aria-label": t("Block type to add") },
    ...Object.entries(kinds).map(([k, v]) => el("option", { value: k }, v)),
  );
  return el(
    "div",
    { class: "stack" },
    ...blocks.map((b, i) => {
      let content;
      if (b.type === "image") content = imageFields(c, b, c.touch);
      else if (b.type === "table") content = tableEditor(c, b);
      else if (b.type === "code")
        content = valueField(c, b, "text", t("Code"), {
          type: "area",
          wide: true,
          rows: 5,
        });
      else
        content = valueField(
          c,
          b,
          b.type === "math" ? "latex" : "text",
          b.type === "math" ? t("Equation (LaTeX)") : t("Body text"),
          b.type === "math" ? { type: "area", wide: true } : area,
        );
      return el(
        "div",
        { class: "nested" },
        el(
          "div",
          { class: "panel-title" },
          heading(kinds[b.type] ?? t("Block")),
          moves(c, blocks, i),
        ),
        content,
        check(t("Keep with next item"), b.keep_with_next, (v) => {
          b.keep_with_next = v;
          c.touch();
        }),
      );
    }),
    el(
      "div",
      { class: "inline-row" },
      kind,
      btn(
        t("Add block"),
        () =>
          mutate(c, () => {
            const type = kind.value;
            attach(blocks);
            blocks.push(
              type === "table"
                ? {
                    type,
                    rows: [
                      [t("Item"), t("Value")],
                      ["", ""],
                    ],
                    header: true,
                  }
                : type === "image"
                  ? { type, file: Object.keys(c.p.figures)[0] ?? "" }
                  : type === "math"
                    ? { type, latex: "x^2" }
                    : { type, text: "" },
            );
          }),
        "plus",
      ),
    ),
  );
}
function questionsForm(c) {
  const list = c.p.questions,
    i = Math.min(c.index, Math.max(0, list.length - 1)),
    q = list[i];
  function add(copy = false) {
    try {
      c.checkQuestionCount(list.length + 1);
    } catch (e) {
      c.note(e.message);
      return;
    }
    mutate(c, () => {
      const item = copy ? structuredClone(q) : { prompt: "", points: 1 };
      if (copy) delete item.id;
      list.splice(q ? i + 1 : 0, 0, item);
      c.choose(q ? i + 1 : 0);
    });
  }
  const picker = field(
    t("Question to edit"),
    String(i),
    (v) => {
      c.choose(Number(v));
      c.redraw();
    },
    {
      choices: list.map((x, n) => [
        String(n),
        String(n + 1).padStart(2, "0") +
          "  " +
          (x.prompt || t("New question")).slice(0, 75),
      ]),
    },
  );
  const buttons = [btn(t("Add question"), () => add(), "plus")];
  if (q) {
    buttons.push(btn(t("Duplicate"), () => add(true), "copy", "icon-button"));
    for (const [offset, symbol] of [
      [-1, "up"],
      [1, "down"],
    ]) {
      const b = btn(
        offset < 0 ? t("Move question up") : t("Move question down"),
        () =>
          mutate(c, () => {
            [list[i], list[i + offset]] = [list[i + offset], q];
            c.choose(i + offset);
          }),
        symbol,
        "icon-button",
      );
      b.disabled = i + offset < 0 || i + offset >= list.length;
      buttons.push(b);
    }
    buttons.push(
      btn(
        t("Delete question"),
        () => {
          if (confirm(t("Delete this question?")))
            mutate(c, () => {
              list.splice(i, 1);
              c.choose(Math.max(0, i - 1));
            });
        },
        "trash",
        "icon-button",
      ),
    );
  }
  const head = el(
    "div",
    { class: "question-picker" },
    q ? picker : heading(t("No questions")),
    el("div", { class: "toolbar" }, ...buttons),
  );
  if (!q) return [head];
  return [head, questionPanel(c, q)];
}
function workspaceFields(c, q) {
  const base = c.p.style.spacing_mm?.work_space ?? c.defaults.spacing_mm.work_space;
  const height = valueField(c, q, "work_space_mm", t("Workspace (mm)"), { ...numeric, step: "any" });
  const input = height.querySelector("input");
  const source = field(t("Workspace source"), "", (mode) => {
    assign(q, "work_space_mm", mode === "custom" ? base : null);
    sync();
    c.touch();
  }, { choices: [["style", t("Use stylesheet")], ["custom", t("Custom height")]] });
  function sync() {
    const inherited = q.work_space_mm == null;
    source.querySelector("select").value = inherited ? "style" : "custom";
    input.value = q.work_space_mm ?? base;
    input.disabled = inherited;
  }
  sync();
  input.addEventListener("blur", sync);
  return [source, height];
}
function questionPanel(c, q, title) {
  const child = Boolean(title);
  const choice = !!q.choices?.length,
    answers = Array.isArray(q.answer) ? q.answer : [q.answer],
    selected = new Set(
      choice
        ? answers
            .map((a) =>
              typeof a === "string"
                ? q.choices.findIndex((v, i) => (v.id ?? String(i + 1)) === a) +
                  1
                : a,
            )
            .filter((a) => a > 0)
        : [],
    );
  function saveAnswers() {
    const a = [...selected].sort((a, b) => a - b);
    if (a.length) q.answer = a.length === 1 ? a[0] : a;
    else delete q.answer;
  }
  const written = !choice && !q.subquestions?.length;
  const choiceSettings = [];
  const choiceRows = (q.choices ?? []).map((value, n) => {
    const label = t("Choice {n}", { n: n + 1 });
    const object = typeof value === "object" ? value : { text: value };
    const attach = () => {
      q.choices[n] = object;
    };
    choiceSettings.push(
      section(
        t("Choice {n} settings", { n: n + 1 }),
        field(t("Choice ID"), object.id, (v) => {
          attach();
          assign(object, "id", v);
          saveAnswers();
          c.touch();
        }),
        blocksEditor(c, object.blocks ?? [], (list) => {
          attach();
          object.blocks = list;
        }),
      ),
    );
    const correct = check(String(n + 1), selected.has(n + 1), (on) => {
      if (on) selected.add(n + 1);
      else selected.delete(n + 1);
      saveAnswers();
      c.touch();
    });
    correct
      .querySelector("input")
      .setAttribute("aria-label", t("Mark choice {n} correct", { n: n + 1 }));
    return el(
      "div",
      { class: "choice-row" },
      correct,
      richField(
        label,
        object.text ?? "",
        (text) => {
          object.text = text;
          if (typeof q.choices[n] !== "object") q.choices[n] = text;
          c.touch();
        },
        { compact: true, rows: 1 },
      ),
      btn(
        t("Delete choice"),
        () =>
          mutate(c, () => {
            q.choices.splice(n, 1);
            const remaining = [...selected];
            selected.clear();
            for (const s of remaining)
              if (s !== n + 1) selected.add(s > n + 1 ? s - 1 : s);
            saveAnswers();
          }),
        "close",
        "icon-button",
      ),
    );
  });
  const options = choice
    ? el(
        "div",
        { class: "choice-list" },
        ...choiceRows,
        btn(t("Add choice"), () => mutate(c, () => q.choices.push("")), "plus"),
        section(
          t("Choice settings"),
          valueField(c, q, "choice_layout", t("Choice layout"), {
            choices: [["", t("Use stylesheet")], ...choiceLayouts()],
          }),
          ...choiceSettings,
        ),
      )
    : valueField(c, q, "answer", t("Model answer"), area);
  const figs = q.figures ?? [];
  const images = section(
    t("Question images"),
    ...figs.map((f, n) => {
      const fig = typeof f === "string" ? { file: f } : f;
      return el(
        "div",
        { class: "nested" },
        moves(c, figs, n),
        imageFields(c, fig, () => {
          figs[n] = fig;
          c.touch();
        }),
      );
    }),
    btn(
      t("Insert image"),
      () =>
        mutate(c, () => {
          (q.figures ??= []).push({
            file: Object.keys(c.p.figures)[0] ?? "",
          });
        }),
      "plus",
    ),
  );
  return panel(
    child ? heading(title) : null,
    valueField(c, q, "prompt", t("Prompt"), area),
    fields(
      field(
        t("Response type"),
        choice ? "choice" : "written",
        (v) => {
          if (
            !confirm(
              t(
                "Change the response type and clear the existing choices and answer?",
              ),
            )
          ) {
            c.redraw();
            return;
          }
          mutate(c, () => {
            delete q.answer;
            if (q.type === "choice" || q.type === "written") q.type = v;
            if (v === "choice") q.choices = ["", ""];
            else delete q.choices;
          });
        },
        {
          choices: [
            ["choice", t("Multiple choice")],
            ["written", t("Written response")],
          ],
        },
      ),
      valueField(c, q, "points", t("Points"), numeric),
      ...(written ? workspaceFields(c, q) : []),
    ),
    el(
      "div",
      { class: "subgroup" },
      choice ? heading(t("Choices and correct answers")) : null,
      options,
    ),
    section(
      t("Passage and materials"),
      valueField(c, q, "passage", t("Passage"), area),
      !child
        ? field(
            t("Shared passages"),
            q.passage_id ?? "",
            (v) => {
              assign(q, "passage_id", v);
              c.touch();
            },
            {
              choices: [
                ["", t("Do not use")],
                ...new Set([
                  ...Object.keys(c.p.metadata.passages ?? {}),
                  ...(q.passage_id ? [q.passage_id] : []),
                ]),
              ],
            },
          )
        : null,
      images,
      section(
        t("Content blocks"),
        blocksEditor(c, q.blocks ?? [], (list) => (q.blocks = list)),
      ),
    ),
    section(
      t("Explanation and rubric"),
      valueField(c, q, "explanation", t("Explanation"), area),
      valueField(c, q, "rubric", t("Scoring rubric"), area),
    ),
    section(
      t("Classification and layout"),
      fields(
        valueField(c, q, "id", t("Question ID")),
        valueField(c, q, "unit", t("Unit")),
        valueField(c, q, "difficulty", t("Difficulty")),
        valueField(c, q, "type", t("Question type"), {
          placeholder: choice ? "choice" : "written",
        }),
        valueField(c, q, "answer_lines", t("Number of answer lines"), numeric),
        child
          ? null
          : valueField(c, q, "section", t("Exam sections"), {
              choices: [
                ["", t("None")],
                ...Object.entries(c.p.metadata.sections ?? {}).map(
                  ([id, v]) => [id, v.title || id],
                ),
              ],
            }),
        child
          ? null
          : valueField(
              c,
              q,
              "min_height_mm",
              t("Minimum height (mm)"),
              numeric,
            ),
        written ? null : valueField(c, q, "work_space_mm", t("Workspace (mm)"), { ...numeric, step: "any" }),
      ),
      ...(child
        ? []
        : [
            ["page_break_before", t("Start on a new page")],
            ["column_break_before", t("Start in the next column")],
            ["span_columns", t("Use full page width")],
          ].map(([key, label]) =>
            check(label, q[key], (v) => {
              q[key] = v;
              c.touch();
            }),
          )),
      child
        ? null
        : field(
            t("Question breaks"),
            q.keep_together == null ? "" : String(q.keep_together),
            (v) => {
              if (!v) delete q.keep_together;
              else q.keep_together = v === "true";
              c.touch();
            },
            {
              choices: [
                ["", t("Automatic")],
                ["true", t("Keep in one column")],
                ["false", t("Allow splitting")],
              ],
            },
          ),
    ),
    child
      ? null
      : section(
          t("Subquestions"),
          ...(q.subquestions ?? []).map((part, n) =>
            el(
              "div",
              { class: "nested" },
              moves(c, q.subquestions, n),
              questionPanel(c, part, t("Subquestion {n}", { n: n + 1 })),
            ),
          ),
          btn(
            t("Add subquestion"),
            () =>
              mutate(c, () => {
                (q.subquestions ??= []).push({ prompt: "" });
              }),
            "plus",
          ),
        ),
  );
}
function passagesForm(c) {
  const map = c.p.metadata.passages ?? {};
  const name = el("input", {
    "aria-label": t("New passage ID"),
    "data-draft": "passage-id",
    placeholder: t("New passage ID"),
  });
  return [
    panel(
      heading(
        t("Shared passages ({count})", { count: Object.keys(map).length }),
      ),
      ...Object.entries(map).map(([id, body]) =>
        el(
          "div",
          { class: "nested" },
          el(
            "div",
            { class: "panel-title" },
            heading(id),
            btn(
              t("Delete passage"),
              () => {
                if (confirm(t("Delete this shared passage?")))
                  mutate(c, () => {
                    delete map[id];
                    for (const q of c.p.questions)
                      if (q.passage_id === id) delete q.passage_id;
                  });
              },
              "trash",
              "icon-button",
            ),
          ),
          check(t("Use full width for passage"), body?.span_columns, (v) =>
            mutate(c, () => {
              const blocks =
                typeof body === "string"
                  ? [{ type: "text", text: body }]
                  : (body.blocks ?? body);
              map[id] = v ? { blocks, span_columns: true } : blocks;
            }),
          ),
          typeof body === "string"
            ? el(
                "div",
                { class: "stack" },
                richField(
                  t("Passage text"),
                  body,
                  (v) => {
                    map[id] = v;
                    c.touch();
                  },
                  area,
                ),
                btn(
                  t("Edit as blocks"),
                  () =>
                    mutate(c, () => {
                      map[id] = [{ type: "text", text: map[id] }];
                    }),
                  "list",
                ),
              )
            : blocksEditor(c, body.blocks ?? body),
        ),
      ),
      el(
        "div",
        { class: "tag-input" },
        name,
        btn(
          t("Add passage"),
          () => {
            const id = name.value.trim();
            if (!id || Object.hasOwn(map, id)) {
              c.note(t("Enter a new passage ID."));
              return;
            }
            mutate(c, () => {
              c.p.metadata.passages = map;
              Object.defineProperty(map, id, {
                value: "",
                configurable: true,
                enumerable: true,
                writable: true,
              });
            });
          },
          "plus",
        ),
      ),
    ),
  ];
}
function figuresForm(c) {
  const input = el("input", {
    type: "file",
    accept: "image/*",
    multiple: true,
    hidden: true,
    "aria-label": t("Image files"),
    onchange: async () => {
      try {
        const files = Array.from(input.files);
        c.checkImageCount(new Set([...Object.keys(c.p.figures), ...files.map(file => file.name)]).size);
        const added = new Map();
        for (const file of files) {
          if (file.size > 15 * 1024 ** 2)
            throw Error(t("Each file can be up to 15 MB."));
          if (
            Object.hasOwn(c.p.figures, file.name) &&
            !confirm(t("Replace the image {name}?", { name: file.name }))
          )
            continue;
          added.set(file.name, await readBase64(file));
        }
        const figures = { ...c.p.figures, ...Object.fromEntries(added) };
        c.checkImageCount(Object.keys(figures).length);
        mutate(c, () => {
          c.p.figures = figures;
        });
      } catch (e) {
        c.note(e.message);
      } finally {
        input.value = "";
      }
    },
  });
  return [
    panel(
      el(
        "div",
        { class: "panel-title" },
        heading(t("Image files"), "image"),
        btn(
          t("Choose image"),
          () => input.click(),
          "upload",
          "btn file-picker",
        ),
      ),
      input,
      ...Object.keys(c.p.figures).map((name) =>
        el(
          "div",
          { class: "list-item" },
          el("span", { class: "asset-name" }, name),
          el(
            "div",
            { class: "row-actions" },
            btn(
              t("Delete image"),
              () => {
                if (confirm(t("Delete the file {name}?", { name })))
                  mutate(c, () => delete c.p.figures[name]);
              },
              "trash",
              "icon-button",
            ),
          ),
        ),
      ),
    ),
  ];
}
function stylesForm(c) {
  const labels = styleLabels();
  function controls(group, keys = Object.keys(c.defaults[group])) {
    return keys.map((k) => {
      const base = k === "candidate_fields_top" && c.p.style.layout?.candidate_fields_position === "bottom"
        ? 4
        : c.defaults[group][k];
      const val = c.p.style[group]?.[k] ?? base;
      const set = (v) => {
        assign(c.p.style[group] ?? (c.p.style[group] = {}), k, v);
        c.touch();
        if (k === "candidate_fields_position") c.redraw();
      };
      let label = labels[k] ?? k;
      if (group === "spacing_mm" && k === "columns") label = t("Column gutter");
      if (group === "stroke_pt" && k === "candidate_fields") label = t("Candidate writing lines");
      if (group === "stroke_pt" && k === "answer_lines") label = t("Answer line stroke");
      if (group === "stroke_pt" && k === "passage") label = t("Passage rule");
      if (group === "stroke_pt" && k === "column_divider") label = t("Divider stroke");
      if (group === "alignment" && k === "candidate_fields") label = t("Candidate field rows");
      if (typeof base === "boolean") return check(label, val, set);
      if (group === "layout" && k === "columns")
        return field(label, String(val), (v) => set(Number(v)), {
          choices: [
            ["1", t("One column")],
            ["2", t("Two-column layout")],
          ],
        });
      if (k === "column_fill")
        return field(label, val, set, {
          choices: [
            ["balanced", t("Balance heights")],
            ["left-first", t("Fill left column first")],
          ],
        });
      if (k === "choice_layout")
        return field(label, val, set, { choices: choiceLayouts() });
      if (k === "question_number_style" || k === "choice_number_style")
        return field(label, val, set, {
          choices: [
            ["padded", t("Zero-padded · 01")],
            ["plain", t("Plain · 1")],
            ["parenthesized", t("Parentheses · (1)")],
            ["circled", t("Circled · ①")],
            ["dotted", t("Period · 1.")],
          ],
        });
      if (k === "candidate_fields_columns")
        return field(label, val, set, { type: "number", min: 1, step: 1 });
      if (k === "candidate_fields_position")
        return field(label, val, set, {
          choices: [
            ["top", t("At the top")],
            ["bottom", t("At the bottom")],
          ],
        });
      if (group === "alignment")
        return field(label, val, set, {
          choices: [
            ["left", t("Left")],
            ["center", t("Center")],
            ["right", t("Right")],
            ...(["prompt", "passage", "choices", "instructions"].includes(k)
              ? [["justify", t("Justify")]]
              : []),
          ],
        });
      return field(
        label,
        val,
        set,
        group === "colors" ? { type: "color" } : { ...numeric, step: "any" },
      );
    });
  }
  function groupFields(group, keys, title = labels[group]) {
    return el(
      "div",
      { class: "style-group" },
      heading(title),
      fields(...controls(group, keys)),
    );
  }
  return [
    panel(
      heading(labels.layout),
      fields(
        ...controls("layout", [
          "columns",
          "column_fill",
          "choice_layout",
          "candidate_fields_position",
          "candidate_fields_columns",
          "question_number_style",
          "choice_number_style",
        ]),
        ...controls("figures"),
      ),
    ),
    el(
      "div",
      { class: "style-options" },
      section(labels.show, el("div", { class: "checks" }, ...controls("show"))),
      section(
        t("Margins and spacing"),
        groupFields("margins_mm"),
        groupFields("spacing_mm"),
        groupFields("typography"),
      ),
      section(
        t("Typography and alignment"),
        textStyles(c, labels),
        groupFields("alignment", ["page_numbers", "footer_subject"], t("Footer alignment")),
        groupFields("alignment", [
          "organization", "date", "document_label", "title", "exam_details", "instructions", "candidate_fields",
        ], t("Header and candidate fields")),
        groupFields("alignment", ["section_title", "prompt", "passage", "choices"], t("Question alignment")),
      ),
      section(labels.stroke_pt, fields(...controls("stroke_pt"))),
      section(labels.colors, fields(...controls("colors"))),
    ),
  ];
}
function quotaValueCounts(questions, key) {
  const counts = new Map();
  for (const question of questions) {
    const value = question?.[key];
    if (typeof value !== "string" || !value.trim()) continue;
    const name = value.trim();
    counts.set(name, (counts.get(name) ?? 0) + 1);
  }
  return counts;
}

function closeQuotaPickerOutside(event) {
  const open = document.querySelector(".quota-picker[open]");
  if (open && !open.contains(event.target)) open.open = false;
}
document.addEventListener("pointerdown", closeQuotaPickerOutside);
document.addEventListener("focusin", closeQuotaPickerOutside);

function quotaFilter(c, match, key, label, counts) {
  const current = match[key];
  const selected = new Set(Array.isArray(current) ? current : current ? [current] : []);
  const values = [...new Set([...counts.keys(), ...selected])];
  values.sort(new Intl.Collator(document.documentElement.lang, { numeric: true }).compare);

  const summary = el("summary");
  function updateSummary() {
    const value = selected.size > 1 ? t("{n} selected", { n: selected.size })
      : [...selected][0] ?? t("All");
    summary.textContent = value;
    summary.setAttribute("aria-label", label + " · " + value);
  }
  updateSummary();
  const options = el("div", { class: "quota-options", role: "group", "aria-label": label });
  for (const value of values) {
    const option = check(el("span", {}, value), selected.has(value), (checked) => {
      if (checked) selected.add(value);
      else selected.delete(value);
      const next = [...selected];
      assign(match, key, next.length > 1 ? next : next[0] ?? null);
      updateSummary();
      c.touch();
    });
    option.append(el("small", {}, counts.get(value) ?? 0));
    options.append(option);
  }
  if (!values.length) options.append(el("span", {}, t("No values in this question bank.")));

  const picker = el("details", { class: "quota-picker", name: "quota-filter" }, summary, options);
  picker.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && picker.open) {
      picker.open = false;
      summary.focus();
      event.preventDefault();
    }
  });
  return el("div", { class: "field" }, el("span", {}, label), picker);
}

function takesAllMatches(rule) {
  return rule != null && typeof rule === "object" && !Array.isArray(rule) && (rule.count == null || rule.count === 0 ||
    (typeof rule.count === "string" && rule.count.trim() === ""));
}

export function hasAllMatchesQuota(blueprint) {
  return Array.isArray(blueprint.quotas) && blueprint.quotas.some(takesAllMatches);
}

function quotaCountFields(c, rule, syncTarget) {
  const number = valueField(c, rule, "count", t("Question count"), numeric);
  const input = number.querySelector("input");
  const selector = field(t("Quota size"), takesAllMatches(rule) ? "all" : "fixed", (v) => {
    assign(rule, "count", v === "all" ? null : 1);
    number.hidden = v === "all";
    input.value = rule.count ?? "";
    syncTarget();
    c.touch();
  }, { choices: [["all", t("All matches")], ["fixed", t("Fixed count")]] });
  number.hidden = takesAllMatches(rule);
  input.addEventListener("input", syncTarget);
  input.addEventListener("change", () => {
    if (takesAllMatches(rule)) {
      selector.querySelector("select").value = "all";
      number.hidden = true;
    }
  });
  return [selector, number];
}

function manifestField(c) {
  const settings = c.p.settings;
  const heading = (manifest) => manifest?.form
    ? t("Form {form} manifest", { form: manifest.form }) : t("Form manifest");
  const label = el("span", {}, heading(settings.manifest));
  const file = el("input", { type: "file", accept: ".json,application/json", hidden: true,
    "aria-label": t("Form manifest") });
  const error = el("p", { class: "error", role: "alert", hidden: true });
  const status = el("span", { class: "asset-name muted", role: "status" });
  if (settings.manifest) {
    status.textContent = settings.manifest_filename ?? "";
  }
  file.onchange = async () => {
    const selected = file.files[0];
    if (!selected) return;
    error.hidden = true;
    try {
      const manifest = JSON.parse(await selected.text());
      if (![1, 2].includes(manifest?.version) || !Array.isArray(manifest.questions)) throw Error();
      if (!file.isConnected || file.files[0] !== selected) return;
      settings.manifest = manifest;
      settings.manifest_filename = selected.name;
      label.textContent = heading(manifest);
      status.textContent = selected.name;
      c.touch();
    } catch {
      if (!file.isConnected || file.files[0] !== selected) return;
      error.textContent = t("Choose a valid form manifest JSON file.");
      error.hidden = false;
    }
    file.value = "";
  };
  return el("div", { class: "field wide" }, label,
    el("div", { class: "import-picker" }, file,
      btn(t("Choose manifest"), () => file.click(), "folder-open", "btn file-picker"), status), error);
}

function selectionForm(c) {
  const s = c.p.settings,
    mode = s.mode ?? "all",
    plan = c.p.blueprint,
    quotas = plan.quotas ?? [];
  const form = [
    field(t("Question selection"), mode, (v) => mutate(c, () => (s.mode = v)), {
      choices: [
        ["all", t("All questions")],
        ["range", t("By range")],
        ["random", t("Random")],
        ["blueprint", t("By quota")],
        ["manifest", t("Replay a manifest")],
      ],
      wide: true,
    }),
  ];
  if (mode === "range")
    form.push(
      valueField(c, s, "range", t("Range"), {
        placeholder: "1-3,5",
        wide: true,
      }),
    );
  if (mode === "random")
    form.push(
      valueField(c, s, "count", t("Questions to draw"), { ...numeric, min: 1, max: c.p.questions.length || undefined }),
    );
  if (mode === "manifest") {
    form.push(manifestField(c));
  } else {
    if (mode !== "blueprint")
      form.push(valueField(c, s, "total_points", t("Target score"), { ...numeric, placeholder: t("No limit") }));
    form.push(
      field(
        t("Exam forms"),
        String(s.forms ?? ""),
        (v) => mutate(c, () => assign(s, "forms", v ? Number(v) : null)),
        {
          choices: [
            ["", t("Single exam")],
            ...Array.from({ length: 26 }, (_, i) => [
              String(i + 1),
              i === 0
                ? t("Form A")
                : t("Forms A–{last}", { last: String.fromCharCode(65 + i) }),
            ]),
          ],
        },
      ),
    );
    if (s.forms) {
      form.push(
        check(t("Shuffle questions across forms"), s.shuffle_questions ?? true, (v) => {
          s.shuffle_questions = v;
          c.touch();
        }),
      );
    }
    if (mode === "random" || mode === "blueprint" || s.forms) {
      form.push(valueField(c, s, "seed", t("Random seed"), {
        type: "number", placeholder: "17",
      }));
    }
  }
  const out = [panel(fields(...form))];
  if (mode === "blueprint") {
    const units = quotaValueCounts(c.p.questions, "unit");
    const difficulties = quotaValueCounts(c.p.questions, "difficulty");
    const target = valueField(c, s, "total_points", t("Target score"), numeric);
    const input = target.querySelector("input");
    function syncTarget() {
      input.disabled = hasAllMatchesQuota(plan);
      input.value = input.disabled ? "" : s.total_points ?? "";
      input.placeholder = input.disabled ? t("Off for all matches") : t("No limit");
    }
    syncTarget();
    out.push(
      panel(
        heading(t("Selection blueprint")),
        ...quotas.map((rule, i) => {
          const match = rule.match ?? (rule.match = {});
          return el(
            "div",
            { class: "nested" },
            el(
              "div",
              { class: "panel-title" },
              heading(t("Quota {n}", { n: i + 1 })),
              moves(c, quotas, i),
            ),
            fields(
              el("div", { class: "fields quota-size wide" }, ...quotaCountFields(c, rule, syncTarget)),
              field(
                t("Type"),
                match.type ?? "",
                (v) => {
                  assign(match, "type", v);
                  c.touch();
                },
                {
                  choices: [
                    ["", t("All")],
                    ["choice", t("Multiple choice")],
                    ["written", t("Written response")],
                    ...new Set(
                      [...c.p.questions.map((q) => q.type), match.type].filter(
                        (t) => t && t !== "choice" && t !== "written",
                      ),
                    ),
                  ],
                },
              ),
              quotaFilter(c, match, "unit", t("Unit"), units),
              quotaFilter(c, match, "difficulty", t("Difficulty"), difficulties),
              valueField(c, match, "points", t("Points per question"), numeric),
            ),
          );
        }),
        btn(
          t("Add quota"),
          () =>
            mutate(c, () => {
              (plan.quotas ??= []).push({ count: 1, match: {} });
            }),
          "plus",
        ),
        target,
      ),
    );
  }
  out.push(
    panel(
      heading(t("Output")),
      fields(...outputFields(c)),
      btn(t("Check selection"), c.verify, "check"),
    ),
  );
  return out;
}
export function outputFields(c) {
  const s = c.p.settings;
  const dpi = valueField(c, s, "dpi", t("PNG resolution (DPI)"), {
    ...numeric, min: 36, max: 300, placeholder: "180",
  });
  dpi.hidden = s.format !== "png";
  return [
    field(
      t("Document"),
      s.document ?? "exam",
      (v) => {
        s.document = v;
        c.touch();
      },
      { choices: Object.entries(docNames()) },
    ),
    field(
      t("File format"),
      s.format ?? "pdf",
      (v) => {
        s.format = v;
        dpi.hidden = v !== "png";
        c.touch();
      },
      {
        choices: [
          ["pdf", "PDF"],
          ["png", "PNG (ZIP)"],
        ],
      },
    ),
    dpi,
  ];
}
export function drawForm(tab, c) {
  return {
    metadata: metaForm,
    questions: questionsForm,
    passages: passagesForm,
    figures: figuresForm,
    style: stylesForm,
    selection: selectionForm,
  }[tab](c);
}
