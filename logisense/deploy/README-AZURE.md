# LogiSense: Azure deployment (MSDN, low cost)

## What gets created (one resource group: `rg-logisense-poc`)

| Local | Azure | Tier | Approx. cost / month |
|---|---|---|---|
| React (Vite :5173) | Static Web Apps | Free | 0 |
| FastAPI (:8000) | App Service, Linux, Python 3.11 | B1 (F1 when idle) | ~13 USD on B1 |
| SQLite file | Azure SQL Database, serverless | Free offer | 0 (auto-pauses if the free limit is used up) |
| `backend/data/files` | Blob Storage (`evidence` container) | Standard LRS | < 1 USD |
| Mock AI | Foundry (AI Services) + gpt-5-mini | GlobalStandard, pay per token | cents for a demo |
| Mock email analysis | Azure Language | F0 (falls back to S0) | 0 |
| Mock voice | Azure Speech | F0 (falls back to S0) | 0 |
| (none) | Managed Identity + RBAC | n/a | 0 |

**Total: roughly 13-15 USD/month on B1, or almost 0 on F1.** Fits the 50 USD MSDN credit.

Left out on purpose in phase 1, to save credits:

- VNet, private endpoints and AI Search Basic (about 75 USD/month for Search, plus about 7 USD/month per private endpoint).
- Application Insights (not covered by the credit).
- Key Vault (the Speech key is kept as an encrypted App Setting).

All of these are phase 2.

## Before you start (Windows)

```powershell
winget install Microsoft.AzureCLI      # then open a NEW terminal
az login
az account set --subscription "<MSDN subscription name>"
az account show -o table               # confirm it is the MSDN one
```

## Steps

```powershell
cd C:\Users\chahat\Downloads\logisense\logisense
powershell -ExecutionPolicy Bypass -File .\deploy\01-create-azure.ps1
#  -> run the 4 SQL lines it prints, in Portal > SQL database > Query editor
powershell -ExecutionPolicy Bypass -File .\deploy\02-deploy-code.ps1
```

Then send readings to the cloud:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python simulator.py --base-url https://<app-name>.azurewebsites.net
```

## Save credits

```powershell
.\deploy\03-save-credits.ps1 pause    # B1 -> F1 (free) after the demo
.\deploy\03-save-credits.ps1 resume   # F1 -> B1 before the demo
.\deploy\03-save-credits.ps1 delete   # remove everything
```

Also set a budget in the portal: **Cost Management > Budgets > Add**, for example 20 USD, with an alert at 80%.

## Troubleshooting

| Problem | Fix |
|---|---|
| `InsufficientQuota` / model not available when deploying gpt-5-mini | Re-run with `-ChatModel gpt-5-nano`, or `-ChatCapacityK 5`, or `-Location swedencentral` |
| Backend 500, logs show `Login failed for user '<token-identified principal>'` | The SQL grant step was not run. Run the 4 SQL lines. |
| Logs show `Can't open lib 'ODBC Driver 18 for SQL Server'` | App setting `SQL_ODBC_DRIVER=ODBC Driver 17 for SQL Server` |
| 403 from OpenAI, Language or Blob | Role assignments take 5-10 minutes to apply. Wait, then restart the web app. |
| Browser shows a CORS error | App setting `CORS_ORIGINS` must be exactly `https://<swa-host>` |
| First request is slow or times out | The serverless SQL DB was paused and is waking up (about 1 min). Retry. |
| See logs | `az webapp log tail -g rg-logisense-poc -n <app-name>` |

## Notes

- Voice notes: in Azure mode, a `.wav` file goes to Azure Speech. The sample `.txt` is already a transcript, so it is used as-is.
- No passwords or keys in code. App Service uses Managed Identity for SQL, Blob, Foundry and Language. Only the Speech key is an App Setting.
- `.env` is not used in the cloud. App Settings replace it.
