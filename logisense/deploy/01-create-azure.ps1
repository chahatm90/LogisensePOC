<#
  LogiSense - Step 1: create all Azure resources (low-cost / MSDN-friendly).

  Run from the project root (the folder that has backend\ and frontend\):
      az login
      az account set --subscription "<your MSDN subscription name or id>"
      powershell -ExecutionPolicy Bypass -File .\deploy\01-create-azure.ps1

  Safe to re-run: names are saved in deploy\azure-outputs.ps1 and reused.
  Everything goes into ONE resource group, so cleanup = delete that group.
#>
param(
    [string]$Location = "eastus2",          # gpt-5-mini GlobalStandard + SQL free offer + Static Web Apps all work here
    [string]$ResourceGroup = "rg-logisense-poc",
    [string]$AppServiceSku = "B1",          # ~13 USD/month. "F1" = free but slow, ok only for a quick test
    [string]$ChatModel = "gpt-5-mini",
    [string]$ChatModelVersion = "2025-08-07",
    [int]$ChatCapacityK = 10                 # 10K tokens/min is plenty for a demo
)

$ErrorActionPreference = "Stop"
$OutFile = Join-Path $PSScriptRoot "azure-outputs.ps1"

function Run([string]$what, [scriptblock]$cmd) {
    Write-Host "`n>> $what" -ForegroundColor Cyan
    $out = & $cmd
    if ($LASTEXITCODE -ne 0) { throw "FAILED: $what" }
    return $out
}

# ---------- names (reuse suffix on re-run) ----------
if (Test-Path $OutFile) { . $OutFile; $Suffix = $SUFFIX } else { $Suffix = Get-Random -Minimum 1000 -Maximum 9999 }
$Storage  = "stlogisense$Suffix"
$Foundry  = "ai-logisense-$Suffix"
$Language = "lang-logisense-$Suffix"
$Speech   = "speech-logisense-$Suffix"
$SqlSrv   = "sql-logisense-$Suffix"
$SqlDb    = "logisense"
$Plan     = "asp-logisense-$Suffix"
$WebApp   = "app-logisense-$Suffix"
$Swa      = "swa-logisense-$Suffix"

$me = Run "Who am I" { az ad signed-in-user show --query "{upn:userPrincipalName,id:id}" -o json } | ConvertFrom-Json
$sub = Run "Subscription" { az account show --query "{name:name,id:id}" -o json } | ConvertFrom-Json
Write-Host "Subscription: $($sub.name)   User: $($me.upn)   Suffix: $Suffix" -ForegroundColor Yellow

Run "Resource group" { az group create -n $ResourceGroup -l $Location -o none }

# ---------- Storage (evidence files) ----------
Run "Storage account" { az storage account create -n $Storage -g $ResourceGroup -l $Location --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 --allow-blob-public-access false -o none }
Run "Blob container 'evidence'" { az storage container-rm create --storage-account $Storage -g $ResourceGroup -n evidence -o none }
$StorageId = Run "Storage id" { az storage account show -n $Storage -g $ResourceGroup --query id -o tsv }

# ---------- Microsoft Foundry (AI Services) + gpt-5-mini ----------
Run "Foundry resource" { az cognitiveservices account create -n $Foundry -g $ResourceGroup -l $Location --kind AIServices --sku S0 --custom-domain $Foundry --yes -o none }
Run "Deploy $ChatModel" { az cognitiveservices account deployment create -g $ResourceGroup -n $Foundry --deployment-name $ChatModel --model-name $ChatModel --model-version $ChatModelVersion --model-format OpenAI --sku-name GlobalStandard --sku-capacity $ChatCapacityK -o none }
$FoundryId = Run "Foundry id" { az cognitiveservices account show -n $Foundry -g $ResourceGroup --query id -o tsv }

# ---------- Language + Speech: try FREE (F0) first, fall back to S0 ----------
function New-CogAccount($name, $kind) {
    Write-Host "`n>> $kind ($name) - trying free tier F0" -ForegroundColor Cyan
    az cognitiveservices account create -n $name -g $ResourceGroup -l $Location --kind $kind --sku F0 --custom-domain $name --yes -o none
    if ($LASTEXITCODE -ne 0) {
        Write-Host "   F0 not available (only one free per subscription). Using S0 (pay per use, cents for a demo)." -ForegroundColor Yellow
        az cognitiveservices account create -n $name -g $ResourceGroup -l $Location --kind $kind --sku S0 --custom-domain $name --yes -o none
        if ($LASTEXITCODE -ne 0) { throw "FAILED: $kind" }
    }
}
New-CogAccount $Language "TextAnalytics"
New-CogAccount $Speech "SpeechServices"
$LanguageId = Run "Language id" { az cognitiveservices account show -n $Language -g $ResourceGroup --query id -o tsv }
$SpeechKey  = Run "Speech key" { az cognitiveservices account keys list -n $Speech -g $ResourceGroup --query key1 -o tsv }

