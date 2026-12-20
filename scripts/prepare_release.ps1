param([Parameter(Mandatory)][string]$Tag)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$config = Get-Content -Raw (Join-Path $root 'src-tauri/tauri.conf.json') | ConvertFrom-Json
$version = $config.version
if ($Tag -cne "v$version") { throw "Expected tag v$version" }
$setup = Join-Path $root "src-tauri/target/release/bundle/nsis/$($config.productName)_${version}_x64-setup.exe"
& node (Join-Path $root 'node_modules/@tauri-apps/cli/tauri.js') signer sign --app-version $version $setup
if ($LASTEXITCODE -ne 0) { throw 'Signing failed' }
$signature = (Get-Content -Raw -LiteralPath "$setup.sig").Trim()
if (!$signature -or (Get-Item -LiteralPath $setup).VersionInfo.ProductVersion -ne $version) {
    throw 'Missing signature or unexpected installer version'
}
$release = Join-Path $root 'release'
New-Item -ItemType Directory -Force -Path $release | Out-Null
$file = 'VideoDownloader-Tauri-Setup.exe'
Copy-Item -LiteralPath $setup -Destination (Join-Path $release $file) -Force
@{
    version = $version
    platforms = @{
        'windows-x86_64' = @{
            signature = $signature
            url = "https://github.com/PurpleSloth/videodownloader/releases/download/$Tag/$file"
        }
    }
} | ConvertTo-Json -Depth 4 | Set-Content -Encoding ascii -LiteralPath (Join-Path $release 'latest.json')
