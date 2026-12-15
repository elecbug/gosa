#let exam = json(bytes(sys.inputs.exam))
#let meta = exam.meta
#let bank = exam.questions
#let style = exam.style
#let show-field = style.show
#let visible-text(key) = if show-field.at(key) { meta.at(key) } else { "" }
#let subject = visible-text("subject")
#let ko = meta.language == "ko"
#let accent = rgb(style.colors.accent)
#let muted = rgb(style.colors.muted)
#let rule = rgb(style.colors.rule)
#let sans = ("DejaVu Sans", "Noto Sans CJK KR", "Malgun Gothic", "Apple SD Gothic Neo")
#let serif = ("Libertinus Serif", "Noto Serif CJK KR", "Batang", "AppleMyungjo")
#let mono = ("DejaVu Sans Mono", "Noto Sans Mono CJK KR", "Courier New") + sans
#let families(name) = (sans: sans, serif: serif, mono: mono).at(name, default: (name,) + sans)
#let type-options(role, size: none, tone: none) = {
  let options = (:)
  let family = style.font_family.at(role)
  let points = style.font_size_pt.at(role)
  let weight = style.font_weight.at(role)
  let face = style.font_style.at(role)
  let tracking = style.tracking_pt.at(role)
  let color = style.font_color.at(role)
  if family != none { options.font = families(if family == "body" { style.font_family.body } else { family }) }
  if points != none { options.size = points * 1pt } else if size != none { options.size = size }
  if weight != none { options.weight = weight }
  if face != none { options.style = face }
  if tracking != none { options.tracking = tracking * 1pt }
  if color != none { options.fill = rgb(style.colors.at(color, default: color)) }
  else if tone != none { options.fill = tone }
  options
}
#let styled(role, body, ..args) = text(..type-options(role, ..args), body)
#let stroke(key, color) = {
  let width = style.stroke_pt.at(key)
  // A zero-width PDF stroke alone can still print as a hairline.
  width * 1pt + if width == 0 { rgb("#00000000") } else { color }
}
#let spacing = style.spacing_mm
#let margins = (
  left: style.margins_mm.left * 1mm, right: style.margins_mm.right * 1mm,
  top: style.margins_mm.top * 1mm, bottom: style.margins_mm.bottom * 1mm,
)
#let gutter = spacing.columns * 1mm
#let document-kind = exam.document
#let column-count = if document-kind == "exam" { style.layout.columns } else { 1 }
#let body-width = 210mm - margins.left - margins.right
#let column-width = (body-width - (column-count - 1) * gutter) / column-count
#let body-height = 297mm - margins.top - margins.bottom
#let gap = spacing.questions * 1mm
#let fields = if show-field.candidate_fields and document-kind != "answer-key" { meta.candidate_fields } else { () }
#let bottom-fields = fields.len() > 0 and style.layout.candidate_fields_position == "bottom"
#let field-clearance = spacing.candidate_fields_top * 1mm

#let aligned(mode, content) = {
  if mode == "justify" {
    set par(justify: true)
    content
  } else if mode == "center" { align(center, content) }
  else if mode == "right" { align(right, content) }
  else { content }
}

#let field-grid = {
  let count = style.layout.candidate_fields_columns
  let column-gap = spacing.candidate_column_gap * 1mm
  let width = calc.max(0pt, (body-width - (count - 1) * column-gap) / count)
  grid(columns: (1fr,), row-gutter: spacing.candidate_row_gap * 1mm, ..fields.chunks(count).map(row => {
    aligned(style.alignment.candidate_fields,
      grid(columns: (width,) * row.len(), column-gutter: column-gap,
        ..row.map(label => grid(columns: (auto, 1fr), gutter: 2mm, align: bottom,
          styled("candidate_fields", label), line(length: 100%, stroke: stroke("candidate_fields", muted))))))
  }))
}

