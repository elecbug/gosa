# 배포와 데이터 저장

[처음으로](../README.kr.md) · [English](deployment.md)

Google에서 Firestore와 Cloud Storage를 사용해 운영하려면 [Cloud Run 배포 안내](cloud-run.kr.md)를 따르세요.

## 서비스 시작

기존 설치를 업데이트한다면 `docker compose ls`로 기존 프로젝트 이름을 확인하고, 실행 전에 저장소 루트의 `.env`에서 `COMPOSE_PROJECT_NAME`을 그 이름으로 지정합니다. 그러면 기존 네트워크와 작업 볼륨을 다시 사용하므로 계정, 프로젝트, 스타일 템플릿을 계속 이용할 수 있습니다. 새로 설치할 때의 기본 프로젝트 이름은 `gosa`입니다.

저장소 루트에서 서비스를 시작한 뒤 [웹 편집기](http://localhost:8800)를 엽니다.

```sh
docker compose up --build -d
```

Compose는 호스트 포트 8800을 컨테이너의 Gunicorn 포트 8000에 연결합니다. 전용 브리지 서브넷은 `10.230.12.0/24`입니다. 이미지에 한글 인쇄용 글꼴이 포함되어 있습니다. `/health`에서 서비스 준비 상태를 조회할 수 있습니다.

저장소 루트의 `.env`에서 프로젝트별 문항 수와 이미지 수를 각각 설정합니다. 두 변수 모두 생략하거나 `0`으로 두면 개수 제한이 없습니다.

| 환경변수 | 양수로 설정한 경우 |
| --- | --- |
| `GOSA_MAX_QUESTIONS_PER_PROJECT` | 문제은행의 최대 문항 수입니다. 소문항은 따로 세지 않습니다. 무작위 출제는 문제은행의 전체 문항 수까지 가능합니다. |
| `GOSA_MAX_IMAGES_PER_PROJECT` | 파일명이 서로 다른 이미지의 최대 개수입니다. 같은 파일을 여러 문항에 사용해도 한 번만 셉니다. |

예를 들어 `GOSA_MAX_QUESTIONS_PER_PROJECT=1000`이면 프로젝트마다 최대 1,000문항을 저장할 수 있습니다. 설정 변경 후 `docker compose up -d web`을 실행합니다. Docker 없이 실행할 때는 Gunicorn 시작 전에 같은 환경 변수를 설정합니다. 개수 제한과 별개로 요청 용량과 생성 시간 등 서버 자원 제한은 계속 적용됩니다.

## 계정과 저장소

같은 IP에서 초대코드를 5회 잘못 입력하면 60초 동안 초대 가입이 잠깁니다. Docker 서비스는 직접 연결한 상대방의 IP를 사용하므로, 역방향 프록시를 거치면 해당 프록시를 사용하는 이용자가 잠금을 공유할 수 있습니다. Cloud Run에서는 수신 프록시가 전달한 마지막 IP 주소를 사용합니다.

초대받은 사람만 가입하게 하려면 `.env`의 `GOSA_INVITE_CODE`에 `A–Z`, `a–z`, `0–9` 중 8자리를 입력하고 가입할 사람에게 전달하세요. 대소문자를 구분하며, 코드를 변경할 때까지 여러 사람이 같은 코드로 가입할 수 있습니다. `GOSA_INVITE_CODE=`처럼 값을 비우면 누구나 가입할 수 있습니다. 변경한 뒤 `docker compose up -d web`을 실행하세요. 새 `.env` 파일이 필요하면 `.env.example`을 복사해 사용하세요.

SQLite 파일 `/data/workspace.sqlite3`에 사용자 계정, 비밀번호 해시, 세션 토큰 해시, 이미지가 포함된 프로젝트와 사용자별 스타일 템플릿이 저장됩니다. Compose의 `workspace` 볼륨을 `/data`에 마운트하므로 컨테이너를 다시 빌드하거나 `docker compose down`을 실행해도 저장한 데이터가 유지됩니다. 기본 프로젝트 이름으로 실행했다면 다음 명령으로 호스트의 볼륨 위치를 확인합니다.

```sh
docker volume inspect --format '{{ .Mountpoint }}' gosa_workspace
```

계정별 편집기 언어도 SQLite에 저장됩니다. 비로그인 상태에서 선택한 언어는 별도의 브라우저 쿠키 `exam_ui_language`에 저장됩니다. 브라우저는 최대 7일 동안 HttpOnly 쿠키 `exam_session`에 로그인 토큰을 보관합니다. HTTPS 역방향 프록시 뒤에 배포할 때는 Compose 실행 환경에 `GOSA_COOKIE_SECURE=1`을 지정합니다.

## 로컬 개발

기본 데이터베이스는 `~/.local/share/gosa/workspace.sqlite3`입니다. 기존 데이터베이스를 계속 사용하려면 서버를 시작하기 전에 `GOSA_DATA_DIR`을 현재 `workspace.sqlite3`가 있는 디렉터리로 지정합니다.

```sh
python -m pip install -e '.[web]'
set -a
if [ -f .env ]; then . ./.env; fi
set +a
gunicorn --bind 127.0.0.1:8800 --timeout 65 'gosa.web.app:create_app()'
python -m unittest discover -s tests
```

서식 편집기의 의존성이나 `frontend/editor.js`를 수정한 뒤에는 `frontend/`에서 `npm ci`와 `npm run build`를 실행해 브라우저 번들과 라이선스 파일을 갱신합니다.
