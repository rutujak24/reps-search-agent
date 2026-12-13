FROM python:3.10-slim

RUN apt-get update && apt-get install -y --no-install-recommends postgresql && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY frontend ./frontend
COPY seed_data.zip ./seed_data.zip
COPY start_hf.sh ./start_hf.sh
RUN chmod +x ./start_hf.sh

ENV DATABASE_URL=postgresql://reps:reps_secret@127.0.0.1:5432/reps_db \
    QDRANT_PATH=/tmp/qdrant_db \
    DATA_DIR=/app/data \
    SEED_ZIP_PATH=/app/seed_data.zip \
    FRONTEND_DIR=/app/frontend

EXPOSE 7860

CMD ["./start_hf.sh"]
