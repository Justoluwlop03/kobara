# Kobara Insurance — AI Assistant

Customer website with an AI chat assistant, plus a staff dashboard. The assistant
knows only what the insurer uploads and publishes (Staff → Train the bot).
All customers, policies and prices are sample data.

```
backend/    FastAPI + SQLAlchemy + Alembic (deploy on Render)
frontend/   Next.js 16 + TypeScript + Tailwind v4 (deploy on Vercel)
```

## Deploy

On Render: see [DEPLOY.md](DEPLOY.md) (`render.yaml` Blueprint, Supabase database).

## Run locally

**Backend** (Python 3.12+)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env          # edit SECRET_KEY; DATABASE_URL defaults to SQLite
.venv\Scripts\alembic upgrade head
.venv\Scripts\python -m app.seed.seed     # staff logins, settings, product list (no sample data)
# optional: .venv\Scripts\python -m app.seed.seed --demo                # made-up customers, claims, quotes, prices
# optional: .venv\Scripts\python -m app.seed.seed --clear-sample-data   # remove them again
.venv\Scripts\uvicorn app.main:app --reload --port 8000
.venv\Scripts\python -m pytest -q         # tests
```

For PostgreSQL set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db`.

**Frontend** (Node 20+)

```powershell
cd frontend
npm install
copy .env.example .env.local    # BACKEND_URL=http://localhost:8000
npm run dev                     # http://localhost:3000
```

The browser only talks to Next.js; `/api/*` is proxied to FastAPI, so staff
cookies are first-party.

## Staff accounts

**Sample accounts** (for trying the system; switch them off before going live). Password for all: value of
`DEMO_STAFF_PASSWORD`.

| Email | Role |
|---|---|
| admin@kobara.demo | Admin |
| agent@kobara.demo, agent2@kobara.demo | Agent |
| claims@kobara.demo | Claims officer |

**Going live: create your real admin** on the server, then switch the samples off:

```
cd backend
.venv\Scripts\python -m app.seed.create_admin --email you@yourcompany.com --name "Your Name" --switch-off-demo
```

It prints a temporary password once. Sign in, choose your own password, then:

- **My account** (click your name at the bottom left): change your password and turn on two-step login
  (Google Authenticator, Microsoft Authenticator or similar).
- **Staff** (admins): add people with a role, reset a password or two-step login, switch accounts off, and
  require two-step login for everyone. New people get a temporary password and must choose their own.
- Last admin locked out or lost their phone? Run the same `create_admin` command with their email: it makes the
  account an admin again, resets its password and clears its two-step login.

## AI assistant (Groq)

Set in `backend/.env`:

```
AI_PROVIDER=groq
AI_API_KEY=gsk_...            # from console.groq.com
AI_MODEL=openai/gpt-oss-120b  # tested: calls tools correctly
```

**Backup keys:** an admin can add more keys at Staff → Settings → AI keys.
The assistant uses the `.env` key first, then each backup in order. A key
that is rate limited or out of credit is rested and the next one is used
straight away. Saved keys are encrypted with `SECRET_KEY`, so if you change
`SECRET_KEY` you must add those keys again.

**Training the bot:** admins use Staff → Train the bot to upload PDFs (policy
wordings, product guides, company information: upload → test → publish), write
approved answers, answer the questions the bot could not, add house
instructions, and test the bot privately. Uploaded files are stored privately in
`backend/uploads/` (set `UPLOAD_DIR`; back it up with the database). PDFs must
contain selectable text: scans are rejected.
The bot serves customers, prospects and investors. Upload investor documents (annual reports, company profile) the same way; it never gives investment advice or forecasts, and sends investors to the investor relations contact set on the Website page (or to staff). Each chat is tagged customer / prospect / investor / other, and staff can filter and correct the tag in Conversations.
New chat visitors enter their name, email and phone number and agree to the chat contact notice before the conversation is created. Staff can see those details in Conversations. This contact form does not verify a customer's identity or grant access to policy information.
The bot's safety rules in `backend/app/ai/prompt.py` cannot be changed there.

Without a key the chat still works: customers get a friendly message and a
"Talk to a person" button. Any OpenAI-compatible provider works by setting
`AI_BASE_URL`. Check the real model's behaviour with:

```powershell
$env:LIVE_AI_TESTS="1"; .venv\Scripts\python -m pytest tests/test_live_ai.py -v
```

## Database on Supabase

The backend works with SQLite locally and with Postgres (Supabase) in production.
Only the backend talks to the database; the website never does, so Supabase's
publishable and secret API keys are not used.

1. In Supabase: Project → Connect → copy the **Session pooler** connection string
   and put your database password in it.
2. In `backend/.env`: `DATABASE_URL=postgresql://postgres.<ref>:<password>@aws-<n>-<region>.pooler.supabase.com:5432/postgres`
3. Create the tables: `.venv\Scripts\alembic upgrade head`
4. Copy your existing data (optional, target must be empty):
   `.venv\Scripts\python -m app.seed.copy_db --source sqlite:///./kobara_dev.db`
5. Restart the backend.

Every table gets row level security with no policies, and Supabase's `anon` and
`authenticated` roles lose access, so nobody can read the tables through
Supabase's own web API. Migrations and backend startup both re-apply this.
Uploaded files (PDFs, logo) still live in `backend/uploads/`, not in Supabase.

## Customising the website

Admins use Staff → Website to change, without touching code:

- **Brand & contact:** company name, assistant name, logo (PNG/JPG/WebP, up to
  1 MB, stored in `backend/uploads/branding/`), main and accent colours (colours
  too light for white text are refused), phone, email, address, working hours,
  emergency number and the chat welcome message.
- **Home page:** every heading, paragraph and button, the trust strip, how it
  works, claims steps, FAQ and closing section, each with a show/hide switch.
  `{assistant}` and `{company}` in the text are replaced with the names above.
  "Reset page text to default" brings back the original wording.
- **Products:** name, description, up to four key points, show/hide and order.

Every change is recorded in the audit log.

## Build phases and current scope

The staff dashboard now includes claims review (assignment, status changes, notes and event history) and a renewals
queue with saved reminder previews. Reminder previews are not delivered to customers. Supporting claim-file metadata
is visible, but customer claim intake, evidence upload/download, verification codes and actual outbound delivery still
need to be connected before those customer journeys are live.

1. ✅ Project setup, database, sample data, staff login
2. ✅ Chat assistant (Groq): policy answers from approved documents, handover, live staff replies
3. ✅ Quotes from the insurer's editable prices, call-back requests, agents' leads queue (Leads & quotes)
4. âœ… Staff claims review and renewal preview queues; customer verification, customer claim intake and secure evidence handling remain to be built
5. Policy issuance, Paystack payments, paid renewals, real reminder email/SMS
6. Document editing with approval, branding, data export/delete, ✅ staff accounts + 2FA, backups, monitoring, security review, deployment
