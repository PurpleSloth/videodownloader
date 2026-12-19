$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$targetDir = Join-Path $projectRoot "vendor\tauri-bin"
$downloadDir = Join-Path $projectRoot ".build\tauri-downloads"

New-Item -ItemType Directory -Force $targetDir, $downloadDir | Out-Null

function Download-File {
    param(
        [Parameter(Mandatory = $true)]
        [string] $Url,
        [Parameter(Mandatory = $true)]
        [string] $Destination
    )

    if (Test-Path -LiteralPath $Destination) {
        return
    }

    Write-Host "Downloading $Url"
    & curl.exe --ssl-no-revoke -L --fail --show-error $Url -o $Destination
    if ($LASTEXITCODE -ne 0) {
        throw "Download failed: $Url"
    }
}

$ytDlpPath = Join-Path $targetDir "yt-dlp.exe"
Download-File `
    -Url "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe" `
    -Destination $ytDlpPath

Write-Host "Checking yt-dlp updates"
& $ytDlpPath --update
if ($LASTEXITCODE -ne 0) {
    throw "yt-dlp update check failed"
}
Write-Host "Bundled yt-dlp version: $(& $ytDlpPath --version)"

$denoArchive = Join-Path $downloadDir "deno-x86_64-pc-windows-msvc.zip"
Download-File `
    -Url "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip" `
    -Destination $denoArchive

$denoPath = Join-Path $targetDir "deno.exe"
if (-not (Test-Path -LiteralPath $denoPath)) {
    Expand-Archive -LiteralPath $denoArchive -DestinationPath $targetDir -Force
}

if (-not (Test-Path -LiteralPath (Join-Path $projectRoot "vendor\ffmpeg\bin\ffmpeg.exe"))) {
    & (Join-Path $PSScriptRoot "download_ffmpeg.ps1")
}

Write-Host "Tauri runtime dependencies are ready."
