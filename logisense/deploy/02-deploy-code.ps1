<#
  LogiSense - Step 2: deploy code (backend -> App Service, frontend -> Static Web Apps).
  Run from the project root after 01-create-azure.ps1 and the SQL grant step.
  Re-run any time you change code.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot "azure-outputs.ps1")

function Check([string]$what) { if ($LASTEXITCODE -ne 0) { throw "FAILED: $what" } }

# ---------- Backend ----------
Write-Host "`n>> Packaging backend" -ForegroundColor Cyan
$zip = Join-Path $PSScriptRoot "backend.zip"
if (Test-Path $zip) { Remove-Item $zip }
Push-Location (Join-Path $Root "backend")
# tar.exe (built into Windows 10/11) writes a Linux-friendly zip. .env, .venv and data\ are NOT included.
tar.exe -a -c -f $zip --exclude "__pycache__" app sops requirements.txt
Check "zip backend"
Pop-Location

Write-Host "`n>> Deploying backend to App Service (pip install runs in Azure, takes 3-6 min)" -ForegroundColor Cyan
az webapp deploy -g $RG -n $WEBAPP --src-path $zip --type zip --timeout 900000 -o none
Check "deploy backend"

Write-Host "`n>> Waiting for /api/health (first start may take ~1-2 min while the SQL DB wakes up)" -ForegroundColor Cyan
$ok = $false
for ($i = 1; $i -le 20; $i++) {
    try {
        $h = Invoke-RestMethod "https://$APP_HOST/api/health" -TimeoutSec 30
        Write-Host "   backend is up: $($h | ConvertTo-Json -Compress)" -ForegroundColor Green; $ok = $true; break
    } catch { Write-Host "   not ready yet ($i/20)..."; Start-Sleep 15 }
}
if (-not $ok) { Write-Host "Backend not healthy. Check logs:  az webapp log tail -g $RG -n $WEBAPP" -ForegroundColor Red }

# ---------- Frontend ----------
Write-Host "`n>> Building frontend" -ForegroundColor Cyan
Push-Location (Join-Path $Root "frontend")
"VITE_API_BASE_URL=https://$APP_HOST" | Set-Content -Encoding ASCII ".env.production"
npm install; Check "npm install"
npm run build; Check "npm run build"

Write-Host "`n>> Deploying frontend to Static Web Apps" -ForegroundColor Cyan
$token = az staticwebapp secrets list -n $SWA -g $RG --query "properties.apiKey" -o tsv; Check "SWA token"
npx --yes @azure/static-web-apps-cli deploy .\dist --deployment-token $token --env production
Check "deploy frontend"
Pop-Location

Write-Host @"

==================== DONE ====================
Open the app : https://$SWA_HOST
API docs     : https://$APP_HOST/docs
Send readings: cd backend; python simulator.py --base-url https://$APP_HOST
Live logs    : az webapp log tail -g $RG -n $WEBAPP
==============================================
"@ -ForegroundColor Green
