# Question content

[Home](../README.md) · [Korean](question-content.kr.md)

## Markdown and inline LaTeX

Use Markdown in prompts, choices, passages, text blocks, table cells, written answers, explanations, rubrics and the printed title, organization, subject, date and instructions. Identifiers, filenames and candidate field labels are plain strings. Use Command in place of Ctrl on macOS.

| Format | Source | Editor shortcut |
| --- | --- | --- |
| Bold | `**important**` | Ctrl+B |
| Italic | `*variable*` | Ctrl+I |
| Underline | `<u>label</u>` | Ctrl+U |
| Strikethrough | `~~old value~~` | Ctrl+Shift+X |
| Inline code | `` `print(x)` `` | Ctrl+E |
| Code block | Surround lines with three backticks, optionally followed by a language on the opening line | Ctrl+Shift+C |
| Inline LaTeX | `$\frac{a}{b}$` | Ctrl+Shift+M |

For example, this JSONL record prints a fraction in the prompt and literal code in the passage. JSON strings escape each LaTeX backslash with a second backslash. In the form editor, enter the LaTeX directly. Escape a literal dollar sign in prose as `\$`. Fenced code preserves indentation and treats Markdown and dollar signs literally.

```jsonl
{"prompt":"Find **half** of $\\frac{3}{4}$.","passage":"```python\nvalue = 3 / 4\nprint(value / 2)\n```","answer":"$\\frac{3}{8}$"}
```

## Shared passages

Add a `passages` object to the metadata. Each key is a passage ID and its value is either a string or an array of content blocks. Reference the ID from any number of bank entries. For example, metadata containing `"passages": {"trial": "The sample was observed twice."}` supplies the text for this bank entry.

```jsonl
{"id":"Q12","passage_id":"trial","prompt":"How many observations were made?","answer":"Two."}
```

To print the shared material across both columns before its questions, use a passage object with `blocks` and `"span_columns": true`. The questions resume their section’s column layout.

Selection still counts individual questions. The first selected member determines where its group appears. Selected members of that group print together in original bank order, under one passage labeled with their final numbers, such as `[2–4]` or `[2]`. Unselected members are left out. All three documents use the resulting order.

## Ordered content and print layout

The following JSON object is shown across lines for readability. Put it on one line in a JSONL file.

```json
{
  "prompt": "Calculate the speed using the measurements.",
  "blocks": [
    {"type": "text", "text": "Use the mean time from the two trials."},
    {"type": "table", "header": true, "rows": [["Trial", "Time (s)"], [1, 4], [2, 6]]},
    {"type": "math", "latex": "v = \\frac{d}{t}"},
    {"type": "image", "file": "apparatus.png", "width_mm": 40, "keep_with_next": true}
  ],
  "choices": ["2 m/s", "4 m/s"],
  "answer": 2
}
```

Math blocks accept LaTeX expressions including fractions and matrices. They render locally as vector graphics. Text blocks support Markdown. For literal code, use `{"type":"code","text":"if x:\n    print(x)"}`. Table rows must be nonempty and rectangular, with string or numeric cells. The optional header row repeats when a table spans pages. Image blocks use the same folder and width settings as `figures`. A block with `keep_with_next: true` stays with the following block, including the first choice after a question’s last block. A chain taller than the printable area can split. Use `page_break_before` on a question to start a new page in either column layout.

The [assessment metadata](../examples/assessment.meta.json), [question bank](../examples/assessment.questions.jsonl) and [blueprint](../examples/assessment.blueprint.json) form a runnable example.

## Insert images

Pass the image directory with `--figures`. List filenames from that directory in each question’s `figures` array, in print order. Only the selected questions need their image files present. Photos such as JPEG and PNG and diagrams such as SVG work with both PDF and PNG output.

```sh
gosa examples/science.meta.json examples/illustrated.questions.jsonl --figures examples/figures --style examples/science.style.json -o build/illustrated.pdf
```

```jsonl
{"prompt":"Compare the photographs.","figures":["overview.jpg",{"file":"detail.png","width_percent":75},{"file":"scale.png","width_mm":30}],"answer_lines":3}
```

A filename alone uses the stylesheet’s `figures.width_percent`. For a per-image width, supply either `width_percent` (greater than 0, up to 100) or `width_mm` (a positive print width in millimeters). Images keep their aspect ratio and fit within the column width and the printable page height. For the Python API, pass the directory as `figures_dir="examples/figures"`.

## Choice objects

Each option can be a string or an object with `id`, `text` and `blocks`. Supply nonempty text, blocks, or both. IDs must be unique within that question. An omitted ID uses the original one-based position as a string. Use a number for an answer by position or a string for an answer by ID. Arrays support multiple correct choices. Every new form prints choices in the order given. Older banks that specify `fixed` are still supported.

```jsonl
{"prompt":"Identify the diagram.","choice_layout":"two-column","choices":[{"id":"moon","blocks":[{"type":"image","file":"moon-phases.svg","width_percent":90}]},{"id":"other","text":"None of these"}],"answer":"moon"}
```

Image widths in choices refer to the available width inside the choice cell.
