# 명령줄로 시험지 생성

[처음으로](../README.kr.md) · [English](cli.md)

## 첫 시험지

Python 3.10 이상을 사용합니다. 저장소 루트에서 가상 환경을 활성화하고 아래 명령을 실행합니다.

```sh
python -m pip install .
gosa examples/science.meta.json examples/science.questions.jsonl -o build/science.pdf
```

`build/science.pdf`를 열어 인쇄합니다. `python -m gosa`로도 실행할 수 있습니다. 패키지에 조판 엔진이 포함되어 있습니다. 한글을 인쇄할 때는 Noto Sans CJK KR, Noto Serif CJK KR 등 한글을 지원하는 시스템 글꼴을 설치하세요.

## 시험지·정답지·답안지 세트 생성

```sh
gosa examples/assessment.meta.json examples/assessment.questions.jsonl --figures examples/figures \
  --blueprint examples/assessment.blueprint.json --seed 17 --document bundle -o build/assessment
```

세트는 한 번 추출한 문항으로 `exam.pdf`, `answer-key.pdf`, `answer-sheet.pdf`를 새 디렉터리 또는 빈 디렉터리에 생성합니다. `--format png`를 사용하면 문서별로 페이지 디렉터리를 만듭니다. 세 문서가 모두 준비되면 세트를 저장합니다. `--document`에 `exam`(기본), `answer-key`, `answer-sheet`를 지정하면 개별 출력도 가능합니다. 동일 시드로 추출 순서를 재현할 수 있습니다.

교사용 정답지는 최종 번호, 입력된 문항 ID와 배점, 정답, 해설, 채점 기준을 표시합니다. 정답을 입력하지 않은 문항도 구분합니다. 학생용 답안지는 선지 수에 맞는 표시 칸이나 서술형 필기 공간을 제공합니다. 정답지와 답안지는 1단으로 조판하며 시험지와 별도로 페이지를 나눕니다.

## 문항 선택

```sh
# Include positions 2 through 5 and position 8.
gosa examples/science.meta.json examples/science.questions.jsonl --range 2-5,8 -o build/review.pdf

# Draw four questions and reproduce their order with the same seed.
gosa examples/science.meta.json examples/science.questions.jsonl --random 4 --seed 17 -o build/quiz.pdf

# Export the whole paper as 200 DPI images.
gosa examples/science.meta.json examples/science.questions.jsonl --all --format png --dpi 200 -o build/pages
```

기본값인 `--all`은 문제은행 전체를 사용합니다. 범위는 빈 줄을 제외한 문항을 1번부터 세고 양 끝을 포함합니다. 겹치는 범위는 한 번만 사용하며 은행 순서를 유지합니다. 무작위 추출은 중복 없이 뽑은 순서대로 인쇄합니다. 같은 문제은행, 시드와 Python 버전으로 추출 순서를 재현할 수 있습니다. 인쇄 번호는 1부터 시작합니다.

PDF는 지정한 파일에 저장하며 같은 경로로 다시 생성하면 파일을 교체합니다. PNG는 새 디렉터리 또는 빈 디렉터리에 `page-001.png`부터 페이지별로 저장합니다. 기본 해상도는 180 DPI입니다.

### 조건별 추출과 배점 검증

UTF-8 JSON 조건표의 `quotas` 배열에 출제 규칙을 작성합니다. 문항은 `match`에 지정한 필드를 모두 충족해야 합니다. `unit`과 `difficulty`에는 문자열 하나 또는 여러 값을 담은 배열을 쓸 수 있습니다. 예를 들어 `{"unit": ["빛", "소리"], "difficulty": "하"}`는 두 단원 중 하나에 속하는 난이도 하 문항을 뽑습니다. 단원이나 난이도를 생략하거나 빈 배열로 두면 해당 항목은 제한하지 않습니다. `type` 문자열과 정수 `points`는 정확히 일치해야 합니다. 빈 조건은 모든 문항과 일치합니다.

`count`가 양의 정수이면 지정한 수만큼 뽑습니다. `0`, 빈 값(`null` 또는 `""`)을 쓰거나 키를 생략하면 조건에 맞는 문항을 모두 포함합니다. 예를 들어 `{"match": {"unit": "빛"}}`은 빛 단원 전체를 포함합니다. 전체를 선택한 조건에 일치하는 문항이 없으면 0개를 추가합니다. 수량을 지정한 조건을 먼저 채우며, 지정한 수만큼 서로 다른 문항을 뽑을 수 없으면 오류가 발생합니다. 전체를 선택한 조건은 목록 순서대로 아직 뽑히지 않은 문항만 더합니다. 총점도 문항당 한 번만 계산합니다.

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

`--check`는 파일을 생성하지 않고 조건별 후보·선정 수, 배점, 배점·정답 누락, 시드, 인쇄 번호별 원래 위치와 ID를 JSON으로 표시합니다. 시드를 생략한 추출은 보고된 시드로 재현할 수 있습니다. `--total-points N` 또는 조건표 `total_points`로 총점을 지정합니다. 무작위·조건별 출제는 배점이 있는 문항에서 개수와 총점을 함께 만족하는 조합을 찾습니다. 전체·범위 모드는 선택된 문항의 합을 검사합니다. 조합이 불가능하면 출력을 중단합니다.

## 유형별 시험지와 재출력

아래 명령은 저장소 루트에서 실행합니다. A형은 추출한 문항 순서를 유지하고 이후 유형은 각 영역 안에서 문항 묶음을 섞습니다. 공통 지문에 속한 문항은 문제은행의 순서대로 함께 이동합니다. 모든 유형의 문항 순서를 같게 하려면 `--keep-question-order`를 사용합니다. 가능한 배열보다 유형이 많으면 같은 순서가 반복될 수 있습니다. 문항과 소문항의 선지는 항상 입력 순서대로 인쇄되므로 ‘정답 4’ 같은 해설도 모든 유형에 그대로 적용됩니다.

```sh
gosa examples/forms.meta.json examples/forms.questions.jsonl --figures examples/figures --forms 3 --seed 17 --document bundle -o build/forms
gosa examples/forms.meta.json examples/forms.questions.jsonl --figures examples/figures --manifest build/forms/B/form.manifest.json --document bundle -o build/reprint-B
```

`--forms N`은 A부터 최대 26개 유형을 생성합니다. 각 디렉터리에는 요청한 문서와 `form.manifest.json`이 들어 있습니다. 순서 파일은 문항 위치와 ID, 소문항을 포함한 선지 ID 순서를 기록합니다. `--manifest`는 원본 문제은행의 해시를 확인한 뒤 이 순서를 사용합니다. 재출력할 때 다른 추출 옵션이나 시드는 생략합니다. 같은 조판 결과가 필요하면 메타데이터, 스타일, 그림, 글꼴도 보관하세요.

새 순서 파일은 버전 2로 저장하며, 문제은행 해시에서 풀이 공간을 스타일에서 상속한 문항과 직접 0으로 설정한 문항을 구분합니다. 기존 버전 1 파일도 재출력에 사용할 수 있습니다.
