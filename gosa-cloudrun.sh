#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'HELP'
Usage: ./gosa-cloudrun.sh <command> [argument]
  setup   Enable APIs, provision storage and bind the build and runtime roles
  invite  Prompt for an 8-character code and store a new Secret Manager version
  deploy  Build this checkout and deploy the public HTTPS web editor
  deploy --source-only   Build this checkout using the existing service settings
  update-deploy          Pull the current branch (fast-forward only), then deploy its source
  status  Show the serving revision, traffic and URL
  url     Print the service URL
  domain-check [domain]  Validate a .cloud.run mapping (default gosa-exam.cloud.run)
  domain [domain]        Validate and create the mapping for the deployed service
  domains                List mappings in the selected project and region
  check   Verify health and login enforcement (set GOSA_CHECK_COOKIE_FILE to test a PDF)
  logs    Read the latest 50 service log entries

Set PROJECT_ID or put the project ID on one line in the repository's .PROJECT_ID file.
A nonempty PROJECT_ID takes precedence. REGION defaults to asia-northeast3, SERVICE to gosa.
For the initial deploy, export GOSA_INVITE_SECRET as name:version, or as an empty string
to allow open registration. See docs/cloud-run.md for setup and permissions.
HELP
}

case "${1:-help}" in
  help|-h|--help) usage; exit 0 ;;
  setup|invite|deploy|update-deploy|status|url|domain-check|domain|domains|check|logs) ;;
  *) usage >&2; exit 2 ;;
esac

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
die() { printf '%s\n' "$*" >&2; exit 1; }

if [[ -z "${PROJECT_ID:-}" ]]; then
  [[ -f "$ROOT/.PROJECT_ID" && -r "$ROOT/.PROJECT_ID" ]] ||
    die "Set PROJECT_ID or put the target Google Cloud project ID in $ROOT/.PROJECT_ID."
  stored_id="$(<"$ROOT/.PROJECT_ID")"
  [[ "$stored_id" =~ ^[[:space:]]*([^[:space:]]+)[[:space:]]*$ ]] ||
    die "Expected a single project ID in $ROOT/.PROJECT_ID."
  export PROJECT_ID="${BASH_REMATCH[1]}"
fi
REGION="${REGION:-asia-northeast3}"
SERVICE="${SERVICE:-gosa}"
DATABASE="${GOSA_FIRESTORE_DATABASE:-gosa}"
BUCKET="${GOSA_STORAGE_BUCKET:-${PROJECT_ID}-gosa-projects}"
RUNTIME="gosa-run@${PROJECT_ID}.iam.gserviceaccount.com"
BUILDER="gosa-build@${PROJECT_ID}.iam.gserviceaccount.com"
cloud() { gcloud --project="$PROJECT_ID" "$@"; }

ensure_account() {
  if ! cloud iam service-accounts describe "$1@${PROJECT_ID}.iam.gserviceaccount.com" --format=none 2>/dev/null; then
    cloud iam service-accounts create "$1" --display-name="$1"
  fi
}

setup() {
  cloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
    firestore.googleapis.com storage.googleapis.com secretmanager.googleapis.com iam.googleapis.com
  ensure_account gosa-run
  ensure_account gosa-build
  if ! cloud firestore databases describe --database="$DATABASE" --format=none 2>/dev/null; then
    cloud firestore databases create --database="$DATABASE" --location="$REGION" --type=firestore-native
  fi
  [[ "$(cloud firestore databases describe --database="$DATABASE" --format='value(type)')" == FIRESTORE_NATIVE ]] ||
    die "GOSA requires a Firestore Native database."
  local buckets
  buckets="$(cloud storage buckets list --format='value(name)')"
  if ! grep -Fxq -- "$BUCKET" <<< "$buckets"; then
    cloud storage buckets create "gs://$BUCKET" --location="$REGION" --uniform-bucket-level-access --public-access-prevention
  else
    cloud storage buckets update "gs://$BUCKET" --uniform-bucket-level-access --public-access-prevention
  fi
  cloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$BUILDER" \
    --role=roles/run.builder --condition=None --format=none
  cloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$RUNTIME" --role=roles/datastore.user \
    --condition="title=gosa-database,expression=resource.name=='projects/$PROJECT_ID/databases/$DATABASE'" --format=none
  cloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$RUNTIME" --role=roles/storage.objectUser
  for group in gosa_sessions gosa_attempts; do
    cloud firestore fields ttls update expires_at --collection-group="$group" --database="$DATABASE" --enable-ttl --async
  done
}

invite() {
  local code version
  read -r -s -p 'Invitation code (8 ASCII letters or digits): ' code
  printf '\n' >&2
  [[ "$code" =~ ^[a-zA-Z0-9]{8}$ ]] || die "Expected 8 ASCII letters or digits."
  if ! cloud secrets describe gosa-invite --format=none 2>/dev/null; then
    cloud secrets create gosa-invite --replication-policy=automatic
  fi
  version="$(printf '%s' "$code" | cloud secrets versions add gosa-invite --data-file=- --format='value(name)')"
  cloud secrets add-iam-policy-binding gosa-invite --member="serviceAccount:$RUNTIME" --role=roles/secretmanager.secretAccessor --format=none
  printf 'export GOSA_INVITE_SECRET=gosa-invite:%s\n' "${version##*/}"
}

deploy_source() {
  cloud run deploy "$SERVICE" --source="$ROOT" --region="$REGION" \
    --build-service-account="projects/$PROJECT_ID/serviceAccounts/$BUILDER" "$@"
}

