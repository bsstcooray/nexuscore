FROM python:3.12-slim
# postgresql-client provides pg_dump / pg_restore for the backup + restore-drill features
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home nexus && chown -R nexus /app
USER nexus
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8080"]
