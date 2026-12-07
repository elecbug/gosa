# Command-line generation

[Home](../README.md) · [Korean](cli.kr.md)

## First paper

Use Python 3.10 or later. From the repository root, run the following commands in a virtual environment.

```sh
python -m pip install .
gosa examples/science.meta.json examples/science.questions.jsonl -o build/science.pdf
```

Open `build/science.pdf` to print the full paper. You can also run the CLI as `python -m gosa`. The Python package includes the typesetting engine. For Korean text, install a system font with Hangul coverage, such as Noto Sans CJK KR and Noto Serif CJK KR.

## Generate a matched exam, key and answer sheet

```sh
gosa examples/assessment.meta.json examples/assessment.questions.jsonl --figures examples/figures \
  --blueprint examples/assessment.blueprint.json --seed 17 --document bundle -o build/assessment
```

A bundle draws once and writes `exam.pdf`, `answer-key.pdf` and `answer-sheet.pdf` into a new or empty directory. With `--format png`, each document gets its own page directory. All three finish rendering before the bundle appears. Use `--document exam` (default), `answer-key` or `answer-sheet` for individual outputs. A seed lets separate invocations reproduce the same draw.

The teacher key includes final numbers, optional bank IDs, scores, answers, explanations and scoring rubrics. Missing answers are labeled on the key. Student copies omit the answers and grading notes. The answer sheet prints a marking position for every choice or writing space for a written response. The key and answer sheet use a single column and fit independently of the exam’s page breaks.

## Choose questions

```sh
# Include positions 2 through 5 and position 8.
gosa examples/science.meta.json examples/science.questions.jsonl --range 2-5,8 -o build/review.pdf

# Draw four questions and reproduce their order with the same seed.
gosa examples/science.meta.json examples/science.questions.jsonl --random 4 --seed 17 -o build/quiz.pdf

# Export the whole paper as 200 DPI images.
gosa examples/science.meta.json examples/science.questions.jsonl --all --format png --dpi 200 -o build/pages
```

Omit the selection flag or pass `--all` to use the whole bank. Ranges use one-based positions in the bank, ignore blank lines, include both endpoints and preserve bank order. Overlapping ranges include each position once. Random selection samples without replacement and prints in draw order. The same bank, seed and Python version reproduce the selection. The printed paper numbers the selected questions starting at 1.

PDF is the default format. Its output path is a file and generating it again replaces that file. For PNG, supply a new or empty directory. Pages are named `page-001.png`, `page-002.png` and so on. The default resolution is 180 DPI.

### Draw by quota and check the score

Define quota rules in a UTF-8 blueprint JSON file. A question must satisfy every field in a rule’s `match`. For `unit` and `difficulty`, give one string or an array of alternatives. For example, `{"unit": ["Light", "Sound"], "difficulty": "Easy"}` draws easy questions from either unit. Leave `unit` or `difficulty` empty (`[]`) or omit it to accept any value for that field. The `type` string and integer `points` are exact matches. An empty match accepts any question.

Set `count` to a positive integer to draw that many questions. Set it to `0`, leave it blank (`null` or `""`), or omit it to include every match. For example, `{"match": {"unit": "Light"}}` includes the entire Light unit. An all-matches rule with no candidates adds zero questions. Fixed-count rules draw distinct questions first and report an error if they cannot be filled. All-matches rules then add any remaining matches once, in rule order. The target score includes every distinct question.

```json
{
  "quotas": [
    {"count": 8, "match": {"type": "choice", "points": 10}},
    {"count": 2, "match": {"type": "written", "points": 10}}
  ],
  "total_points": 100
}
```

```sh
gosa examples/assessment.meta.json examples/assessment.questions.jsonl --figures examples/figures \
  --blueprint examples/assessment.blueprint.json --seed 17 --check
```

`--check` prints JSON with each quota’s candidate and selected counts, the points assigned, unscored questions, missing answers, the seed and the final mapping from printed numbers to bank positions and IDs. It does not write output files. Use the reported seed to replay an unseeded random preview. Set `--total-points N` with any selection mode or set `total_points` in the blueprint. With random counts or quotas, the generator searches for a selection satisfying the requested counts and total. Whole-bank and range selection check the specified questions. A scored draw excludes unscored questions. An impossible combination fails before publication.

## Generate and reprint forms

Run these commands from the repository root. Form A keeps the selected question order. Later forms shuffle question groups within each section. Questions sharing a passage stay together in bank order. Use `--keep-question-order` to keep the same question order across forms. When there are fewer possible orders than forms, an order can repeat. Choices in every question and subquestion keep their original numbers, so an explanation such as “Answer 4” applies to every form.

```sh
gosa examples/forms.meta.json examples/forms.questions.jsonl --figures examples/figures --forms 3 --seed 17 --document bundle -o build/forms
gosa examples/forms.meta.json examples/forms.questions.jsonl --figures examples/figures --manifest build/forms/B/form.manifest.json --document bundle -o build/reprint-B
```

`--forms N` accepts 1–26. Each lettered directory contains the requested documents and `form.manifest.json` with final bank positions, question IDs and choice IDs (including subquestions). Replay reads those orders directly and checks the original question bank fingerprint. Keep the same metadata, stylesheet, figures and fonts for matching print layout. Use `--manifest` without other selection or seed flags.

New manifests use version 2 so the bank fingerprint distinguishes an inherited workspace from an explicit zero. Version 1 manifests can still be replayed.
