# Daily local run: new postings -> their descriptions -> match against profile.toml.
# Result: data\matches.txt   Log: data\daily.log
# Register it with scripts\install-task.ps1

Set-Location (Split-Path $PSScriptRoot -Parent)
$env:PYTHONIOENCODING = "utf-8"
$log = "data\daily.log"

# cmd does the redirection: Windows PowerShell 5.1 would turn Python's
# log lines on stderr into error records.
function Invoke-JobScraper([string]$arguments) {
    cmd /c ".venv\Scripts\python.exe -m jobscraper $arguments >> $log 2>&1"
}

cmd /c "echo ===== %DATE% %TIME% ===== >> $log"
Invoke-JobScraper "scrape"
Invoke-JobScraper "details --limit 150"
Invoke-JobScraper "match --min 50 --out data\matches.txt"
