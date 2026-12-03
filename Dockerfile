FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -r -u 10001 atende && mkdir -p /app/dados && chown -R atende /app/dados
USER atende
ENV ATENDE_DADOS=/app/dados
EXPOSE 8080
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/saude')" || exit 1
CMD ["python", "-m", "app.cli", "serve", "--host", "0.0.0.0", "--porta", "8080"]
