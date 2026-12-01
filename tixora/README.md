# Tixora

A new, separate Next.js + FastAPI ticketing project. The frontend and API communicate over REST. The current preview contains sample event and seating data; it does not charge customers when Paystack is not configured.

**Status: development / production-oriented foundation, not yet cleared for live sales.** A real Paystack transaction, PostgreSQL contention, SMTP delivery, production security and deployment have not been independently verified. See the go-live work below. The seeded event, starting prices, seats and venue details are supplied as examples and must be confirmed with the organizer; the generated stadium image and seating diagram are illustrative, not an official depiction. No affiliation or seller authorization is asserted by this project.

## Project layout

```
frontend/                Next.js App Router, TypeScript, CSS and customer/admin UI
  app/                   Homepage, events, event details, booking, checkout, tickets, admin
  components/            Reusable UI, interactive SVG stadium map and screens
  lib/api.ts             Typed REST client and shared display types
  public/stadium.jpg     Generated illustrative image (no club crests)
backend/
  app/                   FastAPI, configuration, database, models, booking, Paystack, email
  migrations/            Alembic configuration and initial migration
  tests/                 API / booking tests with a mocked Paystack gateway
  requirements.txt       Python dependencies
```

## Local preview

Requirements: Node.js 20+ and Python 3.11+. Two terminals are needed. The frontend uses a server-side Next.js rewrite for `/api/*`, so the browser never calls `localhost:8000` directly.

1. Start the API in development mode. It uses a disposable SQLite file by default, creates tables, and seeds the event automatically. This is **only for development**; PostgreSQL is required for production.

   ```bash
   cd backend
   python3 -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   ```

   For a quick SQLite preview, replace `DATABASE_URL` in `backend/.env` with `sqlite:///./tixora.db`, set a development-only `ADMIN_PASSWORD`, and leave `PAYSTACK_SECRET_KEY` blank. Start:

   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

2. Start the website:

   ```bash
   cd frontend
   npm ci
   cp .env.example .env.local
   # Set NEXT_PUBLIC_PREVIEW_MODE=true to show the demo notice.
   npm run dev
   ```

3. Open `http://localhost:3000`. Explore the event, use the map or “Find my seats”, select seats, and continue to checkout. With no Paystack key, checkout returns an explicit error and **does not mark a payment successful**. Don't enter real customer details into a shared preview. The admin is at `/admin`, using the username and password from the backend environment. The browser preview launched in this workspace uses temporary credentials `admin` / `preview-only-change-me`; never reuse them.

## PostgreSQL and migrations

Create a PostgreSQL database and user. Set `DATABASE_URL` in `backend/.env` to a psycopg URL, for example `postgresql+psycopg://USER:PASSWORD@HOST:5432/tixora`. From `backend/` with the virtual environment activated:

```bash
alembic upgrade head
python -m app.seed  # sample data, only when desired
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

In development the app also creates missing tables and seeds the sample event at startup. Production mode does neither; run migrations separately. For an existing database use migrations, never delete it to reseed. The initial migration includes the partial unique active-seat-reservation index. The booking service locks rows and conditionally transitions availability, snapshots prices on booking items, and issues one ticket per booking item after verified payment. Reservation expiration is handled by a background task and is also checked on availability/booking requests. A real deployment needs a durable, monitored scheduler and tested PostgreSQL concurrency behaviour; the in-process timer is not a reliable job system.

## Paystack setup (test only until certified)

- Set `PAYSTACK_SECRET_KEY` to a Paystack **test** secret key in the backend environment only; never place it in `NEXT_PUBLIC_*` or commit it. The API uses Paystack's initialize and verify endpoints with amounts in minor currency units and `KES` currency.
- Set `FRONTEND_URL` to the actual HTTPS frontend origin. Set the Paystack webhook URL to `https://YOUR-FRONTEND/api/paystack/webhook`, with the Next.js API proxy pointed at the FastAPI backend. Use an HTTPS tunnel for local webhook tests.
- The handler checks the `x-paystack-signature` HMAC and independently verifies the transaction with Paystack before checking reference, currency, amount and success status. The browser return page also asks the backend to verify. Duplicate success processing should not issue duplicate tickets.
- Live keys are deliberately inactive unless `ENVIRONMENT=production`, `PAYSTACK_ALLOW_LIVE=true`, an HTTPS `FRONTEND_URL`, PostgreSQL, and SMTP host/from are configured. This configuration guard is not a substitute for completing the launch checklist. Never set a live key in the shared preview.
- M-PESA/card availability depends on Paystack's support for your merchant, account, currency and enabled channels. Verify those capabilities with Paystack; the application does not guarantee a particular channel.
- A successful transaction arriving after a hold expired is marked `review` rather than issuing a ticket for a potentially resold seat. A real operations team must reconcile and refund or resolve these cases. There is no automated refund workflow in this project.
- Initialize timeouts can leave a payment in `initializing` because the provider may have accepted a request whose response was lost. Reconcile those with Paystack before retrying. No real or test key means payment initialization returns 503 and no charge is attempted.

