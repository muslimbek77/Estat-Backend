FROM nginx:1.27-alpine

ENV APP_HOME=/data \
    LOGS=/data/logs

RUN mkdir -p $APP_HOME/vol/frontend/dist $LOGS /var/www/certbot && \
    touch $LOGS/nginx-access.log $LOGS/nginx-error.log && \
    rm /etc/nginx/conf.d/default.conf

COPY ./docker/development/nginx/nginx.conf /etc/nginx/templates-estat/nginx.conf.template
COPY ./docker/development/nginx/backend.conf /etc/nginx/templates-estat/backend.conf.template
COPY ./docker/development/nginx/front.conf /etc/nginx/templates-estat/front.conf.template
COPY ./docker/development/nginx/minio.conf /etc/nginx/templates-estat/minio.conf.template
COPY ./docker/development/nginx/cors /etc/nginx/cors
COPY ./docker/development/nginx/proxy_params /etc/nginx/proxy_params

COPY ./docker/development/entrypoint.sh /entrypoint.sh
# Windows'da tahrirlanganda paydo bo'ladigan CRLF olib tashlanadi
RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]

EXPOSE 80 443