# ---------- Azure SQL (free offer, serverless, Entra-only login) ----------
Run "SQL server (Entra-only auth, you are admin)" {
    az sql server create -n $SqlSrv -g $ResourceGroup -l $Location --enable-ad-only-auth `
        --external-admin-principal-type User --external-admin-name $me.upn --external-admin-sid $me.id -o none }
Run "SQL database (FREE offer, auto-pause when free limit is used up)" {
    az sql db create -g $ResourceGroup -s $SqlSrv -n $SqlDb --edition GeneralPurpose --compute-model Serverless `
        --family Gen5 --capacity 1 --auto-pause-delay 60 --backup-storage-redundancy Local `
        --use-free-limit true --free-limit-exhaustion-behavior AutoPause -o none }
Run "SQL firewall: allow Azure services" { az sql server firewall-rule create -g $ResourceGroup -s $SqlSrv -n AllowAzureServices --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0 -o none }

# ---------- Static Web App (frontend, Free) ----------
Run "Static Web App (Free)" { az staticwebapp create -n $Swa -g $ResourceGroup -l $Location --sku Free -o none }
$SwaHost = Run "SWA hostname" { az staticwebapp show -n $Swa -g $ResourceGroup --query defaultHostname -o tsv }

# ---------- App Service (backend) ----------
Run "App Service plan ($AppServiceSku, Linux)" { az appservice plan create -n $Plan -g $ResourceGroup -l $Location --is-linux --sku $AppServiceSku -o none }
Run "Web app (Python 3.11)" { az webapp create -n $WebApp -g $ResourceGroup -p $Plan --runtime "PYTHON:3.11" -o none }
Run "Startup command" { az webapp config set -n $WebApp -g $ResourceGroup --startup-file "gunicorn -w 2 -k uvicorn.workers.UvicornWorker --timeout 600 app.main:app" -o none }
$PrincipalId = Run "Managed Identity" { az webapp identity assign -n $WebApp -g $ResourceGroup --query principalId -o tsv }
$AppHost = Run "Web app hostname" { az webapp show -n $WebApp -g $ResourceGroup --query defaultHostName -o tsv }

Run "App settings" {
    az webapp config appsettings set -n $WebApp -g $ResourceGroup -o none --settings `
        SCM_DO_BUILD_DURING_DEPLOYMENT=true `
        AI_MODE=azure STORAGE_MODE=azure `
        AZURE_SQL_SERVER="$SqlSrv.database.windows.net" AZURE_SQL_DATABASE=$SqlDb `
        AZURE_OPENAI_ENDPOINT="https://$Foundry.openai.azure.com/" CHAT_DEPLOYMENT=$ChatModel `
        LANGUAGE_ENDPOINT="https://$Language.cognitiveservices.azure.com/" `
        SPEECH_KEY=$SpeechKey SPEECH_REGION=$Location `
        BLOB_ACCOUNT_URL="https://$Storage.blob.core.windows.net" BLOB_CONTAINER=evidence `
        CORS_ORIGINS="https://$SwaHost" }
Run "App logs to filesystem" { az webapp log config -n $WebApp -g $ResourceGroup --docker-container-logging filesystem -o none }

# ---------- Managed Identity permissions (no keys in code) ----------
function Grant($role, $scope) {
    Write-Host "`n>> Role '$role'" -ForegroundColor Cyan
    az role assignment create --assignee-object-id $PrincipalId --assignee-principal-type ServicePrincipal --role $role --scope $scope -o none
    if ($LASTEXITCODE -ne 0) { Write-Host "   (already exists or failed - check in portal: Access control (IAM))" -ForegroundColor Yellow }
}
Grant "Storage Blob Data Contributor" $StorageId
Grant "Cognitive Services OpenAI User" $FoundryId
Grant "Cognitive Services User" $LanguageId

# ---------- save names for step 2 ----------
@"
`$SUFFIX = $Suffix
`$RG = "$ResourceGroup"
`$WEBAPP = "$WebApp"
`$APP_HOST = "$AppHost"
`$SWA = "$Swa"
`$SWA_HOST = "$SwaHost"
`$SQL_SERVER = "$SqlSrv"
`$SQL_DB = "$SqlDb"
"@ | Set-Content -Encoding UTF8 $OutFile

Write-Host @"

==================== DONE: resources created ====================
Backend : https://$AppHost
Frontend: https://$SwaHost

ONE MANUAL STEP (gives the web app's Managed Identity access to the database):
 1. Portal > SQL databases > $SqlDb > Query editor (preview)
 2. Sign in with 'Microsoft Entra authentication' (if asked, click 'Allowlist IP ...')
 3. Run this:

CREATE USER [$WebApp] FROM EXTERNAL PROVIDER;
ALTER ROLE db_datareader ADD MEMBER [$WebApp];
ALTER ROLE db_datawriter ADD MEMBER [$WebApp];
ALTER ROLE db_ddladmin  ADD MEMBER [$WebApp];

Then run:  powershell -ExecutionPolicy Bypass -File .\deploy\02-deploy-code.ps1
=================================================================
"@ -ForegroundColor Green
