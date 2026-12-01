# Deployment Guide (Private GitHub + Streamlit Community Cloud + Optional Supabase PostgreSQL)

## 1. Ephemeral Filesystem Notice

On **Streamlit Community Cloud**, the container filesystem is ephemeral across app reboots or redeployments:
- Local SQLite (`data/runtime/drone_security.db`) and uploaded video/thumbnail files work during an active container session, **but are reset when the container restarts**.
- For persistent cloud storage across restarts, configure `DATABASE_URL` in Streamlit Secrets to point to a managed **Supabase PostgreSQL** (or Neon/RDS) database. The SQLAlchemy layer automatically creates all tables and switches from SQLite FTS5 to PostgreSQL relational indexing.

---

## 2. Step-by-Step GitHub Setup (Private Repository)

1. Verify `.gitignore` excludes `.env`, `.venv/`, `*.db`, `data/runtime/`, and `.streamlit/secrets.toml`.
2. Create a **Private** repository on GitHub (e.g., `drone-security-analyst-agent`).
3. Push the workspace:
   ```powershell
   git init
   git add .
   git commit -m "Initial commit: Drone Security Analyst Agent"
   git branch -M main
   git remote add origin https://github.com/<YOUR_USERNAME>/<YOUR_PRIVATE_REPO>.git
   git push -u origin main
   ```
4. Under **Repository Settings -> Collaborators**, invite `assignments@flytbase.com` as required by the assignment (keep the repository **Private**).

---

## 3. Streamlit Community Cloud Deployment

1. Sign in to [share.streamlit.io](https://share.streamlit.io/) with your GitHub account.
2. Click **New app** and select:
   - **Repository**: `<YOUR_USERNAME>/<YOUR_PRIVATE_REPO>`
   - **Branch**: `main`
   - **Main file path**: `app.py`
3. Open **Advanced settings -> Secrets** and configure (only add keys you want enabled; Demo Mode works with zero AI keys):
   ```toml
   # Optional: persistent PostgreSQL (Supabase)
   # DATABASE_URL = "postgresql+psycopg2://postgres:<PASSWORD>@<HOST>:5432/postgres"

   # Optional: enable Vision Mode + LLM Agent
   VLM_PROVIDER = "auto"
   AGENT_PROVIDER = "auto"
   OPENAI_API_KEY = ""
   GOOGLE_API_KEY = ""
   HUGGINGFACEHUB_API_TOKEN = ""
   ```
4. Click **Deploy!**
5. Once live, open the deployed URL, click **Run Quick Simulated Property Patrol (Demo Mode)** on the Overview page, and verify KPIs, Alerts, Frame Search, and AI Security Analyst Chat all respond properly.
