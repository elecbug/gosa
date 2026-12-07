# GOSA

[English](README.md)

메타데이터 JSON과 문제은행 JSONL로 인쇄용 A4 시험지를 만듭니다. 웹 편집기, 명령줄 또는 Python에서 시험지·정답지·답안지를 PDF나 페이지별 PNG로 생성할 수 있습니다.

## 빠른 시작

기존 설치를 업데이트할 때는 먼저 [기존 저장소 연결 방법](docs/deployment.kr.md#서비스-시작)을 확인하세요. 새로 설치할 때는 저장소 루트에서 웹 편집기를 시작합니다.

```sh
docker compose up --build -d
```

웹 편집기를 사용하려면 로그인하거나 계정을 만드세요. 편집기는 계정에 저장한 언어를 우선 사용하고, 설정이 없으면 브라우저의 선호 언어를 따릅니다. 사이드바에서 한국어와 영어를 전환할 수 있습니다. [편집기 열기](http://localhost:8800)

명령줄에서는 Python 3.10 이상을 사용합니다.

```sh
python -m pip install .
gosa examples/science.meta.json examples/science.questions.jsonl -o build/science.pdf
```

## 문서

- [배포와 데이터 저장](docs/deployment.kr.md)
- [Google Cloud Run 배포](docs/cloud-run.kr.md)
- [웹 편집기](docs/web-editor.kr.md)
- [명령줄로 시험지 생성](docs/cli.kr.md)
- [메타데이터와 문제은행](docs/input-formats.kr.md)
- [문항 콘텐츠](docs/question-content.kr.md)
- [스타일과 페이지 조판](docs/stylesheets.kr.md)
- [Python API](docs/python-api.kr.md)
