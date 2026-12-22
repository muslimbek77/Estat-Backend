FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libpq-dev \
        postgresql-client \
        curl \
        supervisor && \
    rm -rf /var/lib/apt/lists/*

COPY requirements requirements/
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements/prod.txt

# gRPC kontraktlari: docker-compose.yml dagi additional_contexts (../estat-protos)
COPY --from=estat-protos estat_protos /opt/estat-protos/estat_protos

COPY ./app /app
COPY ./scripts /scripts

# gRPC kodi (pb2, pb2_grpc) image ichida o'rnatilgan grpcio-tools versiyasi bilan generatsiya qilinadi
RUN python -m grpc_tools.protoc -I /opt/estat-protos --python_out=/app --grpc_python_out=/app \
        $(find /opt/estat-protos -name '*.proto')

EXPOSE 8000
EXPOSE 50051
EXPOSE 9100

# Ilova root emas, alohida cheklangan foydalanuvchi nomidan ishlaydi (supervisord.conf: user=app)
RUN groupadd --system app && useradd --system --gid app --no-create-home --shell /usr/sbin/nologin app

# Windows'da tahrirlangan skriptlardagi CRLF ni olib tashlaymiz, aks holda "no such file" xatosi
RUN sed -i 's/\r$//' /scripts/* && chmod +x /scripts/*
RUN mkdir -p /var/log/app /var/log/supervisor /app/media /app/static && \
    chown -R app:app /app/media /app/static

ENTRYPOINT ["/scripts/entrypoint.sh"]
