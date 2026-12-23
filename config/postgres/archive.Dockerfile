FROM python:3.14-slim
WORKDIR /app
COPY requirements-archive.txt .
RUN python -m pip install --no-cache-dir -r requirements-archive.txt
COPY src/__init__.py src/
COPY src/models/ src/models/
COPY src/transport/__init__.py src/transport/contract.py src/transport/
COPY scripts/__init__.py scripts/archive_telemetry.py scripts/
CMD ["python", "-u", "-m", "scripts.archive_telemetry"]
