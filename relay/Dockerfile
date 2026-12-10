# 在專案根目錄建置：docker build -f relay/Dockerfile -t docname-relay .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

RUN pip install --no-cache-dir anthropic

COPY copy_doc_number.py /app/copy_doc_number.py
COPY relay/relay_server.py /app/relay_server.py

EXPOSE 8000
CMD ["python", "relay_server.py"]
