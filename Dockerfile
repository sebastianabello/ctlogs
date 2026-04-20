FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY . /app
RUN pip install --no-cache-dir -e /app

EXPOSE 8080

CMD ["certpatrol-orch", "server", "--port", "8080", "--db", "/data/certpatrol_manager.db"]