// Anchor both labels to the text area. Use separate rows when their requested positions overlap.
#let info-row(first, first-mode, second, second-mode) = {
  if first == none { aligned(second-mode, second) }
  else if second == none { aligned(first-mode, first) }
  else { layout(size => {
    let slots = (:)
    slots.insert(first-mode, first)
    slots.insert(second-mode, second)
    let separate = first-mode == second-mode
    if not separate and "center" in slots {
      let side = slots.at("left", default: slots.at("right", default: []))
      separate = measure(slots.center).width + 2 * (measure(side).width + 4mm) > size.width
    }
    if separate {
      grid(columns: (1fr,), row-gutter: 3pt, aligned(first-mode, first), aligned(second-mode, second))
    } else if "center" in slots {
      grid(columns: (1fr, auto, 1fr), align: (left, center, right),
        slots.at("left", default: []), slots.center, slots.at("right", default: []))
    } else {
      let half = (size.width - 4mm) / 2
      let widths = if measure(slots.right).width <= half { (1fr, auto) }
        else if measure(slots.left).width <= half { (auto, 1fr) } else { (1fr, 1fr) }
      grid(columns: widths, align: (left, right), column-gutter: 4mm, slots.left, slots.right)
    }
  }) }
}

#let code-block(source) = block(width: 100%, inset: 2mm, radius: 2pt,
  fill: rgb(style.colors.instruction_background), layout(size => {
    let wrapped = source.replace(regex("\\S+"), token => {
      if measure(raw(token.text)).width <= size.width { token.text }
      else { token.text.clusters().join("\u{200b}") }
    })
    align(left, raw(wrapped, block: true))
  }))
#let inline-parts(parts, limit) = {
  for part in parts {
    if type(part) == str { text(part) }
    else if part.kind == "strong" { text(weight: "bold", inline-parts(part.children, limit)) }
    else if part.kind == "em" { text(style: "italic", inline-parts(part.children, limit)) }
    else if part.kind == "s" { strike(inline-parts(part.children, limit)) }
    else if part.kind == "u" { underline(inline-parts(part.children, limit)) }
    else if part.kind == "code" { raw(part.text) }
    else if part.kind == "code_block" { code-block(part.text) }
    else if part.kind == "math" {
      context {
        let natural = (part.width_em * 1em).to-absolute()
        let width = calc.min(natural, limit)
        let scale = width / natural
        box(baseline: part.depth_em * scale * 1em, image(bytes(part.svg), alt: part.latex, width: width))
      }
    }
  }
}
#let prose(value, limit: column-width) = if type(value) == str { text(value) } else { inline-parts(value.parts, limit) }

#let has-title = show-field.title and meta.title != ""
#set document(title: if type(meta.title) == str { meta.title } else { meta.title.plain }) if has-title
#set text(..type-options("body"), lang: meta.language)
#show raw: set text(..type-options("code"))
#set par(leading: style.typography.leading_em * 1em)
#set block(spacing: style.typography.block_spacing_pt * 1pt)
#set page(
  paper: "a4", margin: margins,
  background: if document-kind == "exam" and show-field.column_divider { context {
    let page = here().page()
    let markers = query(<column-start>)
    for (i, mark) in markers.enumerate() {
      let start = mark.location().position()
      let next = markers.at(i + 1, default: none)
      let end = if next != none { next.location().position() }
      if mark.value == 2 and page >= start.page and (end == none or page <= end.page) {
        let y = if page == start.page { start.y } else { margins.top }
        let bottom = 297mm - margins.bottom
        if end != none and page == end.page { bottom = calc.min(bottom, end.y) }
        if bottom-fields and page == 1 {
          bottom = calc.min(bottom, locate(<candidate-panel>).position().y - field-clearance)
        }
        if bottom > y {
          place(top + left, dx: margins.left + body-width / 2, dy: y,
            line(end: (0pt, bottom - y), stroke: stroke("column_divider", rule)))
        }
      }
    }
  } },
  footer: if subject != "" or show-field.page_numbers { context [
    #line(length: 100%, stroke: stroke("footer", rule))
    #v(2pt)
    #info-row(
      if subject != "" { styled("footer_subject", prose(subject, limit: body-width)) }, style.alignment.footer_subject,
      if show-field.page_numbers { styled("page_numbers", counter(page).display("1 / 1", both: true)) },
      style.alignment.page_numbers,
    )
  ] },
)

