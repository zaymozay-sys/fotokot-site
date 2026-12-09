#!/usr/bin/env bash
# Fresh Ubuntu VPS only. Prepare staging; no DNS switch, no live intake.
set -Eeuo pipefail
umask 022
trap 'echo "Preparation stopped at line $LINENO; DNS and old host are unchanged." >&2' ERR
[[ $EUID == 0 ]] || { echo "Run as root on the NEW VPS only." >&2; exit 1; }
source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[[ -f "$source_dir/server/intake.py" && -f "$source_dir/offer.html" && -d "$source_dir/assets" ]]
for path in /srv/fotokot /var/lib/fotokot /etc/fotokot /etc/systemd/system/fotokot-intake.service /etc/nginx/sites-available/fotokot-staging /etc/nginx/sites-enabled/fotokot-staging; do
    [[ ! -e "$path" && ! -L "$path" ]] || { echo "Existing $path; refusing to overwrite." >&2; exit 1; }
done
id fotokot >/dev/null 2>&1 && { echo "Existing fotokot user; refusing." >&2; exit 1; }
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y python3-venv nginx clamav clamav-daemon clamav-freshclam rsync curl
useradd --system --user-group --no-create-home --shell /usr/sbin/nologin fotokot
install -d -m 0755 /srv/fotokot /srv/fotokot/public
install -d -m 0750 -o root -g fotokot /srv/fotokot/app
install -d -m 0700 -o fotokot -g fotokot /var/lib/fotokot /var/lib/fotokot/data /var/lib/fotokot/tmp
install -d -m 0700 /etc/fotokot
# Only explicitly public site assets, never the repository, config or order files.
for item in index.html offer.html privacy.html advertising-consent.html mailing-data-consent.html robots.txt sitemap.xml site.css product-page.css assets js products; do
    [[ -e "$source_dir/$item" ]] || { echo "Missing public asset: $item" >&2; exit 1; }
    rsync -a --no-links -- "$source_dir/$item" /srv/fotokot/public/
done
rsync -a --no-links --exclude='__pycache__' -- "$source_dir/server" /srv/fotokot/app/
chown -R root:fotokot /srv/fotokot/app
chmod -R g+rX,o-rwx /srv/fotokot/app
python3 -m venv /srv/fotokot/venv
/srv/fotokot/venv/bin/python -m pip install -r /srv/fotokot/app/server/requirements.txt
# Never allow intake until explicit verification of scanner, storage and end-to-end tests.
install -m 0600 /dev/null /etc/fotokot/intake.env
cat > /etc/fotokot/intake.env <<'ENV'
FOTOKOT_INTAKE_ENABLED=0
FOTOKOT_DATA_DIR=/var/lib/fotokot/data
FOTOKOT_PUBLIC_ROOT=/srv/fotokot/public
FOTOKOT_OFFER_FILE=/srv/fotokot/public/offer.html
FOTOKOT_ORIGIN=https://fotokotprint.ru
FOTOKOT_SCANNER=clamdscan
TMPDIR=/var/lib/fotokot/tmp
ENV
cat > /etc/systemd/system/fotokot-intake.service <<'UNIT'
[Unit]
Description=FotoKot intake (disabled until launch)
After=network.target

[Service]
User=fotokot
Group=fotokot
SupplementaryGroups=clamav
WorkingDirectory=/srv/fotokot/app
EnvironmentFile=/etc/fotokot/intake.env
ExecStart=/srv/fotokot/venv/bin/gunicorn --bind 127.0.0.1:8766 --workers 1 --threads 1 --timeout 240 server.intake:app
Restart=on-failure
UMask=0077
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/fotokot

[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/nginx/sites-available/fotokot-staging <<'NGINX'
server {
    listen 127.0.0.1:8080;
    server_name localhost;
    root /srv/fotokot/public;
    index index.html;
    client_max_body_size 202m;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
    add_header X-Robots-Tag "noindex, nofollow" always;
    location = /api/orders/status {
        proxy_pass http://127.0.0.1:8766;
    }
    location = /api/orders {
        # Deliberately disabled at staging proxy as well as in application.
        return 503;
    }
    location ~ /\. { deny all; }
    location / { try_files $uri $uri/ =404; }
}
NGINX
ln -s /etc/nginx/sites-available/fotokot-staging /etc/nginx/sites-enabled/fotokot-staging
nginx -t
systemctl daemon-reload
systemctl enable --now fotokot-intake.service
systemctl enable --now nginx
systemctl reload nginx
# Confirm both staging responses; do not turn on real orders.
for attempt in {1..15}; do
    status="$(curl -s --max-time 2 -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/orders/status || true)"
    [[ "$status" == 503 ]] && break
    sleep 1
done
[[ "$(curl -s --max-time 5 http://127.0.0.1:8080/api/orders/status)" == '{"enabled":false}' ]]
[[ "$(curl -s --max-time 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/)" == 200 ]]
echo "Staging ready on loopback; intake disabled, old host and DNS unchanged."
echo "Still required: compare live site snapshot, ClamAV operational test and permissions, real HEIC fixtures, panel authentication and SSH tunnel, SMTP/timer, backups, TLS, review and DNS cutover."
