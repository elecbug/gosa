FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 GOSA_DATA_DIR=/data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 gosa && install -d -o gosa -g gosa /data
COPY pyproject.toml README.md LICENSE ./
COPY gosa ./gosa
RUN pip install --no-cache-dir '.[web]'
USER gosa
EXPOSE 8000
CMD ["gunicorn","--bind","0.0.0.0:8000","--workers","2","--timeout","65","--access-logfile","-","gosa.web.app:create_app()"]