#let masthead = {
  let org = visible-text("organization")
  let date = visible-text("date")
  let instructions = if document-kind == "exam" { visible-text("instructions") } else { "" }
  let details = ()
  if "form" in exam { details.push(if ko { exam.form + "형" } else { "Form " + exam.form }) }
  if subject != "" { details.push(prose(subject)) }
  if show-field.question_count {
    details.push(if ko { str(bank.len()) + "문항" } else {
      str(bank.len()) + if bank.len() == 1 { " question" } else { " questions" }
    })
  }
  if show-field.duration_minutes and meta.duration_minutes != none {
    details.push(str(meta.duration_minutes) + if ko { "분" } else { " min" })
  }
  let top-fields = fields.len() > 0 and not bottom-fields
  let has-banner = org != "" or date != ""
  let has-details = details.len() > 0 or top-fields
  if has-banner {
    info-row(
      if org != "" { styled("organization", prose(org, limit: body-width)) }, style.alignment.organization,
      if date != "" { styled("date", prose(date, limit: body-width)) }, style.alignment.date,
    )
    v(2.5mm)
  }
  if has-banner or has-title or has-details or instructions != "" or document-kind != "exam" {
    line(length: 100%, stroke: stroke("header", accent))
    v(3mm)
    if document-kind != "exam" {
      aligned(style.alignment.document_label, styled("document_label", if document-kind == "answer-key" {
        if ko { "교사용 정답·해설" } else { "Teacher answer key" }
      } else { if ko { "학생용 답안지" } else { "Student answer sheet" } }))
      v(2mm)
    }
    if has-title {
      aligned(style.alignment.title, styled("title", prose(meta.title, limit: body-width)))
      v(3mm)
    }
    if details.len() > 0 {
      aligned(style.alignment.exam_details, styled("exam_details", details.join("   ·   ")))
    }
    if top-fields {
      v(field-clearance)
      field-grid
    }
    if instructions != "" {
      v(spacing.instructions_top * 1mm)
      block(width: 100%, inset: (x: 3mm, y: 2.4mm), fill: rgb(style.colors.instruction_background),
        aligned(style.alignment.instructions, styled("instructions", prose(instructions, limit: body-width - 6mm))))
    }
    v(spacing.header_bottom * 1mm)
  }
}

#let question-image(fig) = layout(size => {
  let column-width = size.width
  let path = "/" + fig.file
  let width = if "width_mm" in fig { calc.min(column-width, fig.width_mm * 1mm) } else {
    column-width * (fig.at("width_percent", default: style.figures.width_percent) / 100)
  }
  let picture = image(path, width: width)
  if measure(picture).height > body-height { image(path, height: body-height) } else { picture }
})

#let table-cell(value) = styled("table", prose(value), size: 0.9em)
#let rich-content(entry, role) = {
  if entry.type == "text" { styled(role, prose(entry.text)) }
  else if entry.type == "code" { code-block(entry.text) }
  else if entry.type == "math" { layout(size => {
    let formula = image(bytes(entry.svg), alt: entry.latex)
    let width = calc.min(measure(formula).width, size.width)
    align(center, image(bytes(entry.svg), alt: entry.latex, width: width))
  }) }
  else if entry.type == "image" { align(center, question-image(entry.figure)) }
  else if entry.type == "table" {
    let rows = entry.rows
    let cells = rows.flatten().map(table-cell)
    let n = rows.first().len()
    table(columns: (1fr,) * n, inset: 1.6mm, stroke: stroke("table", rule),
      ..(if entry.header { (table.header(..cells.slice(0, n)),) + cells.slice(n) } else { cells }))
  }
}

