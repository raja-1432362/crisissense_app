FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
COPY backend backend
COPY web web
COPY data data
RUN useradd -m app && mkdir -p /srv/media && chown -R app /srv/media
USER app
WORKDIR /srv/backend
ENV WEB_DIR=/srv/web DATA_DIR=/srv/data MEDIA_DIR=/srv/media
EXPOSE 8080
# Cloud Run compatible: listens on $PORT (default 8080)
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
