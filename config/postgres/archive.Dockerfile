FROM python:3.14-slim
WORKDIR /app
COPY requirements-archive.txt .
RUN python -m pip install --no-cache-dir -r requirements-archive.txt
COPY src/ src/
COPY scripts/ scripts/
CMD ["python", "-u", "-m", "scripts.archive_telemetry"]