#let print-parts(parts) = {
  let run = ()
  for (i, part) in parts.enumerate() {
    run.push(part)
    if not part.keep or i == parts.len() - 1 {
      v(run.first().gap)
      if run.len() == 1 { part.body } else {
        let combined = {
          for (j, piece) in run.enumerate() {
            if j > 0 { v(piece.gap) }
            piece.body
          }
        }
        layout(size => block(width: 100%, spacing: 0pt,
          breakable: measure(combined, width: size.width).height > body-height, combined))
      }
      run = ()
    }
  }
}

#let parts-for(entries, role: "blocks") = entries.map(b => (
  body: rich-content(b, role), keep: b.keep_with_next, gap: spacing.blocks * 1mm,
))
#let number-patterns = (plain: "1", parenthesized: "(1)", circled: "①", dotted: "1.")
#let number-label(kind, n) = {
  if kind == "padded" {
    if n < 10 { "0" + str(n) } else { str(n) }
  } else if kind == "circled" and n > 50 {
    // Unicode provides circled decimal characters through 50.
    let digits = str(n)
    let radius = 0.2em * digits.len() + 0.06em
    context box(baseline: -0.18em, circle(radius: radius, inset: 0pt, stroke: 0.04em + text.fill,
      align(center + horizon, text(size: 0.56em, top-edge: "cap-height", bottom-edge: "baseline", digits))))
  } else {
    numbering(number-patterns.at(kind), n)
  }
}
#let question-label = number-label.with(style.layout.question_number_style)
#let choice-label = number-label.with(style.layout.choice_number_style)
#let score(points) = if show-field.points and points != none {
  let unit = if ko { "점" } else if points == 1 { " pt" } else { " pts" }
  [~#box(styled("points", "(" + str(points) + unit + ")", size: 0.9em))]
}

#let choice-parts(q, width) = {
  let choices = q.choices
  if choices.len() == 0 { return () }
  let marker(n) = styled("choice_number", choice-label(n), size: 9pt, tone: accent)
  let column-gap = spacing.choice_column_gap * 1mm
  let mode = if q.choice_layout == none { style.layout.choice_layout } else { q.choice_layout }
  let count = 1
  if mode == "two-column" { count = calc.min(2, choices.len()) }
  if mode == "horizontal" { count = choices.len() }
  if mode == "auto" {
    let widest = 0pt
    for (i, choice) in choices.enumerate() {
      let content-width = measure(styled("choices", prose(choice.text))).width
      for b in choice.blocks {
        let preferred = if b.type == "text" { measure(styled("choices", prose(b.text))).width }
          else if b.type == "code" { measure(raw(b.text)).width + 4mm }
          else if b.type == "math" { measure(image(bytes(b.svg))).width }
          else if b.type == "table" {
            b.rows.flatten().map(cell => measure(table-cell(cell)).width + 3.2mm).sorted().last() * b.rows.first().len()
          } else { b.figure.at("width_mm", default: 32) * 1mm }
        content-width = calc.max(content-width, preferred)
      }
      widest = calc.max(widest, content-width + measure(marker(i + 1)).width + 3mm)
    }
    if widest * choices.len() + column-gap * (choices.len() - 1) <= width { count = choices.len() }
    else if widest * 2 + column-gap <= width { count = 2 }
  }
  let rows = ()
  for start in range(0, choices.len(), step: count) {
    let cells = ()
    let cell-width = (width - (count - 1) * column-gap) / count
    for i in range(start, calc.min(start + count, choices.len())) {
      let c = choices.at(i)
      let label = marker(i + 1)
      cells.push(grid(columns: (auto, 1fr), gutter: 1.8mm,
        label,
        aligned(style.alignment.choices, {
          if c.text != "" {
            styled("choices", prose(c.text, limit: calc.max(1pt, cell-width - measure(label).width - 2mm)))
          }
          print-parts(parts-for(c.blocks, role: "choices"))
        })))
    }
    rows.push((body: grid(columns: (1fr,) * count, column-gutter: column-gap, ..cells),
      keep: false, gap: if start == 0 { spacing.blocks * 1mm } else { spacing.choices * 1mm }))
  }
  rows
}

