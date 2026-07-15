param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$vendorBin = Join-Path $repoRoot "vendor\ffmpeg\bin"
$ffmpegExe = Join-Path $vendorBin "ffmpeg.exe"
$ffprobeExe = Join-Path $vendorBin "ffprobe.exe"

if ((Test-Path -LiteralPath $ffmpegExe) -and (Test-Path -LiteralPath $ffprobeExe) -and -not $Force) {
    Write-Host "ffmpeg is already staged in $vendorBin"
    exit 0
}

$url = "https://github.com/yt-dlp/FFmpeg-Builds/releases/latest/download/ffmpeg-master-latest-win64-gpl.zip"
$cacheDir = Join-Path $repoRoot ".build\ffmpeg"
$zipPath = Join-Path $cacheDir "ffmpeg-master-latest-win64-gpl.zip"
$extractDir = Join-Path $cacheDir "extract"

New-Item -ItemType Directory -Force -Path $vendorBin | Out-Null
New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null

Write-Host "Downloading ffmpeg from $url"
$curl = Get-Command "curl.exe" -ErrorAction SilentlyContinue
if ($curl) {
    & $curl.Source --location --fail --retry 3 --retry-delay 2 --ssl-no-revoke --output $zipPath $url
    if ($LASTEXITCODE -ne 0) {
        throw "curl.exe failed to download ffmpeg archive with exit code $LASTEXITCODE"
    }
} else {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri $url -OutFile $zipPath -UseBasicParsing
}

if (Test-Path -LiteralPath $extractDir) {
    Remove-Item -LiteralPath $extractDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $extractDir | Out-Null

Write-Host "Extracting ffmpeg archive"
Expand-Archive -LiteralPath $zipPath -DestinationPath $extractDir -Force

$downloadedFfmpeg = Get-ChildItem -LiteralPath $extractDir -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
$downloadedFfprobe = Get-ChildItem -LiteralPath $extractDir -Recurse -Filter "ffprobe.exe" | Select-Object -First 1

if (-not $downloadedFfmpeg -or -not $downloadedFfprobe) {
    throw "Archive did not contain ffmpeg.exe and ffprobe.exe"
}

Copy-Item -LiteralPath $downloadedFfmpeg.FullName -Destination $ffmpegExe -Force
Copy-Item -LiteralPath $downloadedFfprobe.FullName -Destination $ffprobeExe -Force

Write-Host "Staged:"
Write-Host "  $ffmpegExe"
Write-Host "  $ffprobeExe"
