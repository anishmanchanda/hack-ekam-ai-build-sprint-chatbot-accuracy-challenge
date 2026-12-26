# API only. The live bot connects to whatever PostgreSQL the request names, so no database is included.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY bot bot
COPY web web
ENV PORT=8000 PUBLIC_ONLY=1
CMD ["sh", "-c", "uvicorn bot.app:app --host 0.0.0.0 --port $PORT --no-access-log"]
