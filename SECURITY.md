# Security Policy

## Supported Versions

Security fixes are applied to the default branch of this repository.

## Reporting a Vulnerability

If you discover a security vulnerability, please **do not** open a public GitHub issue.

Report it privately via your repository’s **Security → Advisories** tab, or email the maintainer directly.

Include:

- A description of the vulnerability
- Steps to reproduce
- Impact assessment (if known)
- Suggested fix (optional)

## Secrets and credentials

**Never commit:**

- `config.yaml` (copy from `config.yaml.example` locally)
- `.env` files
- Android keystores (`*.jks`, `key.properties`)
- API keys or passwords

**Budget PDF email:** each user stores their own Resend API key and from address on their profile. The API key is encrypted in the database (`accounts/fields.py`, Fernet with a key derived from Django's `secret_key`). If you change `secret_key`, the stored keys can no longer be read: each user must enter their Resend key again. Protect database backups and `config.yaml` together, because the key and the data are both needed to read the Resend keys.

**Django system mail** (password reset, etc.) uses `email.backend` in `config.yaml` (`console` or `smtp`).

## Android signing

The Flutter Android app was removed on 2026-10-15 (git tag `flutter-final`), so no new
APK is released. Its signing files, repo-root `keystore.properties` + `keystore/*.jks`,
can still be on a local machine. Never commit those files; `.gitignore` excludes them
and `/mobile/`.

If an upload keystore was ever committed to git history, treat it as compromised: rotate the key, update any deploy secrets, and verify removal with:

```bash
git log --all -- '*.jks'
```

Never commit `keystore.properties`, `mobile/budget_mobile/android/key.properties`, or `*.jks`.

## Production checklist

- Set `app.debug: false` and a 50+ character `app.secret_key` (or `SECRET_KEY` env var)
- Set `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` for your HTTPS origin
- Use HTTPS in production (`DEBUG=false` enables secure cookies in settings)
- Run `python manage.py collectstatic` behind a proper WSGI server (e.g. gunicorn)

## If secrets were ever committed

Assume any secret that touched git is compromised, even after removal from the latest commit.

1. **Revoke/rotate immediately** — Resend API keys, Django `secret_key`, superuser passwords, SMTP credentials, and any other exposed values.
2. **Scrub git history before going public** — remove sensitive files from all commits:

   ```bash
   pip install git-filter-repo
   git clone --mirror . ../repo-backup.git   # backup first
   git filter-repo --path config.yaml --invert-paths --force
   ```

3. **Verify** — scan full history and tracked files:

   ```bash
   gitleaks detect --source . --verbose
   ./scripts/audit_public_repo.sh
   ```

4. **Force-push only when ready** — collaborators must re-clone after a history rewrite:

   ```bash
   git push --force-with-lease origin main
   ```

## Database and Docker

**Per-user Resend keys** are stored in the database on self-hosted instances. Treat database backups as sensitive.

**Docker builds:** `.dockerignore` keeps `config.yaml`, `.env`, keystores, backups and logs out of the image. `docker compose` reads the secrets from `.env` at run time (see `.env.example`). The app runs as a user that is not root. Never bake real secrets into an image layer. On a home server, publish the app on localhost and the LAN address only, and reach it from the internet only through Tailscale. See [docs/HOME_SERVER.md](docs/HOME_SERVER.md). Do not forward the app port on the router.

**Sign-up:** anyone who can open the app can make an account. After the family accounts exist, set `ALLOW_SIGNUP=false` (Docker `.env`) or `app.allow_signup: false` (`config.yaml`).
