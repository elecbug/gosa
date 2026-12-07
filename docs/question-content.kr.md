# 문항 콘텐츠

[처음으로](../README.kr.md) · [English](question-content.md)

## Markdown과 인라인 LaTeX

문제, 선지, 지문, 텍스트 블록, 표 셀, 서술형 정답, 해설·채점 기준과 시험지 머리말의 제목·기관·과목·날짜·안내문에 Markdown을 사용할 수 있습니다. ID, 파일명과 수험자 항목 이름은 일반 텍스트입니다. macOS에서는 Ctrl 대신 Command를 사용합니다.

| 서식 | 원문 | 단축키 |
| --- | --- | --- |
| 굵게 | `**강조**` | Ctrl+B |
| 기울임 | `*변수*` | Ctrl+I |
| 밑줄 | `<u>표시</u>` | Ctrl+U |
| 취소선 | `~~삭제~~` | Ctrl+Shift+X |
| 인라인 코드 | `` `print(x)` `` | Ctrl+E |
| 코드 블록 | 내용 위아래에 백틱 세 개, 첫 줄에 언어 지정 가능 | Ctrl+Shift+C |
| 인라인 수식 | `$\frac{a}{b}$` | Ctrl+Shift+M |

아래 JSONL 예시는 문제에 분수를, 지문에 코드를 인쇄합니다. JSON 문자열에서는 LaTeX의 역슬래시 하나를 두 번 적고 웹 폼에서는 LaTeX를 그대로 씁니다. 본문에서 달러 기호를 문자로 쓰려면 `\$`로 이스케이프합니다. 코드 블록은 들여쓰기를 보존하고 내부의 Markdown과 달러 기호를 문자로 출력합니다.

```jsonl
{"prompt":"Find **half** of $\\frac{3}{4}$.","passage":"```python\nvalue = 3 / 4\nprint(value / 2)\n```","answer":"$\\frac{3}{8}$"}
```

## 공통 지문

메타데이터의 `passages` 객체에 지문 ID별 문자열 또는 블록 배열을 넣습니다. 각 문항의 `passage_id`로 연결합니다. 예를 들어 `"passages": {"trial": "The sample was observed twice."}`를 선언하면 아래 문항에 해당 지문이 표시됩니다.

```jsonl
{"id":"Q12","passage_id":"trial","prompt":"How many observations were made?","answer":"Two."}
```

지문만 본문 전체 너비로 출력하려면 지문 값을 `blocks`와 `"span_columns": true`가 있는 객체로 지정합니다. 뒤따르는 문항은 영역의 단 수를 따릅니다.

문항 선택은 개별 문항 기준입니다. 묶음의 위치는 선택 결과에서 처음 등장한 문항을 따르며, 선택된 묶음 안에서는 원래 문제은행 순서대로 인쇄합니다. 첫 문항 앞에 지문과 최종 번호 범위(예: `[2–4]` 또는 `[2]`)를 한 번 표시합니다. 세 문서 모두 이 순서를 따릅니다.

## 콘텐츠 블록과 인쇄 배치

다음 예시는 읽기 쉽게 여러 줄로 표시했습니다. JSONL 파일에서는 한 줄에 작성합니다.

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

`math` 블록은 분수·행렬 등 LaTeX를 로컬에서 벡터 그림으로 조판합니다. `text`는 Markdown, `code`는 들여쓰기를 보존하는 코드입니다. `table`은 비어 있지 않은 직사각형 행 배열이며 셀에는 문자열이나 숫자를 씁니다. `header: true`이면 페이지를 넘긴 표의 첫 행을 반복합니다. `image`는 `figures`와 같은 폴더 및 너비 설정을 사용합니다. `keep_with_next: true`는 다음 블록 또는 첫 선지 행과 함께 배치합니다. 연결한 내용이 한 페이지보다 길면 나눌 수 있습니다. `page_break_before`는 1단·2단 모두 새 페이지에서 문항을 시작합니다.

실행 가능한 예제는 [시험 정보](../examples/assessment.meta.json), [문제은행](../examples/assessment.questions.jsonl), [출제 조건표](../examples/assessment.blueprint.json)에 있습니다.

## 이미지 삽입

`--figures`로 폴더를 지정하고 문항의 `figures` 배열에 인쇄할 순서대로 파일명을 씁니다. 선택한 문항의 파일만 필요합니다. PDF와 PNG 모두 JPEG·PNG 사진, SVG 그림 등을 지원합니다.

```sh
gosa examples/science.meta.json examples/illustrated.questions.jsonl --figures examples/figures --style examples/science.style.json -o build/illustrated.pdf
```

```jsonl
{"prompt":"Compare the photographs.","figures":["overview.jpg",{"file":"detail.png","width_percent":75},{"file":"scale.png","width_mm":30}],"answer_lines":3}
```

파일명만 지정하면 `figures.width_percent`를 사용합니다. 그림마다 `width_percent`(0 초과, 최대 100) 또는 `width_mm`(양수) 중 하나를 지정할 수 있습니다. 원래 종횡비를 유지하며 단 너비와 인쇄 가능한 페이지 높이에 맞게 배치합니다. Python에서는 `figures_dir="examples/figures"`를 전달합니다.

## 선지 객체

선지는 문자열 또는 `id`, `text`, `blocks`를 가진 객체입니다. 텍스트나 블록 중 하나 이상을 입력합니다. ID는 문항 내에서 고유해야 하며 생략하면 원래 위치가 문자열 ID가 됩니다. 정답은 정수 번호나 문자열 ID이며 복수 정답은 배열로 지정합니다. 새로 생성한 모든 유형은 선지를 입력 순서대로 인쇄합니다. `fixed`를 지정한 기존 문제은행도 사용할 수 있습니다.

```jsonl
{"prompt":"Identify the diagram.","choice_layout":"two-column","choices":[{"id":"moon","blocks":[{"type":"image","file":"moon-phases.svg","width_percent":90}]},{"id":"other","text":"None of these"}],"answer":"moon"}
```

선지 이미지의 상대 너비는 해당 선지 칸 안에서 사용할 수 있는 너비를 기준으로 합니다.
