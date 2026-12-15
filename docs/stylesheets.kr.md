# 스타일과 페이지 조판

[처음으로](../README.kr.md) · [English](stylesheets.md)

## 스타일 설정

PDF·PNG 모두 `--style`로 UTF-8 JSON 파일을 전달합니다. 바꾸려는 항목만 입력하면 나머지는 기본값을 사용합니다. 다음 예시는 제목을 가운데 정렬하고 제본용 왼쪽 여백을 넓히며, 날짜와 배점을 숨기고 답안 줄을 표시합니다.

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

과학 문제은행에 [예제 스타일](../examples/science.style.json)을 적용해 볼 수 있습니다.

```sh
gosa examples/science.meta.json examples/science.questions.jsonl --style examples/science.style.json -o build/styled-science.pdf
```

| 그룹 | 항목과 기본값 | 효과 |
| --- | --- | --- |
| `layout` | `columns` 2, `candidate_fields_columns` 2, `candidate_fields_position` `"top"` | 문제 본문은 1단 또는 2단입니다. 수험자 칸 수는 열 간격을 포함해 본문 너비에 들어가는 양의 정수로 지정합니다. `"bottom"`으로 첫 페이지 꼬리말 위에 배치합니다. 기본 `choice_layout`은 `vertical`입니다. |
| `layout.column_fill` | `"balanced"`(기본값), `"left-first"` | 짧은 2단 영역에서 높이 우선(`"balanced"`)은 두 단의 인쇄 높이 차이가 가장 작은 위치에서 단을 나눕니다. 왼쪽 우선(`"left-first"`)은 왼쪽 단을 채운 뒤 오른쪽 단으로 넘어가며, 다음 페이지에서도 같은 순서로 채웁니다. 두 방식 모두 문항에 지정한 단 나누기를 따릅니다. |
| `figures` | `width_percent` 100 | 단 너비에 대한 기본 이미지 너비(%). 그림별 너비로 덮어쓸 수 있습니다. |
| `margins_mm` | `top` 17, `right` 17, `bottom` 19, `left` 17 | A4 여백(mm). 아래 여백은 꼬리말을 포함합니다. |
| `spacing_mm` | `columns` 10, `questions` 6, `choices` 1.2, `answer_lines` 7, `work_space` 0 | 단·문항·선지 사이 간격, 답안 줄 높이, 서술형 응답마다 추가할 줄 없는 풀이 공간의 높이(mm) |
| `spacing_mm.candidate_fields_top` | 상단 배치 2.5, 하단 배치 4 | 시험지와 학생용 답안지에서 수험자 정보 첫 행 위의 여백(mm)입니다. 0 이상의 수를 입력합니다. 하단 배치에서는 수험자 칸의 위치를 고정하고 그 위의 본문과 단 구분선이 끝나는 위치를 조정합니다. |
| `alignment` | `date`와 `page_numbers`는 기본 `"right"`, 나머지는 기본 `"left"` | 아래 각 항목을 `"left"`, `"center"`, `"right"`로 정렬합니다. 안내문·문제·지문·선지에는 `"justify"`도 쓸 수 있습니다. |
| `spacing_mm` | `candidate_row_gap` 2.5, `candidate_column_gap` 6, `instructions_top` 3, `header_bottom` 5 | 수험자 정보의 행·열 간격, 안내문 위와 머리말 아래 여백(mm) |
| `spacing_mm` | `blocks` 1.8, `passage_indent` 2.5, `choice_column_gap` 3, `subquestions` 2 | 지문·본문 블록·첫 선지·정답 위 간격, 지문 들여쓰기, 선지 열 간격, 소문항 위 간격(mm) |
| `typography` | `leading_em` 0.62, `block_spacing_pt` 6 | 글자 크기에 비례하는 줄 사이 여백(em)과 기본 블록 간격(pt) |
| `stroke_pt` | `header` 1.5, `footer` 0.5, `column_divider` 0.5, `candidate_fields` 0.6, `answer_lines` 0.45, `passage` 1, `table` 0.4 | 머리말·꼬리말·단 구분선, 수험자 필기선, 답안 줄, 지문 세로선과 표 테두리의 두께(pt). 0이면 선만 숨깁니다. |
| `colors` | `text` #192c32, `accent` #245850, `muted` #4f6265, `rule` #afbfbe, `instruction_background` #f0f5f3 | 본문, 강조, 보조 글자, 구분선과 안내문 배경 색상(6자리 16진수) |
| `show` | `unit`, `difficulty`, `column_divider` 기본 `false`, 나머지 기본 `true` | 아래 표의 항목별 표시 여부 |

