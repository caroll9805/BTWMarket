FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# DejaVu fonts: PDF reports need Cyrillic and Uzbek glyphs
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m procura && mkdir -p /data/uploads && chown -R procura /data /app
USER procura
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && python -m app.monitor.seed && python -m app.demo_procurement && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
