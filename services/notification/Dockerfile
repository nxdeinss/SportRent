FROM python:3.12-slim

WORKDIR /app

COPY requirements-services.txt .

RUN pip install --no-cache-dir -r requirements-services.txt

COPY services/__init__.py ./services/__init__.py

COPY services/common ./services/common

COPY services/notification ./services/notification

ENV PYTHONUNBUFFERED=1
ENV PYTHONUTF8=1
ENV PYTHONIOENCODING=utf-8

ENV DB_PATH=/data/notification.db

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "services.notification.main:app", "--host", "0.0.0.0", "--port", "8000"]