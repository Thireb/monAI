# Home server: LAN and Tailscale

Use this guide to run monAI on a home server. People on your own network open
the server's LAN address. People away from home open it through Tailscale.
Do not publish the app on the public internet, and do not forward its port on
the router.

The image is `monai:latest`, built from the `Dockerfile` in this repo.
`docker-compose.yml` runs the app, MariaDB and the daily bill alerts.
`docker-compose.home.yml` adds the LAN port.

## What you need

- Docker with the `compose` plugin
- A fixed LAN address for the server, for example `192.168.1.20`
- Tailscale on the server, and on each phone or PC that will open monAI away from home

Give the server a fixed LAN address in the router. If the address changes, the
LAN port and the settings below stop matching.

## 1. Settings

```bash
git clone https://github.com/Thireb/monAI.git
cd monAI
cp .env.example .env
```

Edit `.env`. Set `SECRET_KEY` and `DB_PASSWORD` to long random strings.
Then set the network values. Replace the example addresses with yours:

```bash
# Listen on this machine and on the home LAN only.
MONAI_LAN_IP=192.168.1.20
MONAI_PORT=8000

# The LAN address, plus the Tailscale name from "tailscale status".
ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.20,myserver.tailnet.ts.net

# The plain LAN address, and the HTTPS Tailscale address.
CSRF_TRUSTED_ORIGINS=http://192.168.1.20:8000,https://myserver.tailnet.ts.net

# The LAN address uses plain HTTP, so this must be false.
# Phones that install the app or use bill alerts open the Tailscale HTTPS address.
HTTPS_ONLY=false
```

`HTTPS_ONLY=true` turns on the HTTPS redirect and secure cookies. That blocks
login on `http://192.168.1.20:8000`. Leave it `false` while the LAN address is
plain HTTP.

## 2. Build and start

```bash
docker compose -f docker-compose.yml -f docker-compose.home.yml up -d --build
```

This builds `monai:latest` and starts `web`, `db` and `alerts`. The app applies
database migrations when it starts.

Check that it answers on this machine and on the LAN address:

```bash
curl -fsS http://127.0.0.1:8000/api/health/
curl -fsS http://192.168.1.20:8000/api/health/
```

On the home network, open `http://192.168.1.20:8000`.

## 3. Tailscale, for use away from home

On the server, with Tailscale already signed in:

```bash
tailscale serve --bg 8000
tailscale serve status
```

Tailscale gives an HTTPS address such as `https://myserver.tailnet.ts.net`.
That address is reachable only from devices on your tailnet. It is the address
to use for the phone app, "Add to Home screen" and bill alerts. Those need HTTPS.

If you change the Tailscale name or the LAN address, update `ALLOWED_HOSTS` and
`CSRF_TRUSTED_ORIGINS`, then run the start command again.

## 4. Keep it off the public internet

- Do not add a router port forward for `8000` or for Tailscale's HTTPS port.
- Do not set the home compose file to bind `0.0.0.0`. The home file binds
  localhost and `MONAI_LAN_IP` only, so the port is not opened on a public
  interface.
- Away from home, open the Tailscale HTTPS address. The LAN address works only
  on your own network.
- After the family accounts exist, set `ALLOW_SIGNUP=false` in `.env` and start
  the stack again.

## Everyday use

| Where you are | Address |
| --- | --- |
| On the home network | `http://192.168.1.20:8000` |
| Away from home | `https://myserver.tailnet.ts.net` |

**Backup:** `docker compose exec db sh -c 'mariadb-dump -u monai -p"$MARIADB_PASSWORD" monai' > monai.sql`
Receipt photos are stored in the database, so this dump includes them.

**Update:** `git pull`, then run the start command in step 2 again.

**Logs:** `docker compose -f docker-compose.yml -f docker-compose.home.yml logs -f web`

**Admin user (optional):** `docker compose exec web python manage.py setup_superuser`

The default `docker compose up -d --build` without the home file still binds
only `127.0.0.1`. Use that when you will reach the app only through Tailscale
or from the server itself. The home file is what adds the LAN address.