deploy() {
  if [[ $# -eq 1 && "$1" == --source-only ]]; then
    cloud run services describe "$SERVICE" --region="$REGION" --format=none
    deploy_source
    return
  fi
  [[ $# -eq 0 ]] || die "Usage: $0 deploy [--source-only]"
  [[ -v GOSA_INVITE_SECRET ]] || die "Export GOSA_INVITE_SECRET=name:version, or export GOSA_INVITE_SECRET='' for open registration."
  local image_limit="${GOSA_MAX_IMAGES_PER_PROJECT:-0}"
  local question_limit="${GOSA_MAX_QUESTIONS_PER_PROJECT:-0}"
  [[ "$image_limit" =~ ^[0-9]+$ ]] || die "GOSA_MAX_IMAGES_PER_PROJECT must be a nonnegative integer."
  [[ "$question_limit" =~ ^[0-9]+$ ]] || die "GOSA_MAX_QUESTIONS_PER_PROJECT must be a nonnegative integer."
  local -a secret_args=(--remove-env-vars=GOSA_INVITE_CODE)
  if [[ -n "$GOSA_INVITE_SECRET" ]]; then
    [[ "$GOSA_INVITE_SECRET" =~ ^[A-Za-z0-9_-]+:[1-9][0-9]*$ ]] || die "Expected a secret name and numeric version."
    secret_args+=("--update-secrets=GOSA_INVITE_CODE=$GOSA_INVITE_SECRET")
  else
    secret_args+=(--remove-secrets=GOSA_INVITE_CODE)
  fi
  deploy_source --execution-environment=gen2 --service-account="$RUNTIME" \
    --port=8000 --cpu=1 --memory=2Gi --min=0 --max=2 --concurrency=1 --timeout=90s \
    --startup-probe=httpGet.path=/health,httpGet.port=8000,timeoutSeconds=10,periodSeconds=12,failureThreshold=10 \
    --no-invoker-iam-check --ingress=all \
    --update-env-vars="GOSA_DB_BACKEND=firestore,GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOSA_FIRESTORE_DATABASE=$DATABASE,GOSA_STORAGE_BUCKET=$BUCKET,GOSA_COOKIE_SECURE=1,GOSA_MAX_IMAGES_PER_PROJECT=$image_limit,GOSA_MAX_QUESTIONS_PER_PROJECT=$question_limit" \
    "${secret_args[@]}"
}

update_deploy() {
  local changes
  changes="$(git -C "$ROOT" status --porcelain --untracked-files=no)"
  [[ -z "$changes" ]] || die "Tracked files have local changes. Commit or stash them before running update-deploy."
  git -C "$ROOT" pull --ff-only
  exec bash "$ROOT/gosa-cloudrun.sh" deploy --source-only
}

url() { cloud run services describe "$SERVICE" --region="$REGION" --format='value(status.url)'; }

case "$1" in
  setup) setup ;;
  invite) invite ;;
  deploy) shift; deploy "$@" ;;
  update-deploy)
    [[ $# -eq 1 ]] || die "Usage: $0 update-deploy"
    update_deploy
    ;;
  url) url ;;
  domain-check|domain)
    [[ $# -le 2 ]] || die "Usage: $0 $1 [name.cloud.run]"
    domain="${2-gosa-exam.cloud.run}"
    if ! (export LC_ALL=C; [[ "$domain" =~ ^[a-z0-9][a-z0-9-]{4,61}[a-z0-9]\.cloud\.run$ ]]); then
      die "Expected name.cloud.run with 6–63 lowercase ASCII letters, digits or hyphens. Start and end the name with a letter or digit."
    fi
    mapping=(beta run domain-mappings create --domain="$domain" --service="$SERVICE" --region="$REGION")
    cloud "${mapping[@]}" --dry-run
    if [[ "$1" == domain ]]; then cloud "${mapping[@]}"; fi
    ;;
  domains)
    [[ $# -eq 1 ]] || die "Usage: $0 domains"
    cloud beta run domain-mappings list --region="$REGION"
    ;;
  status) cloud run services describe "$SERVICE" --region="$REGION" --format='yaml(status.url,status.latestReadyRevisionName,status.traffic)' ;;
  logs) cloud run services logs read "$SERVICE" --region="$REGION" --limit=50 ;;
  check)
    endpoint="$(url)"
    [[ "$endpoint" == https://* ]] || die "No HTTPS service URL found."
    curl -fsS --max-time 90 "$endpoint/health"
    code="$(curl -sS --max-time 90 -o /dev/null -w '%{http_code}' "$endpoint/api/start")"
    [[ "$code" == 401 ]] || die "Expected HTTP 401 for signed-out editor access, got $code."
    printf '\nSign-in requirement verified.\n'
    [[ -n "${GOSA_CHECK_COOKIE_FILE:-}" ]] || exit 0
    [[ -r "$GOSA_CHECK_COOKIE_FILE" && -f "$GOSA_CHECK_COOKIE_FILE" ]] || die "Cannot read GOSA_CHECK_COOKIE_FILE."
    curl -fsS --max-time 90 --cookie "$GOSA_CHECK_COOKIE_FILE" "$endpoint/api/start" |
      python3 -c 'import json,sys; json.dump({"project":json.load(sys.stdin)["sample"]},sys.stdout)' |
      curl -fsS --max-time 90 --cookie "$GOSA_CHECK_COOKIE_FILE" -H 'Content-Type: application/json' -H 'X-Exam-Editor: 1' --data-binary @- "$endpoint/api/render/download" |
      python3 -c 'import sys; sys.exit(0 if sys.stdin.buffer.read().startswith(b"%PDF-") else "Expected an exam PDF")'
    printf '\nSample PDF rendered.\n'
    ;;
esac