## Email and ticket validation

Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `FRONTEND_URL`, and `SUPPORT_EMAIL`. On successful verification, the backend attempts to send a secure guest-ticket link. If SMTP isn't configured, no email is sent; the original browser session can still access tickets. The current email task is not a durable queue: build retries, delivery tracking, and support tooling before production. The guest link is a private bearer credential and must be protected. PDF tickets and QR values are accessible only using a booking access token or signed email link. QR scanning requires an authenticated admin, and the database performs a conditional valid-to-used transition. Camera scanning requires HTTPS and browser permission; manual token entry is also supported.

## Admin

`/admin` provides event creation/editing and publication, categories and prices, per-event sections and seat generation, block/release controls, booking/ticket lists, summary counts, and QR scanning. The preview uses one environment-configured administrator and a signed HTTP-only session cookie, not a full multi-admin identity system. Roles in the user table are not yet wired into individual staff accounts. Customers can check out as guests or optionally sign in with an emailed link to view bookings made while signed in; see Optional customer accounts below.

For different events, create categories and sections in **Inventory**; the stadium SVG currently lays out the three numbered levels as generic elliptical rings. Other areas are selectable in the list. Custom venue-specific geometry and seat coordinates are not yet configurable in the UI and must be implemented before promising faithful maps for arbitrary venues.

## Testing

```bash
cd backend
. .venv/bin/activate
python -m pytest -q
cd ../frontend
npm run typecheck
npm run build
```

The included tests run on SQLite and use a mocked Paystack gateway. They cover reservation conflict, expiry, booking access, webhook signature, duplicate success, amount mismatch, failed verification, PDF output, and duplicate QR scans. They are not a substitute for simultaneous PostgreSQL transaction tests or an actual Paystack sandbox purchase. The workspace preview was additionally checked in a browser for homepage navigation, admin sign-in, map selection on mobile and checkout behaviour without a key.

## Before real sales

- Confirm the event, venue, prices, seating, merchant authorization, support contacts, business policies and licensing. Do not advertise example inventory as real.
- Replace the single shared environment admin with managed user accounts, password hashing, MFA, per-user roles, session revocation, audit logging and strong credential rotation. Provide distinct scanner permissions.
- Replace the process-local throttling with a shared atomic rate limiter and trusted proxy IP configuration; add abuse monitoring and protections on every sensitive route. Review CSRF, headers, cookie policies, CORS, brute-force protection, guest access links, retention and privacy.
- Run concurrent multi-process tests against PostgreSQL: hold vs hold, payment vs expiry, retries, scanning, duplicate and out-of-order callbacks, network failures and recovery. Independently audit all transactional logic and database constraints. Test migrations against PostgreSQL, not just SQLite.
- Test actual Paystack sandbox M-PESA/card availability, webhooks, callback races, amount/currency checks and operational reconciliation; establish late-payment and refund procedures. Obtain Paystack approval before live mode.
- Use a durable, monitored background worker/scheduler and transactional email delivery queue; set backups, alerting, incident response, PII retention and recovery procedures. Add reporting, cancellation/refunds and reconciliation tooling.
- Set `ENVIRONMENT=production`, PostgreSQL, a strong unique `SESSION_SECRET`, admin credentials and the real HTTPS `FRONTEND_URL`. Restrict API access to trusted infrastructure. Deploy the frontend and backend separately with TLS and private secrets. Conduct accessibility, load and independent security testing before launch.