#let shared-passage(number, q) = {
  let span = if q.passage_end == number { str(number) } else { str(number) + "–" + str(q.passage_end) }
  aligned(style.alignment.section_title,
    styled("section_title", "[" + span + "] " + if ko { "공통 자료" } else { "Shared material" }))
  print-parts(parts-for(q.shared_blocks, role: "shared_passage"))
  v(3mm)
}

#let workspace(q) = {
  let height = if q.work_space_mm != none { q.work_space_mm }
    else if q.choices.len() == 0 and q.subquestions.len() == 0 { spacing.work_space }
    else { 0 }
  if height > 0 { v(height * 1mm, weak: false) }
}

#let question(number, q, width, sub: false) = {
  if "shared_blocks" in q and not q.shared_span { shared-passage(number, q) }
  let details = ()
  if show-field.unit and q.unit != "" {
    details.push((if ko { "단원: " } else { "Unit: " }) + q.unit)
  }
  if show-field.difficulty and q.difficulty != "" {
    details.push((if ko { "난이도: " } else { "Difficulty: " }) + q.difficulty)
  }
  if details.len() > 0 {
    block(width: 100%, sticky: true, above: 0pt, below: 1mm,
      aligned(style.alignment.prompt, styled("question_info", details.join("  ·  "), size: 0.85em)))
  }
  let label = if sub { numbering("(a)", number) } else { question-label(number) }
  aligned(style.alignment.prompt, [
    #styled("question_number", label, size: 1.1em)~#styled("prompt", prose(q.prompt, limit: width))#score(q.points)
  ])
  if q.passage != "" {
    v(spacing.blocks * 1mm)
    let indent = spacing.passage_indent * 1mm
    block(width: 100%, inset: (left: indent), stroke: (left: stroke("passage", rule)),
      aligned(style.alignment.passage, styled("passage", prose(q.passage, limit: calc.max(1pt, width - indent)))))
  }
  for fig in q.figures {
    v(spacing.blocks * 1mm)
    align(center, question-image(fig))
  }
  let parts = parts-for(q.blocks)
  print-parts(parts + choice-parts(q, width))
  if show-field.answer_lines {
    for _ in range(q.answer_lines) {
      block(width: 100%, height: spacing.answer_lines * 1mm,
        stroke: (bottom: stroke("answer_lines", rule)))[]
    }
  }
  workspace(q)
  for (i, part) in q.subquestions.enumerate() {
    v(spacing.subquestions * 1mm)
    question(i + 1, part, width, sub: true)
  }
}

