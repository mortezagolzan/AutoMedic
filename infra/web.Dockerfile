FROM caddy:2-alpine
COPY infra/Caddyfile /etc/caddy/Caddyfile
COPY apps/web/dist/ /srv/AutoMedic/
