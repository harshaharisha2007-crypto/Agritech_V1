# AgriTech Deployment Guide (Local → Hugging Face → AWS / Oracle)

This guide walks through the exact portable workflow: build and test locally, deploy free 24/7 on **Hugging Face Spaces**, and migrate seamlessly to **AWS** or **Oracle Cloud** using the exact same Docker container.

---

## Stage 1: Test Locally on Windows PC

### Option 1A — Quick Test with Python (No Docker required)
1. Open a terminal in `backend/`:
   ```powershell
   cd d:\harsha_agritech\backend
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   copy .env.example .env
   ```
2. Edit `backend\.env` and add your `WEATHER_API_KEY` and `DATA_GOV_API_KEY` (Weather still works via Open-Meteo fallback even if `WEATHER_API_KEY` is blank).
3. Put your model in `backend\models\`:
   - Export your trained YOLO/PyTorch model to ONNX:
     ```bash
     yolo export model=best.pt format=onnx imgsz=224
     ```
   - Save as `backend\models\leaf_disease.onnx` + `backend\models\labels.json`, and set `AI_MODE=onnx` in `.env`.
   - *(Or leave `AI_MODE=demo` for initial UI testing, or set `AI_MODE=remote` + `REMOTE_AI_URL=...` if your model is already hosted elsewhere.)*
4. Start the backend:
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```
5. In a second terminal, serve the frontend from `d:\harsha_agritech`:
   ```powershell
   cd d:\harsha_agritech
   python -m http.server 5500
   ```
6. Open `http://localhost:5500` in your browser (`config.js` automatically points to `http://localhost:8000`).

### Option 1B — Build & Test Full Docker Image Locally
*(Requires [Docker Desktop for Windows](https://www.docker.com/products/docker-desktop/).)*
```powershell
cd d:\harsha_agritech\backend
copy .env.example .env
docker compose up --build
```
Verify `http://localhost:8000/health` and `http://localhost:8000/docs`, then test the frontend at `http://localhost:5500`.

---

## Stage 2: Deploy Same Docker Backend on Hugging Face Spaces (Free 16 GB RAM)

Because Hugging Face Spaces restarts containers occasionally, **do not rely on local SQLite there**—connect a free PostgreSQL database so equipment listings, buyer leads, soil cards, and scan history never reset.

1. **Create a Free Postgres DB (2 minutes):**
   - Sign up at [Neon](https://neon.tech) or [Supabase](https://supabase.com) and create a project.
   - Copy the `postgresql://...` connection string.
2. **Create a Hugging Face Docker Space:**
   - Go to [huggingface.co/new-space](https://huggingface.co/new-space).
   - **Space name:** `agritech-api`
   - **SDK:** **Docker** (Blank)
   - **Hardware:** **CPU basic · 2 vCPU · 16 GB RAM · Free**
3. **Push `backend/` contents to the Space repo:**
   - Hugging Face Spaces requires a `README.md` at the root of the Space with YAML metadata:
     ```yaml
     ---
     title: AgriTech API
     sdk: docker
     app_port: 7860
     ---
     ```
   - Copy everything inside `d:\harsha_agritech\backend\` (including `Dockerfile`, `requirements.txt`, `app/`, `models/`) into the root of your HF Space repo and push.
   - *(If `leaf_disease.onnx` is larger than 10 MB, Hugging Face handles it automatically via `git lfs` — `huggingface.co` supports large weights natively!)*
4. **Add Space Secrets (Settings → Variables and secrets):**
   - `DATABASE_URL` = your Neon/Supabase Postgres URL
   - `WEATHER_API_KEY` = your WeatherAPI key
   - `DATA_GOV_API_KEY` = your data.gov.in key
   - `AI_MODE` = `onnx` (or `remote`)
   - `ALLOWED_ORIGINS` = `https://harshithr391-pixel.github.io`
5. **Connect GitHub Pages Frontend:**
   - Once the Space status shows **Running**, copy its direct URL:
     `https://<your-hf-username>-agritech-api.hf.space`
   - Update `PRODUCTION_API_URL` in `config.js` and push `index.html`, `config.js`, and `yolo-disease.js` to `harshithr391-pixel/AgriTech` on GitHub.

---

## Stage 3: Shift to AWS or Oracle Cloud (Same Docker Container)

When you are ready for an always-on dedicated server with zero sleep time:

### Option 3A — Oracle Cloud (OCI Always Free ARM VM — Up to 4 OCPU / 24 GB RAM)
1. Provision an **Ubuntu ARM64 (Ampere A1)** VM on Oracle Cloud Always Free.
2. Open ingress ports `80`, `443`, and `8000` in the OCI Security List + `ufw`.
3. Install Docker on the VM, clone your repo (or pull your image), and run:
   ```bash
   cd AgriTech/backend
   cp .env.example .env   # fill in DATABASE_URL, API keys, AI_MODE=onnx
   docker compose up -d --build
   ```
   *(Since the `Dockerfile` compiles cleanly on `linux/arm64` as well as `linux/amd64`, it builds natively on Oracle ARM!)*
4. Put **Nginx + Certbot (HTTPS)** or **Cloudflare** in front of port `8000`, then update `PRODUCTION_API_URL` in `config.js`.

### Option 3B — AWS (App Runner / ECS Fargate / EC2)
- **Fastest managed path (AWS App Runner):**
  1. Push your `backend/` Docker image to **Amazon ECR**.
  2. Create an **App Runner** service pointing to the ECR image, port `7860` (or `8000`), `2 vCPU / 4 GB RAM` (recommended for ML inference).
  3. Set the exact same environment variables (`DATABASE_URL` pointing to AWS RDS Postgres or Neon, `WEATHER_API_KEY`, `DATA_GOV_API_KEY`, `AI_MODE=onnx`, `ALLOWED_ORIGINS`).
  4. Update `PRODUCTION_API_URL` in `config.js` to the App Runner HTTPS URL.
- **EC2 VM path:** Launch an Ubuntu `t3.medium` (4 GB RAM) EC2 instance, install Docker, run `docker compose up -d --build`, and attach an Nginx/Caddy HTTPS reverse proxy.
