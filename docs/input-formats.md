# Metadata and question banks

[Home](../README.md) · [Korean](input-formats.kr.md)

## Metadata JSON

Save the metadata as a single UTF-8 JSON object. An empty object is valid. A missing, null or blank `title` leaves the printed title empty. The following example prints two labeled spaces for candidate information and uses English labels for time and point values.

```json
{
  "title": "Earth and Moon",
  "organization": "Hanbit Middle School",
  "subject": "Earth Science",
  "candidate_fields": ["Name", "Student ID"],
  "date": "June 18, 2026",
  "duration_minutes": 45,
  "language": "en",
  "instructions": "Show your reasoning in the space provided."
}
```

`candidate_fields` is an optional array of nonempty labels. Each label gets a writing line on the first page. Fields fill each row from left to right, with two fields per row by default. For example, `"layout": {"candidate_fields_position": "bottom", "candidate_fields_columns": 3}` prints three fields per row below the question area. Omitting the array or using `[]` produces no candidate fields. For an anonymous exam, use `"show": {"candidate_fields": false}` to hide them.

`duration_minutes` is a positive integer. Title, organization, subject, date and instructions are strings. `language` accepts `ko` (default) or `en`. Use the desired display format for `date`.

## Question bank JSONL

Write one JSON object per line in a UTF-8 file. Use `\n` inside a JSON string for a line break.

To print a blank exam form, use an empty JSONL file with the default whole-bank selection, or choose **New exam → Blank exam** in the web editor. The preview, PDF and PNG use the same header, candidate fields, column divider and footer settings as a populated exam.

While drafting, a question with an empty prompt still prints its number and available content. If an input error prevents the editor from assembling the exam, the preview identifies the problem and shows a zero-question form. Downloads report the error until the input is corrected. The editor uses the project's printable metadata and stylesheet where possible. **Check selection** and CLI `--check` still validate the actual questions and selection.

```jsonl
{"prompt":"Which object orbits Earth?","choices":["The Moon","The Sun","Mars"],"points":2}
{"prompt":"When was the shadow shortest? Explain your reasoning.","passage":"09:00 — 82 cm\n12:00 — 34 cm\n15:00 — 71 cm","answer_lines":3,"points":4}
```

| Field | Type | Printed content |
| --- | --- | --- |
| `prompt` | String | Question text. May be blank during layout. The selection check requires a nonempty prompt. |
| `passage` | String | Reading or observation below the prompt |
| `figures` | Array of filenames or image objects | Centered images below the prompt and passage, before the choices |
| `choices` | Array of strings or objects | Options in print order, with optional IDs and content blocks |
| `answer_lines` | Nonnegative integer | Number of ruled lines for handwriting, default 0 |
| `points` | Nonnegative integer | Score after the prompt, as in `04 Which object orbits Earth? (2 pts)`. Omitted when absent. |
| `id` | Unique nonempty string | Stable bank identifier in the preview and teacher key |
| `answer` | Choice number or ID, array of distinct choices, or written response string | One-based positions or IDs for the correct choices, or the model answer for a written question |
| `explanation`, `rubric` | Strings | Teacher-only explanation and scoring criteria |
| `unit`, `difficulty`, `type` | Strings | Quota filters. Type defaults to `choice` when choices are present and `written` otherwise. |
| `passage_id` | String | Reference to a shared passage in the metadata |
| `blocks` | Ordered array | Text, math, code, tables and images between the passage/figures and the choices |
| `page_break_before` | Boolean | Begin this question on a fresh exam page. Ignored for the first selected question. |
| `section`, `subquestions` | String, array | Section ID and lettered parts, described below |
| `work_space_mm` | Nonnegative number or `null` | Additional unruled workspace in millimeters. Written responses inherit `spacing_mm.work_space` when omitted or `null`. A number overrides it, including `0`. Applies on the exam and student answer sheet. |

Short two-column papers balance the printed question heights by default. To fill the left column before starting the right, set `"layout": {"column_fill": "left-first"}` in the stylesheet. Single-column papers flow from top to bottom. Longer papers continue onto additional pages.

## Sections and compound questions

Declare `"sections": {"analysis": {"title": "Data analysis", "columns": 1}}` in metadata. Set `"section": "analysis"` on its questions. Sections appear in order of first selection. All questions using one shared passage must belong to the same section. Omit `columns` to inherit the stylesheet.

Use `subquestions` for one level of lettered parts. Each part accepts a prompt, points, choices or a written answer, explanation, rubric, blocks, figures, `answer_lines` and `work_space_mm`. When all parts specify points, the parent total is their sum. An explicit total must agree. Otherwise set the parent points explicitly to include it in a target-score draw. The key and answer sheet use the same parent and part labels.

```jsonl
{"prompt":"Analyze the observations.","subquestions":[{"prompt":"List two changes.","points":2,"answer_lines":2,"answer":"Temperature and mass."},{"prompt":"Which quantity was constant?","points":1,"choices":["Volume","Mass"],"answer":1}]}
```

See [choice objects and images](question-content.md) and [question layout](stylesheets.md).