## 글꼴과 서식

기본 본문은 고딕체 10pt, 제목은 명조체 26pt입니다. 각 속성을 독립적으로 지정합니다. 예를 들어 위 예시에서는 수험자 정보가 본문과 같은 글꼴을 사용하면서 12pt로 굵게 인쇄됩니다.

| 속성 | 설정값 |
| --- | --- |
| `font_family` | `"sans"` 고딕체, `"serif"` 명조체, `"mono"` 고정폭 또는 출력 환경에 설치된 글꼴 이름입니다. 본문 이외의 항목에는 `"body"`로 본문 글꼴을 연결할 수 있습니다. |
| `font_size_pt` | 0보다 큰 크기(pt). 소수도 허용합니다. |
| `font_weight` | 100부터 900까지 100 단위입니다. 400은 보통, 700은 굵게입니다. |
| `font_style` | `"normal"` 또는 `"italic"` |
| `tracking_pt` | 자간(pt). 음수는 좁히고 양수는 넓힙니다. |
| `font_color` | `colors`의 `"text"`, `"accent"`, `"muted"` 중 하나 또는 `"#RRGGBB"` 형식의 색상입니다. |

| 적용 대상 | 각 속성에 사용할 키 |
| --- | --- |
| 기본 본문과 머리말 | `body`, `title`, `organization`, `date`, `document_label`, `exam_details`, `candidate_fields`, `instructions` |
| 문항 | `section_title` 영역·공통 지문 제목, `question_info` 단원·난이도, `question_number` 문제·소문항 번호, `prompt` 문제, `points` 배점 |
| 자료와 선택지 | `passage` 지문, `shared_passage` 공통 지문, `blocks` 문항의 텍스트 블록, `table` 표, `code` 인라인·블록 코드, `choice_number` 선지 번호, `choices` 선지 내용 |
| 교사용 정답지 | `question_id`, `answer_label` 정답 표제, `answer` 정답, `explanation` 해설, `rubric` 채점 기준 |
| 꼬리말 | `footer_subject`, `page_numbers` |

크기를 생략하면 문제와 지문, 선지 내용은 본문 크기를 따릅니다. 시험지의 문제 번호는 본문의 110%, 단원·난이도는 85%, 표와 배점은 90%입니다. 수험자 정보와 시험지 선지 번호의 기본 크기는 9pt입니다. 문제·선지 번호의 서식을 지정하면 정답지와 답안지에도 반영됩니다.

글꼴 파일은 스타일에 포함되지 않습니다. 지정한 글꼴이나 글자가 없으면 대체 글꼴을 사용하며, 실제 굵기와 기울기는 글꼴이 지원하는 서체에 따라 달라집니다. 인라인 수식은 주변 글자 크기를 따릅니다. 수식 자체의 글꼴과 이미지 안의 글자는 이 설정으로 바뀌지 않습니다.

## 정렬

| 출력 항목 | 스타일시트 키 |
| --- | --- |
| 머리말 | `organization` 기관명, `date` 날짜, `title` 시험지 제목, `document_label` 교사용 정답지·학생용 답안지 표제 |
| 시험 정보 요약과 안내문 | `exam_details`는 시험지 유형·과목·문항 수·시험 시간으로 구성된 요약 줄을 정렬합니다. `instructions`는 안내 상자 안의 글을 정렬합니다. |
| 수험자 정보 | `candidate_fields`는 페이지 위·아래에서 마지막 행의 수험자 칸이 일부만 채워졌을 때 그 행의 위치를 정합니다. 칸이 모두 채워진 행은 본문 너비 전체를 사용합니다. |
| 문항 | `section_title`은 영역 제목과 공통 지문 제목을 정렬합니다. `prompt`, `passage`, `choices`는 각각 문제 본문, 지문, 선지를 정렬합니다. |
| 각 페이지의 꼬리말 | `footer_subject`는 과목명, `page_numbers`는 현재 / 전체 페이지 번호를 독립적으로 정렬합니다. |