#let companion(number, q, sub: false) = {
  styled("question_number", if sub { numbering("(a)", number) } else { question-label(number) })
  h(2mm)
  if document-kind == "answer-key" {
    styled("prompt", prose(q.prompt))
    score(q.points)
    if q.id != "" { [ #styled("question_id", "[" + q.id + "]")] }
    v(spacing.blocks * 1mm)
    let answer = if q.answer == none { if ko { "미입력" } else { "Not provided" } }
      else if type(q.answer) == array { q.answer.map(n => styled("choice_number", choice-label(n))).join(", ") }
      else { prose(q.answer) }
    if q.answer != none or q.subquestions.len() == 0 {
      styled("answer_label", if ko { "정답  " } else { "Answer  " }); styled("answer", answer)
    }
    if q.explanation != "" {
      v(1mm)
      styled("explanation", [#(if ko { "해설  " } else { "Explanation  " })#prose(q.explanation)])
    }
    if q.rubric != "" {
      v(1mm)
      styled("rubric", [#(if ko { "채점 기준  " } else { "Rubric  " })#prose(q.rubric)])
    }
  } else if q.choices.len() > 0 {
    for i in range(q.choices.len()) {
      styled("choice_number", choice-label(i + 1))
      h(spacing.choice_column_gap * 1mm, weak: true)
    }
  } else {
    if q.subquestions.len() == 0 or q.answer_lines > 0 {
      for _ in range(calc.max(1, q.answer_lines)) {
          block(width: 100%, height: spacing.answer_lines * 1mm, stroke: (bottom: stroke("answer_lines", rule)))[]
      }
    }
    workspace(q)
  }
  for (i, child) in q.subquestions.enumerate() { v(spacing.subquestions * 1mm); companion(i + 1, child, sub: true) }
}

#if bottom-fields {
  place(bottom, float: true, clearance: field-clearance, [#field-grid <candidate-panel>])
}
#masthead
#let print-run(entries, first, count) = context {
  let column-width = (body-width - (count - 1) * gutter) / count
  let items = entries.map(e => {
    if document-kind == "exam" { question(e.n, e.q, column-width) } else { companion(e.n, e.q) }
  })
  let natural = items.map(item => measure(item, width: column-width).height)
  let heights = natural.enumerate().map(pair => calc.max(pair.last(),
    if document-kind == "exam" { entries.at(pair.first()).q.min_height_mm * 1mm } else { 0pt }))
  let available = body-height
  if first {
    available -= measure(masthead, width: body-width).height
    if bottom-fields { available -= measure(field-grid, width: body-width).height + field-clearance }
  }
  let total = heights.sum() + gap * (items.len() - 1)
  let split = none
  // Left-first uses natural overflow. Only balanced layout inserts a break based on measured heights.
  if (count == 2 and style.layout.column_fill == "balanced" and not entries.any(e => e.force)
      and items.len() > 1 and total <= 2 * available + gap) {
    let left = 0pt
    let best = none
    for i in range(1, items.len()) {
      left += heights.at(i - 1)
      let right = total - left - gap
      let distance = calc.abs(left - right)
      if calc.max(left, right) <= available and (best == none or distance < best) {
        best = distance
        split = i
      }
      left += gap
    }
  }
  [#metadata(count) <column-start>]
  columns(count, gutter: gutter, {
    for (i, item) in items.enumerate() {
      let e = entries.at(i)
      if i == split or (e.force and i > 0) { colbreak() }
      let minimum = if document-kind == "exam" { e.q.min_height_mm * 1mm } else { 0pt }
      block(width: 100%, breakable: e.q.keep_together == false or heights.at(i) > (if e.q.keep_together == true { body-height } else { available }),
        above: 0pt, below: gap, {
          item
          if minimum > natural.at(i) { v(minimum - natural.at(i), weak: false) }
        })
    }
  })
}
#{
  let entries = ()
  let first = true
  let current = column-count
  let previous-section = none
  for (i, q) in bank.enumerate() {
    let section = meta.sections.at(q.section, default: (:))
    let section-cols = section.at("columns", default: none)
    let count = if document-kind != "exam" or q.span_columns { 1 }
      else if section-cols != none { section-cols } else { column-count }
    let new-section = q.section != previous-section
    let force = document-kind == "exam" and q.column_break_before
    let page = document-kind == "exam" and (q.page_break_before or (force and count == 1))
    let wide-passage = document-kind == "exam" and q.at("shared_span", default: false)
    let title = if new-section { section.at("title", default: "") } else { "" }
    if entries.len() > 0 and (page or count != current or new-section or wide-passage) {
      print-run(entries, first, current)
      if page { pagebreak() } else { v(gap, weak: true) }
      entries = ()
      first = false
    }
    if title != "" or wide-passage {
      [#metadata(1) <column-start>]
      if title != "" { block(width: 100%, sticky: true, below: 2mm,
        aligned(style.alignment.section_title, styled("section_title", title))) }
      if wide-passage { shared-passage(i + 1, q) }
    }
    current = count
    previous-section = q.section
    entries.push((q: q, n: i + 1, force: force))
  }
  if entries.len() > 0 { print-run(entries, first, current) }
  else { [#metadata(column-count) <column-start>] }
}
