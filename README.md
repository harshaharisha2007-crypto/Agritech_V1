# AgriTech — Smart Farming Web App

AgriTech is a mobile-friendly Smart Farming web application with an Indian crops directory, AI leaf disease detection, live weather, daily All-India Mandi prices, tractor/machinery rentals, precision NPK calculator, Leaflet/Google Maps soil health mapping, B2B direct buyer board, and multilingual voice navigation (`en`, `kn`, `hi`, `te`, `ta`, `mr`).

## Project Structure

```text
AgriTech/
├── index.html          # Frontend SPA (GitHub Pages, unchanged visual design)
├── config.js           # Environment-aware API_BASE_URL (localhost vs cloud)
├── yolo-disease.js     # Client-side image compression before AI leaf upload
├── DEPLOYMENT.md       # Step-by-step Local -> Hugging Face -> AWS/Oracle guide
└── backend/
    ├── Dockerfile          # Portable container (works on Local, HF Spaces, AWS, Oracle)
    ├── docker-compose.yml  # Local Docker test stack (http://localhost:8000)
    ├── requirements.txt    # Lightweight CPU Python dependencies + ONNX Runtime
    ├── .env.example        # Environment variables template
    ├── models/             # Drop leaf_disease.onnx + labels.json here
    └── app/
        ├── main.py         # FastAPI entrypoint, CORS, /health
        ├── config.py       # Settings loader (PORT, DATABASE_URL, AI_MODE, keys)
        ├── database.py     # SQLAlchemy models (SQLite local / Postgres cloud)
        ├── data/crops.py   # Indian crops dataset
        ├── services/
        │   ├── ai_model.py # Pluggable AI driver (onnx | remote | demo)
        │   └── cache.py    # In-memory TTL cache
        └── routers/        # /crops, /analyze-leaf, /scan-history, /market-prices, /weather, /equipment, /soil-cards, /buyer-leads
```

## Quick Start (Local PC)

See [DEPLOYMENT.md](./DEPLOYMENT.md) for the complete Local -> Docker -> Hugging Face Spaces -> AWS / Oracle Cloud workflow.
