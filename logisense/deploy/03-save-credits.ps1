<#
  LogiSense - save MSDN credits.
    .\deploy\03-save-credits.ps1 pause    -> App Service plan to F1 (free) when you are not demoing
    .\deploy\03-save-credits.ps1 resume   -> back to B1 before a demo
    .\deploy\03-save-credits.ps1 delete   -> delete EVERYTHING (whole resource group)
  Note: "az webapp stop" does NOT stop billing - the plan is what you pay for.
#>
param([Parameter(Mandatory)][ValidateSet("pause", "resume", "delete")][string]$Action)
. (Join-Path $PSScriptRoot "azure-outputs.ps1")
$Plan = "asp-logisense-$SUFFIX"

switch ($Action) {
    "pause"  { az appservice plan update -g $RG -n $Plan --sku F1 -o none; Write-Host "Plan is now F1 (free)." }
    "resume" { az appservice plan update -g $RG -n $Plan --sku B1 -o none; Write-Host "Plan is now B1." }
    "delete" {
        $c = Read-Host "Type the resource group name '$RG' to delete everything"
        if ($c -eq $RG) { az group delete -n $RG --yes --no-wait; Write-Host "Deleting $RG ..." } else { Write-Host "Cancelled." }
    }
}
