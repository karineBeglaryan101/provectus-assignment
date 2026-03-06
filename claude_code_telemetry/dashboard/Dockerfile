FROM python:3.11-slim

WORKDIR /app

# Install dependencies before copying source (layer cache friendly)
COPY dashboard/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

ENV PYTHONPATH=/app

# Copy dashboard package
COPY dashboard/ ./dashboard/

EXPOSE 8501

# --server.headless=true suppresses the browser-open prompt in a container
CMD ["streamlit", "run", "dashboard/app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true"]
