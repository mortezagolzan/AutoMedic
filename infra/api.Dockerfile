FROM python:3.11-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --only-binary=:all: --no-cache-dir -r requirements.txt && python -m pip check
COPY services/*.py services/
COPY data/*.sql data/*.json data/
COPY visualization/component-registry.json visualization/
RUN mkdir /evidence && python -m services.storage /evidence/knowledge.sqlite
USER 10001:10001
ENTRYPOINT ["python", "-m", "uvicorn", "--host", "0.0.0.0", "--no-access-log", "--log-level", "warning"]
