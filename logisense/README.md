# LogiSense – local POC

AI-assisted pharma shipment incident management. This version runs **fully on your
laptop** – no Azure needed – and is structured so each piece can later move to the
cloud architecture (Static Web Apps + App Service + Foundry).

```
logisense/
├── backend/            FastAPI (Python)  -> later: Azure App Service
│   ├── app/            API, rule engine, evidence AI, agent, storage
│   ├── sops/           SOP documents (synthetic) used for RAG
│   ├── simulator.py    Temperature simulator (POC data source)
│   └── .env.example    Settings (copy to .env)
├── frontend/           React + Fluent UI  -> later: Azure Static Web Apps
└── sample_data/        Synthetic evidence files to upload
```

## 1. What you need on your machine

| Tool | Version | Check with |
| --- | --- | --- |
| Python | 3.11 or newer | `python --version` |
| Node.js (includes npm) | 20 LTS or newer | `node --version` |
| Git | any | `git --version` |
| VS Code (recommended) | any | – |
| Azure CLI | only for AI_MODE=azure | `az --version` |

No database server is needed – SQLite is created automatically in `backend/data/`.

## 2. Run the backend (terminal 1)

```bash
cd backend
python -m venv .venv
# Windows:      .venv\Scripts\activate
# Mac / Linux:  source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # Mac/Linux: cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs to see and try every API.

## 3. Run the frontend (terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## 4. How data gets in (all from the app)

| What | How | Where it is stored |
| --- | --- | --- |
| New shipment | Dashboard → **+ New shipment** | `shipments` table |
| Temperature readings | `simulator.py` (stands in for the truck data loggers) | `readings` table |
| Incident – automatic | Rule engine, when a reading is outside the allowed range | `incidents` table (Raised by: Rule engine) |
| Incident – manual | Dashboard → **Report incident** (damage, delay, temperature, other) | `incidents` table (Raised by: your name) |
| Evidence files | Incident page → **Upload & analyse** | Files in `backend/data/files/<incident>/`, AI results in `evidence` table |
| Report and QA decision | **Run AI investigation**, then **Approve / Reject** as QA | `reports` table + `backend/data/files/<incident>/reports/` |

Send temperature readings (terminal 3):

```bash
cd backend
# activate the same .venv as above
python simulator.py                          # SHP-1042 goes out of range
python simulator.py --hot SHP-1050           # choose which shipments go out of range
```

The simulator sends readings for **every** shipment in the database, including ones
you created in the app.

## 5. Demo flow

1. Open an incident from the dashboard (or create one with **Report incident**).
2. Upload the files from `sample_data/` (invoice PDF, carrier email, driver voice note `.txt`, package photo).
3. Click **Run AI investigation** – a draft report with severity and SOP references appears.
4. Switch the role (top right) to **QA**, enter a reviewer name and **Approve**.

## 6. AI modes

| `AI_MODE` | What runs | Needs |
| --- | --- | --- |
| `mock` (default) | Rule-based stand-ins for every AI step, so the full flow works offline | Nothing |
| `azure` | gpt-5-mini (chat, vision, function calling), Azure Language, Azure Speech | `pip install -r requirements-azure.txt`, `az login`, endpoints in `.env` |

In `azure` mode authentication uses `DefaultAzureCredential`: your `az login` locally,
the App Service Managed Identity in the cloud – no keys in code (Speech key is the one
local exception; move it to Key Vault in the cloud).

Roles your Azure account needs for `azure` mode: **Cognitive Services OpenAI User**
on the Foundry/OpenAI resource and **Cognitive Services User** on the Language resource.

Voice notes in `azure` mode must be `.wav` files.

## 7. What changes when moving to the cloud

**Ready-made scripts:** see `deploy/README-AZURE.md` (`01-create-azure.ps1` creates everything, `02-deploy-code.ps1` deploys).


| Local now | Cloud later | Change needed |
| --- | --- | --- |
| SQLite file | Azure SQL Database | Set `DATABASE_URL`; install ODBC Driver 18 |
| `backend/data/files` | Azure Blob Storage | `STORAGE_MODE=azure`, `BLOB_ACCOUNT_URL` |
| Keyword SOP search (`sop_search.py`) | Azure AI Search vector index | Replace `search_sops()` body, same signature |
| Invoice via PDF text (+ gpt-5-mini) | Content Understanding prebuilt-invoice | Replace `_azure_invoice()` |
| Agent loop with gpt-5-mini function calling | Foundry Agent Service | Register the same 4 tools on a Foundry agent |
| Role dropdown in the header | Entra ID sign-in + app roles | Static Web Apps auth |
| Vite proxy for `/api` | Separate App Service URL | Set `VITE_API_BASE_URL`, `CORS_ORIGINS` |
| `uvicorn --reload` | App Service startup command | `gunicorn -w 2 -k uvicorn.workers.UvicornWorker app.main:app` |

## 8. Reset

Stop the backend and delete `backend/data/` to start with a clean database.
Do this also after updating the code to a version with database changes.

To browse the data: open `backend/data/logisense.db` in **DB Browser for SQLite**
or the VS Code "SQLite Viewer" extension, or use http://localhost:8000/docs.

All shipments, SOPs and evidence files are synthetic – do not upload real client data.
