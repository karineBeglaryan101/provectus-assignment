FROM python:3.11-slim

WORKDIR /app

# Install dependencies before copying source (layer cache friendly)
COPY ingestion/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# /app is in PYTHONPATH so "from db.xxx" and "from ingestion.xxx" work
ENV PYTHONPATH=/app
# Force unbuffered stdout so print() appears immediately in docker logs
ENV PYTHONUNBUFFERED=1

# Copy shared DB module and ingestion package
COPY db/       ./db/
COPY ingestion/ ./ingestion/

# Run as a module so Python sets sys.path[0] = /app
CMD ["python", "-m", "ingestion.etl"]
