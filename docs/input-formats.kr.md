# 메타데이터와 문제은행

[처음으로](../README.kr.md) · [English](input-formats.md)

## 메타데이터 JSON

메타데이터는 UTF-8 JSON 객체입니다. `{}`도 유효하며 제목이 없거나 `null` 또는 빈 문자열이면 제목 칸을 비워 둡니다. 아래 예시는 두 개의 수험자 칸을 만들고 시간과 배점을 영어로 표기합니다.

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

`candidate_fields`는 비어 있지 않은 항목 이름의 배열입니다. 첫 페이지에 입력 순서대로 왼쪽부터 필기선을 표시하며, 기본은 한 줄에 두 칸입니다. 예를 들어 스타일에 `"layout": {"candidate_fields_position": "bottom", "candidate_fields_columns": 3}`을 지정하면 첫 페이지 하단에 한 줄에 세 칸씩 배치합니다. 배열을 생략하거나 `[]`로 두면 수험자 칸이 없습니다. 익명 시험에서는 `"show": {"candidate_fields": false}`로 숨길 수 있습니다.

`duration_minutes`는 양의 정수입니다. 제목, 기관, 과목, 날짜, 안내문은 문자열입니다. `language`는 `ko`(기본) 또는 `en`이며, `date`는 입력한 표기대로 인쇄합니다.

## 문제은행 JSONL

UTF-8 파일의 비어 있지 않은 각 줄에 문항 JSON 객체 하나를 작성합니다. 문자열 안의 줄바꿈은 `\n`을 사용합니다.

빈 양식은 빈 JSONL 파일과 전체 문항 선택으로 생성하거나 웹 편집기의 **새 시험지 → 빈 시험지**에서 만듭니다. 미리보기·PDF·PNG 모두 설정한 머리말, 수험자 칸, 단 구분선과 꼬리말을 사용합니다.

초안에서는 문제가 비어 있어도 문항 번호와 작성한 내용이 인쇄됩니다. 오류로 시험지를 조립할 수 없으면 미리보기에 이유와 빈 양식을 표시합니다. 입력을 수정하면 다운로드할 수 있습니다. 가능한 경우 프로젝트의 메타데이터와 스타일을 사용합니다. **출제 결과 확인**과 CLI의 `--check`는 실제 문항과 선택 조건을 검증합니다.

```jsonl
{"prompt":"Which object orbits Earth?","choices":["The Moon","The Sun","Mars"],"points":2}
{"prompt":"When was the shadow shortest? Explain your reasoning.","passage":"09:00 — 82 cm\n12:00 — 34 cm\n15:00 — 71 cm","answer_lines":3,"points":4}
```

| 필드 | 형식 | 인쇄 내용과 용도 |
| --- | --- | --- |
| `prompt` | 문자열 | 문제. 조판 초안에서는 비워 둘 수 있으며 출제 검증에는 내용이 필요합니다. |
| `passage` | 문자열 | 문제 아래에 표시할 지문이나 관찰 자료 |
| `figures` | 파일명 또는 이미지 객체 배열 | 문제·지문 아래, 선지 위에 가운데 정렬할 그림 |
| `choices` | 문자열 또는 객체 배열 | 인쇄 순서대로 나열한 선지. ID와 본문 블록 지정 가능 |
| `answer_lines` | 0 이상의 정수 | 필기용 답안 줄 수. 기본값은 0 |
| `points` | 0 이상의 정수 | 문제 끝의 괄호 배점. 생략하면 표시하지 않습니다. |
| `id` | 고유한 비어 있지 않은 문자열 | 검증 결과와 교사용 정답지에서 쓰는 문항 ID |
| `answer` | 선지 번호·ID, 중복 없는 배열 또는 문자열 | 1부터 세는 정답 번호나 선지 ID, 복수 정답, 서술형 모범 답안 |
| `explanation`, `rubric` | 문자열 | 교사용 해설과 채점 기준 |
| `unit`, `difficulty`, `type` | 문자열 | 조건별 추출 필터. 유형을 생략하면 선지가 있는 문항은 `choice`, 나머지는 `written` |
| `passage_id` | 문자열 | 메타데이터의 공통 지문 ID |
| `blocks` | 순서가 있는 배열 | 지문·그림과 선지 사이에 놓을 텍스트, 수식, 코드, 표, 이미지 |
| `page_break_before` | 불리언 | 새 페이지에서 문항 시작. 첫 번째 선택 문항에서는 무시됩니다. |
| `section`, `subquestions` | 문자열, 배열 | 시험 영역 ID와 소문항. 아래 예시 참조 |
| `work_space_mm` | 0 이상의 수 또는 `null` | 줄 없는 추가 풀이 공간(mm). 서술형에서 생략하거나 `null`로 두면 `spacing_mm.work_space`를 따릅니다. `0`을 포함해 숫자를 지정하면 시험지와 학생용 답안지에 해당 높이를 적용합니다. |

짧은 2단 시험지는 기본적으로 두 단의 인쇄 높이를 맞춥니다. 왼쪽 단을 채운 뒤 오른쪽 단을 시작하려면 스타일시트에 `"layout": {"column_fill": "left-first"}`를 지정합니다. 1단 시험지는 위에서 아래로 흐르고, 긴 시험지는 다음 페이지로 이어집니다.

## 시험 영역과 소문항

메타데이터에 `"sections": {"analysis": {"title": "Data analysis", "columns": 1}}`을 선언하고 문항에 `"section": "analysis"`를 지정합니다. 영역은 선택 결과에 처음 등장한 순서로 인쇄합니다. 같은 공통 지문을 참조하는 문항들은 같은 영역에 속해야 합니다. `columns`를 생략하면 전체 스타일을 따릅니다.

`subquestions`는 한 단계의 소문항을 (a), (b) 순서로 표시합니다. 각 소문항에는 문제, 배점, 선지 또는 서술형 정답, 해설, 채점 기준, 블록, 그림, `answer_lines`와 `work_space_mm`를 지정할 수 있습니다. 모두 배점이 있으면 상위 배점은 그 합이며, 상위 배점을 직접 지정하면 합과 일치해야 합니다. 일부 배점을 생략했으면 목표 총점 추출에 사용할 상위 배점을 지정합니다. 정답지와 답안지도 같은 번호를 사용합니다.

```jsonl
{"prompt":"Analyze the observations.","subquestions":[{"prompt":"List two changes.","points":2,"answer_lines":2,"answer":"Temperature and mass."},{"prompt":"Which quantity was constant?","points":1,"choices":["Volume","Mass"],"answer":1}]}
```

[선지 객체와 이미지](question-content.kr.md) · [문항별 조판](stylesheets.kr.md)
