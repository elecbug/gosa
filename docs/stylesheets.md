# Stylesheets and page layout

[Home](../README.md) · [Korean](stylesheets.kr.md)

## Style settings

Pass a UTF-8 JSON stylesheet with `--style` for either output format. Include only the settings you want to change. The following file centers the title, leaves a wider left margin for binding and prints an undated worksheet with answer lines and hidden scores.

```json
{
  "layout": {"candidate_fields_columns": 3, "question_number_style": "dotted", "choice_number_style": "circled"},
  "margins_mm": {"left": 22},
  "spacing_mm": {"candidate_fields_top": 6, "questions": 8, "work_space": 20},
  "font_family": {"body": "sans", "title": "Noto Serif CJK KR", "candidate_fields": "body"},
  "font_size_pt": {"body": 10.5, "title": 24, "candidate_fields": 12, "choices": 10},
  "font_weight": {"candidate_fields": 700},
  "font_style": {"instructions": "italic"},
  "tracking_pt": {"title": 0.5},
  "font_color": {"candidate_fields": "#254E78"},
  "stroke_pt": {"header": 1, "candidate_fields": 0.8},
  "alignment": {"title": "center", "page_numbers": "center", "footer_subject": "right"},
  "show": {"date": false, "points": false, "answer_lines": true}
}
```

Try the supplied [example stylesheet](../examples/science.style.json) with the science question bank.

```sh
gosa examples/science.meta.json examples/science.questions.jsonl --style examples/science.style.json -o build/styled-science.pdf
```

| Group | Settings and defaults | Effect |
| --- | --- | --- |
| `layout` | `columns` 2, `candidate_fields_columns` 2, `candidate_fields_position` `"top"` | Choose one or two question columns. Set the number of candidate fields per row independently using a positive integer that fits the text area including the column gaps. Use `"bottom"` to place the fields above the first page’s footer. `choice_layout` defaults to `vertical`. |
| `layout.column_fill` | `"balanced"` (default), `"left-first"` | In a short two-column section, `"balanced"` chooses a break that brings the two printed heights closest together. `"left-first"` fills the left column before continuing in the right, then repeats on the next page. Either mode respects explicit column breaks. |
| `figures` | `width_percent` 100 | Default image width as a percentage of the question column. Each image can override it. |
| `margins_mm` | `top` 17, `right` 17, `bottom` 19, `left` 17 | A4 page margins in millimeters. The bottom margin includes the footer. |
| `spacing_mm` | `columns` 10, `questions` 6, `choices` 1.2, `answer_lines` 7, `work_space` 0 | Column, question and choice gaps, height of each answer line, and additional unruled space per written response, in millimeters. |
| `spacing_mm.candidate_fields_top` | 2.5 at the top, 4 at the bottom | Space above the first row of candidate fields on the exam and student answer sheet, in millimeters. Accepts any nonnegative number. At the bottom, the fields stay fixed while the question area and column divider end earlier as the gap increases. |
| `alignment` | `date` and `page_numbers` default to `"right"`. Other fields default to `"left"`. | Choose `"left"`, `"center"` or `"right"` for each field below. Instructions, prompts, passages and choices also accept `"justify"`. |
| `spacing_mm` | `candidate_row_gap` 2.5, `candidate_column_gap` 6, `instructions_top` 3, `header_bottom` 5 | Row and column gaps for candidate fields, space above instructions and below the header, in millimeters. |
| `spacing_mm` | `blocks` 1.8, `passage_indent` 2.5, `choice_column_gap` 3, `subquestions` 2 | Space before passages, content blocks, first choices and answers, passage indent, choice column gap and space above subquestions, in millimeters. |
| `typography` | `leading_em` 0.62, `block_spacing_pt` 6 | Gap between lines relative to the font size (em) and default block spacing (pt). |
| `stroke_pt` | `header` 1.5, `footer` 0.5, `column_divider` 0.5, `candidate_fields` 0.6, `answer_lines` 0.45, `passage` 1, `table` 0.4 | Widths in points for header, footer, column divider, candidate writing lines, answer lines, passage rule and table borders. Zero hides the line and keeps the space. |
| `colors` | `text` #192c32, `accent` #245850, `muted` #4f6265, `rule` #afbfbe, `instruction_background` #f0f5f3 | Six-digit hex color strings for text, accents, secondary labels, rules and the instruction panel. |
| `show` | `unit`, `difficulty` and `column_divider` default to `false`. Other switches default to `true`. | Select which fields and rules appear, as listed below. |

## Fonts and text styles

Body text defaults to 10 pt sans serif and the title to 26 pt serif. Set each attribute independently. In the example above, candidate fields use the body font at 12 pt in bold.

| Attribute | Values |
| --- | --- |
| `font_family` | `"sans"`, `"serif"`, `"mono"` or a font family installed where GOSA runs. Use `"body"` on other elements to follow the body font. |
| `font_size_pt` | Positive point size, including decimals. |
| `font_weight` | 100 through 900 in steps of 100. Regular is 400 and bold is 700. |
| `font_style` | `"normal"` or `"italic"` |
| `tracking_pt` | Letter spacing in points. Negative values tighten spacing and positive values widen it. |
| `font_color` | A `colors` palette entry (`"text"`, `"accent"`, `"muted"`) or a `"#RRGGBB"` color. |

