FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings.production

WORKDIR /app

COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt

COPY app/ /app/
COPY scripts/ /scripts/
# gRPC kontraktlari: docker-compose.yml dagi additional_contexts (../estat-protos)
COPY --from=estat-protos estat_protos /opt/estat-protos/estat_protos

# estat-auth gRPC stub'lari estat-protos dan (server ham shu fayldan generatsiya qiladi)
RUN python -m grpc_tools.protoc -I /opt/estat-protos --python_out=/app --grpc_python_out=/app         $(find /opt/estat-protos -name '*.proto') \
    # Windows'da yozilgan skriptlardagi CRLF ni olib tashlash
    && sed -i 's/\r$//' /scripts/*.sh \
    && chmod +x /scripts/*.sh \
    && useradd --system --uid 1000 --create-home app \
    && mkdir -p /app/static \
    && chown -R app:app /app/static

USER app

EXPOSE 8000

ENTRYPOINT ["/scripts/entrypoint.sh"]
