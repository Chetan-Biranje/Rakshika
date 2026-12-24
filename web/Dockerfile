FROM nginx/nginx-unprivileged:1.31.10-alpine3.24

USER root

RUN apk upgrade --no-cache \
    && mkdir -p /tmp/client_temp /tmp/proxy_temp /tmp/fastcgi_temp /tmp/uwsgi_temp /tmp/scgi_temp /etc/nginx/templates \
    && chown -R nginx:nginx /tmp/client_temp /tmp/proxy_temp /tmp/fastcgi_temp /tmp/uwsgi_temp /tmp/scgi_temp /usr/share/nginx/html /etc/nginx/conf.d /etc/nginx/templates

ENV API_UPSTREAM=http://api:8000 \
    NGINX_ENVSUBST_FILTER=API_UPSTREAM

COPY nginx.conf /etc/nginx/nginx.conf
COPY default.conf.template /etc/nginx/templates/default.conf.template
COPY index.html styles.css app.js offline-vault.js manifest.webmanifest sw.js icon.svg icon-192.png icon-512.png /usr/share/nginx/html/

USER nginx
EXPOSE 8080
