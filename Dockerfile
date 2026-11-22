# estagio 1: compila o painel novo (web/) com Node; a imagem final nao leva Node
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# estagio 2: o lance, so Python e ffmpeg
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# ffmpeg com libass (legendas), libglib para o opencv-headless
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ffmpeg libglib2.0-0 ca-certificates tzdata \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
COPY --from=web /web/dist /app/web/dist

# work/ e out/ sao volumes; o resto e imagem
VOLUME ["/app/work", "/app/out"]

EXPOSE 8787

CMD ["python", "lance.py", "run"]