| Text element | Keys for each attribute |
| --- | --- |
| Base and header | `body`, `title`, `organization`, `date`, `document_label`, `exam_details`, `candidate_fields`, `instructions` |
| Questions | `section_title` for section and shared passage headings, `question_info` for unit and difficulty, `question_number` for questions and subquestions, `prompt`, `points` |
| Materials and choices | `passage`, `shared_passage`, `blocks` for question text blocks, `table`, `code` for inline and block code, `choice_number`, `choices` |
| Teacher answer key | `question_id`, `answer_label`, `answer`, `explanation`, `rubric` |
| Footer | `footer_subject`, `page_numbers` |

Prompts, passages and choice text follow the body size by default. On the exam, question numbers use 110% of body size, unit and difficulty use 85%, and table cells and points use 90%. Candidate fields and exam choice numbers default to 9 pt. Explicit question and choice number styles apply to the teacher key and student sheet too.

Stylesheets store font names. GOSA uses fallback fonts for missing families or glyphs. The available faces determine how weights and italics print. Inline formulas scale with the surrounding text. These settings leave the math font and lettering inside images unchanged.

## Alignment

| Printed item | Stylesheet keys |
| --- | --- |
| Header | `organization`, `date`, `title`, `document_label` (teacher key or student sheet heading) |
| Exam summary and instructions | `exam_details` aligns the form, subject, question count and duration together. `instructions` aligns text inside the instruction box. |
| Candidate information | `candidate_fields` positions an incomplete row of writing fields within the text area, at the top or bottom of the page. Full rows already span the width. |
| Questions | `section_title` aligns section and shared passage headings. `prompt`, `passage` and `choices` align the corresponding question text. |
| Footer on every page | `footer_subject` and `page_numbers` position the subject and current / total page numbers independently. |

The footer uses the width between the page margins. A centered page number stays at the center when the subject is visible. If both labels request the same position, or a long label would overlap a centered neighbor, they print on separate lines. The same rule applies to the organization and date.

## Question and choice numbering

Set `layout.question_number_style` for main questions and `layout.choice_number_style` for multiple-choice options. The example above labels the first question `1.` and its choices ①, ② and ③. The teacher key uses the choice style for correct answers, and the student answer sheet uses it for marking positions. These settings apply to every exam form. Circled numbers above 50 use a drawn circle around the decimal number.

| Value | Printed numbers |
| --- | --- |
| `padded` (question default) | 01, 02, …, 10 |
| `plain` | 1, 2, …, 10 |
| `parenthesized` (choice default) | (1), (2), …, (10) |
| `circled` | ①, ②, …, ⑩ |
| `dotted` | 1., 2., …, 10. |

## Choose what appears

Use JSON booleans in `show` to control visibility across the exam.

| Keys | Where they appear |
| --- | --- |
| `title`, `organization`, `date`, `duration_minutes`, `instructions` | Individual fields in the first-page header. Hiding the title also omits it from the PDF title metadata. |
| `subject` | Subject in the first-page header and each page footer |
| `question_count` | Number of selected questions in the header |
| `candidate_fields` | All candidate information fields declared in the metadata, in their original order |
| `page_numbers` | Current and total pages in the footer |
| `points` | Point value in parentheses at the end of each prompt that specifies one |
| `unit`, `difficulty` | Two independent switches for labels just above each exam question or subquestion. Only fields with a value appear. When both appear, they share a line. |
| `answer_lines` | Ruled writing space below each question. Set this to `false` for a separate answer sheet. Setting it to `true` uses each question’s line count. |
| `column_divider` | Set to `true` to draw a vertical line down the middle of the two-column gutter. It starts below the header and ends above the footer on each page. Single-column papers always use the full text width. |

Hidden fields and answer lines release their space. When every field in a header or footer is hidden, its divider is omitted too. The `language` metadata setting controls the language of printed labels.

## Question overrides

| Field | Behavior |
| --- | --- |
| `work_space_mm` | Written questions and written subquestions inherit `spacing_mm.work_space` on the exam and student answer sheet. Omit the field or use `null` to inherit, set a number to override, or use `0` for no extra space. Multiple-choice items and compound question headings receive no automatic workspace. |
| `choice_layout` | Overrides `layout.choice_layout`. `vertical` prints one choice per row, `horizontal` uses one row, `two-column` uses two cells per row. `auto` measures text against the available width and chooses a row, two columns or a vertical list. |
| `page_break_before` | Start on a new page. |
| `column_break_before` | Start in the next column, or on the next page in single-column flow. |
| `span_columns` | Give the entire question the full text width. Subsequent questions resume their section layout. |
| `keep_together` | `true` keeps a question together if it fits a fresh column. `false` permits splitting. Omit for automatic handling. |
| `min_height_mm` | Reserve at least this height, including the question content. |

Sections can set `columns` to 1 or 2. Within mixed layouts the divider is drawn only in two-column regions. The teacher key and answer sheet stay single-column.
