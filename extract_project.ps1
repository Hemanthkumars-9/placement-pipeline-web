$src = "placement_web_app_full.py"
if (-not (Test-Path $src)) {
    Write-Error "$src not found in current folder. Make sure you are in the folder containing placement_web_app_full.py"
    exit 1
}
$text = Get-Content $src -Raw -ErrorAction Stop

# Regex to capture blocks: --- FILE: filename.ext ---
$pattern = '(?ms)--- FILE: (.+?) ---\s*(.*?)(?=(?:\r?\n--- FILE: )|\z)'

$matches = [regex]::Matches($text, $pattern)
if ($matches.Count -eq 0) {
    Write-Error "No file blocks found in $src. File format unexpected."
    exit 1
}

foreach ($m in $matches) {
    $fname = $m.Groups[1].Value.Trim()
    $content = $m.Groups[2].Value.TrimEnd("`r","`n")  # trim trailing blanks/newlines

    # Ensure containing directory exists
    $dir = Split-Path $fname -Parent
    if ($dir -ne '') {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }

    # Write file with UTF8 encoding
    Set-Content -Path $fname -Value $content -Encoding UTF8
    Write-Host "WROTE -> $fname"
}

Write-Host ""
Write-Host "Extraction complete. Created $($matches.Count) files."