## Optional customer accounts (development foundation)

Customers may check out as guests, or sign in / create an account using a one-use email link. The link expires after 15 minutes, requires an explicit confirmation click, and creates a revocable, HTTP-only customer session. While signed in, new seat holds are linked to that customer and appear in **My account**, including their status and tickets after payment verification. A guest may sign in and use **Save guest booking to my account** on their secure ticket page. Existing guest orders are never automatically claimed by matching an email address: a valid booking-specific access credential is required.

To test sign-in, set a **working STARTTLS SMTP provider** in `backend/.env` (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM`), and set `FRONTEND_URL=http://localhost:3000`. Restart the backend. Without SMTP, sign-in link requests return an error; guest booking remains available. The email provider must be able to deliver to your test inbox. Never commit `.env` or enter production secrets in the shared preview. Login links go to `/account/confirm` with the token in the URL fragment; opening the email alone does not consume the link.

For existing PostgreSQL databases run `alembic upgrade head` to apply `0002_customer_auth`. Development SQLite creates missing tables at startup. The included tests mock SMTP; actual delivery, multi-process races, rate limits and production authentication hardening still need independent testing. In particular, add shared rate limiting and abuse controls, delivery monitoring/retries, session-management and revocation controls, data-retention cleanup, and security review before launch. Sign-in links and sessions must be kept private. Logging in does not automatically associate old guest purchases.

## Supabase PostgreSQL

Use a **new development-only project** until the application has been security-reviewed. Copy the connection string from Supabase → Connect. Never share it or commit it; it contains a database password. Do not use a production database for the seeded preview.

- **Local development and migrations:** the Supabase **Session pooler** (port 5432) works on IPv4 networks. The direct connection is appropriate for migrations too, when your network supports its IPv6 address (or you have Supabase's IPv4 add-on).
- **Vercel serverless runtime:** use the Supabase **Transaction pooler** (port 6543), set `DATABASE_POOL_MODE=transaction`, and use `postgresql+psycopg://`. This disables psycopg prepared statements and caps each warm function instance's local pool at one connection. It does not enforce a global limit across all instances.
- Set `sslmode=require` in the connection string and percent-encode special characters in the password. If the URL has no query string, append `?sslmode=require`; otherwise use `&sslmode=require`. Keep `DATABASE_POOL_MODE=session` for the direct or session pooler.
- From `backend/` with your virtual environment ready, put the **session** URL in `backend/.env` as `DATABASE_URL`, then run `alembic upgrade head`. Development startup will create missing tables and seed sample data. If the database has other applications or existing tables, do not run this initial migration without review; table names may conflict.
- For Vercel configure the **transaction** URL and mode in the backend project's private environment variables, and run migrations separately using a session/direct URL. No database password belongs in frontend variables. Never run seed data on a live ticketing database without explicit authorization.
- **Before exposing any Supabase project:** the application migrations create tables in the default schema, but do not set up Supabase Row Level Security policies. Disable the Supabase Data API for this project if it isn't needed, or independently secure every exposed table and grant before exposing the API. A public anon key is not a substitute for access control. Review service/database roles and connection restrictions. Do not allow unauthenticated clients to read customer, booking, token, payment, or ticket data.

This configuration has unit coverage only; a real Supabase connection, PostgreSQL migrations, concurrency, permissions, and transaction-pooler behavior have not been tested against a live project.
