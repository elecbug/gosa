# Python API

[처음으로](../README.kr.md) · [English](python-api.md)

## 문서 생성

```python
from gosa import generate_exam

pages = generate_exam(
    "examples/science.meta.json",
    "examples/science.questions.jsonl",
    "build/quiz-pages",
    format="png",
    style_path="examples/science.style.json",
    random_count=4,
    seed=17,
)
print(pages[0])
```

범위는 `question_range="2-5,8"`로 지정합니다. 범위와 무작위 추출 인수를 모두 생략하면 전체 문제은행을 사용합니다. 반환값은 출력 경로 목록이며 PNG는 페이지 순서, PDF 한 개는 원소 하나입니다.

`style_path`로 스타일, `figures_dir`로 이미지 디렉터리, `blueprint_path`로 출제 조건표, `total_points`로 목표 총점을 지정합니다.

`generate_exam(..., document="bundle", blueprint_path="examples/assessment.blueprint.json", seed=17)`은 시험지·정답지·답안지 경로를 순서대로 반환합니다. `check_exam(metadata_path, bank_path, **options)`은 같은 추출·스타일·그림 인수를 받아 점수와 문항별 검증 결과를 딕셔너리로 반환합니다.

## 유형 생성과 재출력

`forms=3`은 A/B/C 디렉터리와 순서 파일을 생성합니다. 모든 유형에서 문항 순서를 유지하려면 `shuffle_questions=False`를 지정합니다. 기존 코드에서 `shuffle_choices=True`를 넘겨도 새 유형은 항상 문제은행의 선지 순서를 따릅니다. B형에 기록된 문항·선지 순서로 재출력하려면 `manifest_path="build/forms/B/form.manifest.json"`과 원래 문제은행을 지정합니다. `check_exam`도 `manifest_path`를 받습니다.

입력 또는 조판 오류는 `ExamError`로 처리할 수 있습니다. 문서 세트는 모든 파일의 조판이 끝난 후 최종 디렉터리에 저장됩니다.
