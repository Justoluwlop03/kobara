# Deploying on Render

Two Render web services, both in **Frankfurt** (closest to the Supabase database in Ireland):

| Service | What it is | Address after deploy |
|---|---|---|
| `kobara-web` | Website, chat and staff dashboard (Next.js). The only address people use. | `https://kobara-web.onrender.com` |
| `kobara-api` | Backend (FastAPI). The website talks to it for you. | `https://kobara-api.onrender.com` |

The database stays on Supabase. Uploaded PDFs and the logo are stored in the database, so nothing is lost when
Render restarts or redeploys. `render.yaml` in this folder describes both services.

## Before you start

1. **Change the secrets that were shared in chats or emails**: the Supabase database password (Supabase → Project
   Settings → Database → Reset password), the Groq API key (console.groq.com → API Keys) and the Supabase secret API key.
   Put the new values in `backend/.env` and check the app still works locally.
2. **Create your real admin and switch off the sample accounts** (they use a password anyone can read in the README):

   ```
   cd backend
   .venv\Scripts\python -m app.seed.create_admin --email you@yourcompany.com --name "Your Name" --switch-off-demo
   ```

3. **Publish only real documents.** The sample policy handbook has invented cover terms. Replace it with the
   insurer's approved wordings in Train the bot → Documents before customers use the chat.

## 1. Put the code on GitHub (private repository)

Render deploys from a Git repository. In a terminal in this folder:

```
git init -b main
git add .
git commit -m "Kobara insurance assistant"
gh auth login                      # once: sign in to GitHub
gh repo create kobara-insurance-bot --private --source . --push
```

(Or create an empty **private** repository on github.com and follow its "push an existing repository" steps.)
`.env` files, local databases and `uploads/` are excluded by `.gitignore`. Never commit them.

## 2. Create the services from the Blueprint

1. render.com → **New** → **Blueprint** → connect GitHub → pick the repository.
2. Render reads `render.yaml` and asks for the values marked secret:

| Setting | Service | Value |
|---|---|---|
| `DATABASE_URL` | kobara-api | The `DATABASE_URL` line from `backend/.env` (the Supabase session pooler string) |
| `SECRET_KEY` | kobara-api | **The same** `SECRET_KEY` as `backend/.env`. Saved AI keys and two-step logins are encrypted with it; a different value makes them unreadable. If `backend/.env` has no SECRET_KEY yet, generate one: `python -c "import secrets; print(secrets.token_urlsafe(48))"`, and put it in both places. |
| `AI_API_KEY` | kobara-api | Your Groq key. Can stay empty if keys were added in Settings → AI keys. |
| `CORS_ORIGINS` | kobara-api | `https://kobara-web.onrender.com` |
| `BACKEND_URL` | kobara-web | `https://kobara-api.onrender.com` |

3. **Apply**. The first deploy takes a few minutes. The backend brings the database up to date by itself on every
   start (`alembic upgrade head`).
4. If Render had to give a service a different address (the name was taken), copy the real `kobara-api` address
   into `BACKEND_URL` on kobara-web and the real `kobara-web` address into `CORS_ORIGINS` on kobara-api. Render
   redeploys after a change.

`PROXY_SECRET` is created for you and shared by both services. It lets the backend trust the visitor IP that the
website passes on, which the login and chat rate limits need.

## 3. Check it

- `https://kobara-web.onrender.com/api/health` shows `{"status":"ok","demo_mode":false}`
- `https://kobara-web.onrender.com` opens the website; try the chat
- `https://kobara-web.onrender.com/staff/login`: sign in with your real admin, choose your password, turn on
  two-step login (My account), then Staff → **Require two-step login**

## Website on Vercel instead (backend stays on Render)

You can run the website on Vercel and only the backend on Render. `frontend/vercel.json` holds the Vercel settings
(Next.js, built in Frankfurt `fra1`, next to the Render backend).

1. On Render, deploy only **kobara-api** (delete kobara-web, or don't create it). Give kobara-api a
   `PROXY_SECRET` you choose: a long random value, e.g. `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. vercel.com → **Add New** → **Project** → import the GitHub repository.
3. **Root Directory: `frontend`** (Vercel asks when importing; it can't be set in vercel.json).
4. Environment Variables (Production):

| Name | Value |
|---|---|
| `BACKEND_URL` | `https://kobara-api.onrender.com` (your Render backend address) |
| `PROXY_SECRET` | **The same** value as kobara-api's `PROXY_SECRET` |

5. **Deploy**. Then on Render set kobara-api's `CORS_ORIGINS` to the Vercel address, e.g.
   `https://kobara.vercel.app`.
6. Check `https://<your-vercel-address>/api/health`, then sign in at `/staff/login`.

`BACKEND_URL` is read when the site is built: after changing it, redeploy on Vercel.

Check one PDF upload of a few MB in Train the bot → Documents after deploying: Vercel limits the size of requests
it passes on, so very large PDFs may need splitting.

## Free or paid

`render.yaml` starts on Render's **free** plan. Free services sleep after 15 minutes without visitors, and the first
visit after that waits up to a minute (the chat may show an error until the backend is awake). For a live front
desk, switch both services to **Starter** (Render dashboard → service → Settings → Instance type, or change
`plan: free` to `plan: starter` in `render.yaml`). Check Render's current prices before you do.

Keep **one** backend instance: the rate limiter is kept in memory.

## Your own domain

kobara-web → Settings → **Custom Domains** → add e.g. `www.yourinsurer.com` and follow the DNS steps. Then set
`CORS_ORIGINS` on kobara-api to that address too (comma separated).

## Updates

Push to the `main` branch and Render deploys both services automatically. Database changes (migrations) run when the
backend starts. Test locally first (`pytest` in `backend`, `npm run build` in `frontend`).

## Backups

The data lives in Supabase. On the free Supabase plan there are no automatic backups. For a live insurer, use a
paid Supabase plan (daily backups) or at least download a backup regularly (Supabase → Database → Backups).
