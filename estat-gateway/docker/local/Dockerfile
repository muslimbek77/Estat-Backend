FROM nginx:1.27-alpine

ENV APP_HOME=/data \
    LOGS=/data/logs

RUN mkdir -p $APP_HOME/vol/www $LOGS && \
    touch $LOGS/nginx-access.log $LOGS/nginx-error.log && \
    rm /etc/nginx/conf.d/default.conf

COPY ./docker/local/nginx/nginx.conf /etc/nginx/nginx.conf
COPY ./docker/local/nginx/default.conf /etc/nginx/templates-estat/default.conf.template
COPY ./docker/local/nginx/proxy_params /etc/nginx/proxy_params

# ALLOWED_HOSTS (.env, vergul bilan) -> nginx server_name (bo'sh joy bilan)
# Faqat ro'yxatdagi o'zgaruvchilar almashtiriladi: nginx'ning $host, $uri va h.k. tegilmaydi
CMD ["/bin/sh", "-c", "\
    export ALLOWED_HOSTS_NGINX=\"$(echo ${ALLOWED_HOSTS:-localhost,127.0.0.1} | tr ',' ' ')\" && \
    envsubst '$ALLOWED_HOSTS_NGINX \
              $AUTH_SERVICE_HOST $AUTH_SERVICE_PORT \
              $CORE_SERVICE_HOST $CORE_SERVICE_PORT \
              $ADMIN_SERVICE_HOST $ADMIN_SERVICE_PORT \
              $INSPECTOR_SERVICE_HOST $INSPECTOR_SERVICE_PORT \
              $GRAFANA_SERVICE_HOST $GRAFANA_SERVICE_PORT' \
    < /etc/nginx/templates-estat/default.conf.template \
    > /etc/nginx/conf.d/default.conf \
    && echo \"server_name: $ALLOWED_HOSTS_NGINX\" \
    && nginx -t \
    && exec nginx -g 'daemon off;'"]

EXPOSE 80
