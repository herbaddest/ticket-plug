# Vercel deployment plan for Tixora

This is a deployment plan, not a claim that the current project is ready to process live payments. The checkout has not been tested against your Paystack account, PostgreSQL concurrency or live email. Complete the security and operational work in `README.md` first. Never put live keys in the shared preview or a Git repository.

## Architecture

Use the same GitHub repository for two Vercel projects:

- **Website:** Next.js project with Root Directory `frontend`.
- **API:** FastAPI project with Root Directory `backend`. Vercel's FastAPI framework support uses `app/main.py` as an entry point and installs `requirements.txt`.
- **Database:** managed PostgreSQL, with connections available securely to the API project.
- **Scheduler:** a trusted scheduler calling the protected expiry endpoint. A long-running timer in a serverless function is not a reliable scheduler. Check your provider and plan's scheduling frequency and limits; do not assume every-minute scheduling is available.

The browser uses the frontend's `/api` paths. At the Next.js build, `API_ORIGIN` must be the backend's **HTTPS origin**, without a trailing `/api`. The Next.js rewrite forwards `/api/*` to that origin. Redeploy the frontend after changing the variable.

## Prepare the database

Create an empty PostgreSQL database, then from a secure local terminal with the `backend` virtual environment and dependencies installed:

```bash
cd backend
export DATABASE_URL='postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE'
alembic upgrade head
# Only if you intentionally want the illustrative example event:
python -m app.seed
```

Set the database connection string in the API project's private environment variables. Don't commit it. Check your provider's SSL and pooling settings. Validate migrations and booking concurrency against a staging PostgreSQL database before accepting payment.

## Backend project variables

Set these in Vercel's API project settings; do not prefix secrets with `NEXT_PUBLIC_`:

- `ENVIRONMENT=production`
- `DATABASE_URL`: private PostgreSQL connection string.
- `FRONTEND_URL`: the exact canonical HTTPS site origin, no path or trailing slash.
- `SESSION_SECRET`: a unique high-entropy secret, at least 32 characters.
- `ADMIN_USERNAME`, `ADMIN_PASSWORD`: strong unique values; the existing one-account admin auth needs replacement with proper per-user accounts, MFA and revocation before launch.
- `PAYSTACK_SECRET_KEY`: first use a **test** secret key. Add it only in the provider's secret environment settings.
- `PAYSTACK_ALLOW_LIVE=false`: keep false while testing. A live key is rejected unless this is explicitly true and production, HTTPS, PostgreSQL and SMTP are also configured. This safety check does not mean the app is independently approved for live sales.
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SUPPORT_EMAIL`: verified sender and support configuration. Mail is not yet durable and needs a retry queue.
- `CRON_SECRET`: a unique long random secret for the expiry route.
- `BACKGROUND_EXPIRY_ENABLED=false`: explicitly disable the in-process timer in serverless hosting.

Apply migrations as a separate release step, not by relying on a web request. Import and deploy the backend, then check `https://YOUR-BACKEND/api/health`. A successful health check is not a payment or security test.

## Frontend project variables

Set `API_ORIGIN=https://YOUR-BACKEND` on the Next.js project before building. Set `NEXT_PUBLIC_PREVIEW_MODE=true` for staging. Import and deploy the frontend; confirm that `https://YOUR-SITE/api/health` reaches the backend. Use a permanent canonical domain for `FRONTEND_URL`, Paystack and admin session/CSRF checks. Configure a private production origin and secure admin access before launch.

## Paystack test sequence

1. In Paystack's **test** dashboard configure the webhook to `https://YOUR-SITE/api/paystack/webhook`. Ensure it is public HTTPS and not behind Vercel deployment protection.
2. Make a full sandbox booking through the frontend. Confirm that verification occurs server-side and that the reservation becomes sold exactly once and the ticket is issued.
3. Repeat for cancellation/failure, timeout, duplicate and delayed webhook, mismatched amount/currency, and a payment arriving after expiry. Confirm that an expired late payment is flagged for manual reconciliation rather than issuing a ticket for a resold seat.
4. Verify real SMTP delivery, guest link access, PDF, QR scanning, repeated scan rejection, and support/recovery. The current email send has no durable queue.
5. Check with Paystack that KES, M-PESA and cards are enabled for the merchant. Do not assume every channel is available.
6. Independently audit authentication, database races and reconciliation; implement durable background jobs, shared rate limiting, monitoring and refunds. Only after these checks, authorize live operations and set the real key privately with `PAYSTACK_ALLOW_LIVE=true`.

## Reservation expiry

Call the backend endpoint `GET /api/internal/expire` from a trusted scheduler using `Authorization: Bearer <CRON_SECRET>`. Never put the secret in the URL or source code. A missing or wrong secret gets 401. Verify and monitor actual scheduler execution; website requests also check for expired holds, but that is not a replacement for a reliable scheduler.

## GitHub

The project excludes `.env`, `.env.local`, databases, dependencies and build outputs via `.gitignore`. Before pushing, inspect the diff and confirm that no secrets or real customer data are included. Connect/import the GitHub repository through the Vercel dashboard. Until a repository URL and authenticated push access are available, the repository has not been created or updated by this session.
