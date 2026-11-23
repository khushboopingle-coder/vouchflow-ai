# VouchFlow AI - one image for the API (port 8000) and the dashboard (port 8501).
# docker-compose.yml builds it once (as vouchflow-ai:latest) and starts the right command for each.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Run as a normal user, not root; /app/db holds the SQLite file when no DATABASE_URL is set
RUN useradd --create-home --uid 10001 vouchflow \
    && mkdir -p /app/db /app/data/workspaces \
    && chown -R vouchflow:vouchflow /app

# Dependencies first, so rebuilding after a code change is fast
COPY requirements.txt .
RUN pip install -r requirements.txt

USER vouchflow

# Download the contract-search model (all-MiniLM-L6-v2, about 80 MB) once, while building.
# Without this every new container downloads it on its first start, which takes minutes.
RUN python -c "from chromadb.utils import embedding_functions as ef; ef.DefaultEmbeddingFunction()(['warm up'])"

# Application code and the sample data (the .dockerignore keeps secrets and local databases out)
COPY --chown=vouchflow:vouchflow . .

EXPOSE 8000 8501

# Default: the API. The dashboard service overrides this command.
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
