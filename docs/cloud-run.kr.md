# Google Cloud Run 배포

[처음으로](../README.kr.md) · [English](cloud-run.md)

Google Cloud Shell에서 GOSA 저장소를 연 뒤 아래 명령을 실행하세요. 웹 편집기는 공개 HTTPS 주소로 제공됩니다. Firestore Native에는 계정, 세션, 언어 설정, 스타일 템플릿, 프로젝트 메타데이터를 저장합니다. 이미지가 들어 있는 전체 프로젝트 JSON은 비공개 Cloud Storage 버킷에 저장합니다. Cloud Run 컨테이너의 로컬 파일은 시험지 렌더링 중에만 사용합니다. [Cloud Run 소스 배포](https://docs.cloud.google.com/run/docs/deploying-source-code)

## 프로젝트 준비

결제가 연결된 Google Cloud 프로젝트를 선택하고 GOSA 전용 데이터베이스와 버킷을 사용하세요. 기본값은 서울 리전, 서비스명과 데이터베이스명 `gosa`, 버킷명 `PROJECT_ID-gosa-projects`입니다. 변경하려면 준비 단계 전에 `REGION`, `SERVICE`, `GOSA_FIRESTORE_DATABASE`, `GOSA_STORAGE_BUCKET`을 환경 변수로 지정하고 다음 배포에서도 같은 값을 사용하세요. 웹 인스턴스가 0개일 때도 Firestore, 버킷, 빌드 및 이미지 보관 비용이 발생할 수 있습니다.

Cloud Shell에서 배포할 프로젝트를 선택한 뒤, 저장소 루트에서 프로젝트 ID를 한 번 저장하세요. Git은 `.PROJECT_ID`를 제외합니다. 새 셸에서도 저장된 ID를 사용하며, 특정 명령에 다른 프로젝트를 지정하려면 `PROJECT_ID` 환경 변수를 설정하세요.

```bash
gcloud config get-value project > .PROJECT_ID
export REGION=asia-northeast3
./gosa-cloudrun.sh setup
```

API 활성화, Firestore·버킷 생성, 서비스 계정 생성, IAM 역할 부여가 가능한 관리자로 실행하세요. 준비 명령은 빌드 계정 `gosa-build`에 `roles/run.builder`를 부여합니다. 실행 계정 `gosa-run`에는 선택한 데이터베이스의 `roles/datastore.user`와 해당 버킷의 `roles/storage.objectUser`를 부여합니다. 선택한 버킷에는 균일한 액세스와 공개 액세스 차단을 적용하며, 기존 버킷을 지정해도 적용됩니다. 만료된 세션과 로그인 시도 기록에는 TTL을 설정합니다. 앱은 세션을 조회할 때마다 만료 시각을 확인합니다.

배포자에게는 Cloud Run 소스 배포 권한, Service Usage Consumer 역할, 두 서비스 계정을 사용할 권한이 필요합니다. 공개 HTTPS 주소를 사용하려면 호출자 검사를 변경할 권한이 있어야 하며 조직 정책이 공개 접속을 허용해야 합니다. GOSA 데이터베이스는 브라우저에서 직접 접근할 수 없도록 설정하세요. 웹 서비스는 연결된 실행 계정으로 데이터에 접근합니다. [소스 배포 역할](https://docs.cloud.google.com/run/docs/deploying-source-code) · [공개 접속](https://docs.cloud.google.com/run/docs/authenticating/public)

## 가입 설정과 배포

초대 가입을 사용하려면 다음 명령을 실행하고 화면에 표시되지 않는 입력란에 8자리 코드를 입력하세요. 기존 코드를 계속 쓰려면 로컬 설치의 `GOSA_INVITE_CODE` 값을 입력합니다. 명령은 Secret Manager에 새 버전을 저장하고 실행 계정에 해당 시크릿의 읽기 권한을 준 뒤 `export GOSA_INVITE_SECRET=...` 명령을 출력합니다. 같은 셸에서 출력된 명령을 실행하세요. 코드를 교체할 때도 같은 절차를 따릅니다. [Cloud Run 시크릿](https://docs.cloud.google.com/run/docs/configuring/services/secrets)

```bash
./gosa-cloudrun.sh invite
```

자유 가입을 사용하려면 `export GOSA_INVITE_SECRET=''`로 지정하세요. 프로젝트별 문항 수는 `GOSA_MAX_QUESTIONS_PER_PROJECT`, 이미지 수는 `GOSA_MAX_IMAGES_PER_PROJECT`로 설정합니다. 생략하거나 0으로 두면 해당 개수 제한이 없습니다. 두 설정은 일반 `deploy`에서 셸 환경 변수로 읽으며 `deploy --source-only`는 기존 서비스 설정을 유지합니다. 로컬 `.env`, SQLite 파일, 생성된 시험지는 소스 업로드에서 제외됩니다.

```bash
./gosa-cloudrun.sh deploy
./gosa-cloudrun.sh url
./gosa-cloudrun.sh check
```

배포 시 보안 쿠키를 켜고 인스턴스당 CPU 1개와 메모리 2 GiB를 할당합니다. 인스턴스는 0~2개로 조절되며 각각 요청 하나씩 처리합니다. 시작 시 `/health`에서 Firestore와 버킷 접근을 검사합니다. 확인 명령은 로그인하지 않고 편집기 API를 호출했을 때 HTTP 401을 반환하는지 검사합니다. 예제 PDF 생성까지 검사하려면 서비스 주소의 유효한 GOSA 세션이 담긴 curl 쿠키 파일 경로를 `GOSA_CHECK_COOKIE_FILE`에 지정하세요. 배포 후 계정으로 로그인해 이미지가 포함된 프로젝트를 저장하고 다시 열어 시험지를 내려받으면 실제 계정 작업도 확인할 수 있습니다.

## .cloud.run 주소 연결

배포할 때와 같은 `PROJECT_ID`, `REGION`, `SERVICE` 값을 사용하세요. 기본 주소는 `gosa-exam.cloud.run`입니다. 다른 주소를 쓰려면 처음 두 명령에 원하는 전체 호스트 이름을 전달하세요. `.cloud.run` 앞에는 영문 소문자, 숫자, 하이픈을 조합해 6~63자를 쓰고, 처음과 끝에는 영문 소문자나 숫자를 사용합니다. [Cloud Run 맞춤 URL](https://docs.cloud.google.com/run/docs/custom-urls)

```bash
./gosa-cloudrun.sh domain-check gosa-exam.cloud.run
./gosa-cloudrun.sh domain gosa-exam.cloud.run
./gosa-cloudrun.sh domains
```

`domain-check`는 연결 가능한지 사전 검사합니다. `domain`은 같은 검사를 다시 실행하고 성공하면 주소를 연결합니다. `domains`는 선택한 프로젝트와 리전의 도메인 연결 목록을 보여줍니다. [gcloud 도메인 연결 명령](https://docs.cloud.google.com/sdk/gcloud/reference/beta/run/domain-mappings/create)

## 업데이트와 기존 데이터

기존 서비스를 업데이트하려면 저장된 `.PROJECT_ID`를 사용하거나 `PROJECT_ID` 환경 변수를 지정하세요. 처음 배포했을 때와 같은 `REGION`과 `SERVICE`를 사용합니다. GOSA 저장소에서 다음 명령을 실행하세요.

```bash
./gosa-cloudrun.sh update-deploy
./gosa-cloudrun.sh check
```

`update-deploy`는 현재 Git 브랜치가 추적하는 원격 브랜치에서 `--ff-only`로 변경 사항을 받은 뒤 소스를 빌드해 배포합니다. 추적 중인 파일을 수정했다면 먼저 커밋하거나 스태시에 보관하세요. 소스 갱신에 실패하면 배포 전에 중단합니다. 새 리비전에는 운영 중인 서비스의 초대 설정, 이미지 제한, 데이터베이스와 버킷 설정이 적용됩니다. 현재 로컬 소스를 바로 배포하려면 `./gosa-cloudrun.sh deploy --source-only`를 사용하세요.

서비스 중인 리비전과 최근 로그는 다음 명령으로 조회합니다.

```bash
./gosa-cloudrun.sh status
./gosa-cloudrun.sh logs
```

첫 배포 시 클라우드 저장소는 비어 있습니다. 기존 SQLite 설치는 Docker Compose로 계속 운영할 수 있습니다. 작성 중인 시험지를 옮기려면 로컬 편집기에서 **전체 프로젝트**로 내보낸 뒤 클라우드 편집기에서 불러와 사용할 계정에 저장하세요. 이미지와 프로젝트에 적용된 스타일도 함께 옮겨집니다. 계정 자격 증명, 세션, 계정에 따로 저장한 스타일 템플릿 목록은 프로젝트 내보내기 범위 밖입니다.

프로젝트를 저장하면 새 객체를 업로드한 뒤 Firestore의 리비전을 갱신합니다. 동시 편집 시 저장된 리비전을 확인하고, 새 버전이 확정되면 이전 객체를 삭제합니다. 요청이 중단되면 참조되지 않는 객체가 버킷에 남을 수 있습니다. 복구를 위해 Firestore와 버킷 백업을 함께 보관하세요. 운영 중인 프로젝트 경로에 파일 나이 기준 삭제 규칙을 적용하면 사용 중인 시험지도 삭제될 수 있습니다. [Firestore 백업](https://docs.cloud.google.com/firestore/native/docs/backups) · [Cloud Storage 소프트 삭제](https://docs.cloud.google.com/storage/docs/soft-delete)
