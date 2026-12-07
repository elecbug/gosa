# GOSA

[Korean](README.kr.md)

Generate printable A4 exams, teacher keys and student answer sheets from JSON metadata and a JSONL question bank. Use the web editor, CLI or Python API to export searchable PDFs or page images.

## Quick start

For an existing installation, follow the [storage upgrade instructions](docs/deployment.md#start-the-service) first. For a new installation, start the web editor from the repository root.

```sh
docker compose up --build -d
```

Sign in or create an account to use the web editor. The editor uses your account’s saved language, then your browser’s preferred language. Switch between English and Korean in the sidebar. [Open the editor](http://localhost:8800)

For the command line, use Python 3.10 or later.

```sh
python -m pip install .
gosa examples/science.meta.json examples/science.questions.jsonl -o build/science.pdf
```

## Documentation

- [Deployment and storage](docs/deployment.md)
- [Deploy to Google Cloud Run](docs/cloud-run.md)
- [Web editor](docs/web-editor.md)
- [Command-line generation](docs/cli.md)
- [Metadata and question banks](docs/input-formats.md)
- [Question content](docs/question-content.md)
- [Stylesheets and page layout](docs/stylesheets.md)
- [Python API](docs/python-api.md)
