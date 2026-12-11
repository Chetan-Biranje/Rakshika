FROM nginx/nginx-unprivileged:1.31.10-alpine3.24

USER root

RUN apk upgrade --no-cache \
    && mkdir -p /tmp/client_temp /tmp/proxy_temp /tmp/fastcgi_temp /tmp/uwsgi_temp /tmp/scgi_temp \
    && chown -R nginx:nginx /tmp/client_temp /tmp/proxy_temp /tmp/fastcgi_temp /tmp/uwsgi_temp /tmp/scgi_temp /usr/share/nginx/html

COPY nginx.conf /etc/nginx/nginx.conf
COPY default.conf /etc/nginx/conf.d/default.conf
COPY index.html styles.css app.js offline-vault.js manifest.webmanifest sw.js research.html research.css research.js research-icons.webp /usr/share/nginx/html/

USER nginx
EXPOSE 8080