꼬리말은 좌우 여백 사이의 너비를 기준으로 정렬합니다. 페이지 번호를 가운데로 지정하면 과목명을 함께 출력해도 중앙에 놓입니다. 두 항목이 같은 위치를 사용하거나 긴 글이 중앙의 항목과 겹칠 때는 줄을 나눕니다. 기관명과 날짜에도 같은 규칙이 적용됩니다.

## 문제와 선지 번호 스타일

`layout.question_number_style`로 문제 번호를, `layout.choice_number_style`로 객관식 선지 번호를 지정합니다. 위 예시에서는 문제 번호가 `1.`, 선지 번호가 ①, ②, ③으로 인쇄됩니다. 교사용 정답지의 정답 번호와 학생용 답안지의 표시 칸에도 선지 번호 스타일을 적용합니다. 모든 시험지 유형에 같은 설정을 적용합니다. 원문자 형식에서 51번부터는 숫자 둘레에 원을 그립니다.

| 값 | 인쇄되는 번호 |
| --- | --- |
| `padded` (문제 기본값) | 01, 02, …, 10 |
| `plain` | 1, 2, …, 10 |
| `parenthesized` (선지 기본값) | (1), (2), …, (10) |
| `circled` | ①, ②, …, ⑩ |
| `dotted` | 1., 2., …, 10. |

## 표시 항목

`show`의 각 키에 JSON 불리언을 지정합니다.

| 키 | 표시 위치 |
| --- | --- |
| `title`, `organization`, `date`, `duration_minutes`, `instructions` | 첫 페이지 머리말의 개별 항목. 제목을 숨기면 PDF 제목 메타데이터에서도 제외합니다. |
| `subject` | 첫 페이지 머리말과 각 페이지 꼬리말의 과목명 |
| `question_count` | 머리말에 표시할 선택 문항 수 |
| `candidate_fields` | 메타데이터에 입력한 순서대로 표시할 수험자 정보 칸 전체 |
| `page_numbers` | 꼬리말의 현재/전체 페이지 |
| `points` | 배점이 있는 각 문제 끝의 괄호 배점 |
| `unit`, `difficulty` | 시험지에서 문제와 소문항 본문 바로 위에 단원과 난이도를 각각 표시합니다. 값이 있는 항목만 인쇄하며 두 항목을 함께 표시할 때는 한 줄에 배치합니다. |
| `answer_lines` | 문제 아래의 필기 줄. `false`로 숨기고 `true`로 문항별 줄 수를 적용합니다. |
| `column_divider` | 2단 영역의 가운데 세로 구분선. 머리말 아래부터 꼬리말 위까지 표시하며 1단은 본문 전체 너비를 사용합니다. |

항목과 답안 줄을 숨기면 그 공간도 비웁니다. 머리말 또는 꼬리말의 모든 항목이 숨겨지면 해당 구분선도 없어집니다. 인쇄 표기의 언어는 메타데이터의 `language`로 정합니다.

## 문항별 조판

| 문항 필드 | 효과 |
| --- | --- |
| `work_space_mm` | 시험지와 학생용 답안지에서 서술형 문항과 서술형 소문항은 `spacing_mm.work_space`를 따릅니다. 생략하거나 `null`로 두면 기본 높이를 따르고, 숫자를 입력하면 그 높이로 인쇄합니다. `0`이면 추가 공간을 비웁니다. 객관식 문항과 복합 문항의 상위 제목에는 기본 높이를 자동 적용하지 않습니다. |
| `choice_layout` | `vertical` 세로, `horizontal` 한 줄, `two-column` 두 열, `auto` 자동. 자동은 현재 너비와 선지 길이를 측정해 한 줄·두 열·세로 중에서 선택합니다. |
| `page_break_before` | 새 페이지에서 시작합니다. |
| `column_break_before` | 다음 단에서 시작합니다. 1단에서는 다음 페이지로 이동합니다. |
| `span_columns` | 해당 문항만 본문 전체 너비로 출력하고 이후 문항은 영역의 단 수를 따릅니다. |
| `keep_together` | `true`면 한 단에 들어가는 문항을 함께 배치합니다. `false`면 분할을 허용하고 생략하면 자동으로 처리합니다. |
| `min_height_mm` | 내용을 포함한 문항 최소 높이(mm)를 지정합니다. |

영역마다 메타데이터의 `columns`를 1 또는 2로 지정할 수 있습니다. 혼합 배치의 단 구분선은 2단 영역에만 표시합니다. 정답지와 답안지는 1단입니다.
