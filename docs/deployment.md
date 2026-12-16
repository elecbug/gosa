# Deployment and storage

[Home](../README.md) · [Korean](deployment.kr.md)

For Google-hosted deployments with Firestore and Cloud Storage, follow the [Cloud Run guide](cloud-run.md).

## Start the service

For an existing installation, find its project name with `docker compose ls`. Before starting GOSA, set `COMPOSE_PROJECT_NAME` to that name in the repository’s `.env` file. Compose will reuse the existing network and workspace volume, including accounts, projects and style templates. New installations default to the project name `gosa`.

From the repository root, start the service with Docker Compose.

```sh
docker compose up --build -d
```

Open [the editor on port 8800](http://localhost:8800). The container runs Gunicorn on port 8000. Compose publishes host port 8800 and creates a dedicated bridge with subnet `10.230.12.0/24`. Korean print fonts are installed in the image.

Set the per-project question and image limits independently in the repository’s `.env` file. Omit either variable or set it to `0` to allow any count.

| Environment variable | Effect of a positive integer |
| --- | --- |
| `GOSA_MAX_QUESTIONS_PER_PROJECT` | Maximum number of top-level questions in the bank. Subquestions do not count separately. Random draws can include up to the entire bank. |
| `GOSA_MAX_IMAGES_PER_PROJECT` | Maximum number of distinct image filenames. Reusing an image in several questions counts once. |

For example, `GOSA_MAX_QUESTIONS_PER_PROJECT=1000` allows 1,000 questions per project. Run `docker compose up -d web` after changing these values. For a local server, export the variables before starting Gunicorn. Server resource limits such as request size and generation time still apply.

## Accounts and storage

GOSA locks invitation-code registration for 60 seconds after five incorrect codes from the same IP. The Docker service uses the connection’s peer address. If you put it behind a reverse proxy, clients using that proxy can share the limit. On Cloud Run, GOSA uses the last IP address forwarded by its ingress proxy.

To require an invitation for new accounts, set `GOSA_INVITE_CODE` in `.env` to eight characters from `A–Z`, `a–z` and `0–9`. Share the code with invitees exactly as written. The same code works for multiple registrations until you change it. Set `GOSA_INVITE_CODE=` for open registration. Run `docker compose up -d web` after changing the code. If you need a new `.env`, copy `.env.example` first.

Accounts, password hashes, session token hashes, saved projects with their images, and account style templates share the SQLite database at `/data/workspace.sqlite3` inside the container. Compose mounts the named volume `workspace` at `/data`, so the data survives a container rebuild or `docker compose down`. With the default project name, locate the volume on the Docker host with the following command.

```sh
docker volume inspect --format '{{ .Mountpoint }}' gosa_workspace
```

The account’s interface language is also stored in SQLite. A signed-out language choice is kept in the separate browser cookie `exam_ui_language`. The browser holds the login token in the HttpOnly cookie `exam_session` for up to seven days. For an HTTPS deployment, terminate TLS at a reverse proxy and set `GOSA_COOKIE_SECURE=1` when starting Compose. The service exposes a readiness endpoint at `/health`.

## Local development

For local development without Docker, install the web extra and run the same WSGI application. The database defaults to `~/.local/share/gosa/workspace.sqlite3`. To reuse an existing database, set `GOSA_DATA_DIR` to the directory containing your current `workspace.sqlite3` before starting the server.

```sh
python -m pip install -e '.[web]'
set -a
if [ -f .env ]; then . ./.env; fi
set +a
gunicorn --bind 127.0.0.1:8800 --timeout 65 'gosa.web.app:create_app()'
python -m unittest discover -s tests
```

The styled editor ships with the Python package and Docker image. After changing its dependencies or `frontend/editor.js`, run `npm ci` and `npm run build` in `frontend/` to regenerate the local browser bundle and license notices.
