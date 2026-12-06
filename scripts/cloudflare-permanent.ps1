param(
    [ValidateSet('Login', 'Deploy', 'Sync', 'Status')][string]$Action = 'Status'
)

# Permanent workers.dev gateway for Mental Skills Playground; Python & SQLite data stay on this computer.
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$runtime = Join-Path $projectRoot '.runtime'
$workerConfig = Join-Path $projectRoot 'infra/cloudflare-gateway/wrangler.jsonc'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null

# Reuse existing npm cache if available in chef_mind to avoid re-downloading wrangler
$chefNpmCache = 'C:\workspace\chef_mind\.runtime\npm-cache'
if (Test-Path -LiteralPath $chefNpmCache) {
    $env:npm_config_cache = $chefNpmCache
} else {
    $env:npm_config_cache = Join-Path $runtime 'npm-cache'
}
$env:NODE_USE_SYSTEM_CA = '1'
$env:npm_config_fetch_retries = '1'
$env:npm_config_fetch_timeout = '20000'
$env:WRANGLER_SEND_METRICS = 'false'

function Test-PermanentMsp([string]$url) {
    for ($i = 0; $i -lt 6; $i++) {
        & node -e "fetch(process.argv[1]+'/api/health',{signal:AbortSignal.timeout(8000)}).then(r=>r.json()).then(d=>{process.exitCode=(d.service==='mental-skills-playground'?0:1)}).catch(()=>{process.exitCode=1})" $url | Out-Null
        if ($LASTEXITCODE -eq 0) { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}

if ($Action -eq 'Login') {
    & npx.cmd --yes wrangler@4.152.0 login --device --browser=false --scopes account:read user:read workers_scripts:write
    if ($LASTEXITCODE -ne 0) { throw 'Cloudflare login did not complete.' }
    exit 0
}

if ($Action -eq 'Status') {
    & npx.cmd --yes wrangler@4.152.0 whoami
    if ($LASTEXITCODE -ne 0) { throw 'Cloudflare authentication is unavailable.' }
    $urlFile = Join-Path $runtime 'permanent-cloudflare-url.txt'
    if (Test-Path -LiteralPath $urlFile) {
        $url = (Get-Content -LiteralPath $urlFile -Raw).Trim()
        if (-not (Test-PermanentMsp $url)) {
            throw 'The permanent address is saved, but the local origin is unavailable. Run Sync.'
        }
        Write-Output $url
    }
    exit 0
}

$origin = & (Join-Path $PSScriptRoot 'cloudflare.ps1') -Action Start
$origin = ($origin | Select-Object -Last 1).ToString().Trim()
if ($origin -notmatch '^https://[a-z0-9-]+\.trycloudflare\.com$') {
    throw 'A healthy Mental Skills Playground tunnel origin was not returned.'
}

if ($Action -eq 'Deploy') {
    $prevErr = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $output = & npx.cmd --yes wrangler@4.152.0 deploy --config $workerConfig 2>&1
    $deployCode = $LASTEXITCODE
    $ErrorActionPreference = $prevErr
    $output | ForEach-Object { Write-Output $_.ToString() }
    if ($deployCode -ne 0) { throw 'The Worker deployment failed; check Cloudflare login.' }
    $match = [regex]::Match(($output -join "`n"), 'https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev')
    if (-not $match.Success) { throw 'Deployment returned no workers.dev address; inspect Wrangler output.' }
    $match.Value | Set-Content -LiteralPath (Join-Path $runtime 'permanent-cloudflare-url.txt') -Encoding ASCII
}

$urlPath = Join-Path $runtime 'permanent-cloudflare-url.txt'
if (-not (Test-Path -LiteralPath $urlPath)) {
    throw 'Deploy the permanent gateway before running Sync.'
}

$prevErr = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$origin | & npx.cmd --yes wrangler@4.152.0 secret put MSP_ORIGIN --config $workerConfig 2>&1 | ForEach-Object { Write-Output $_.ToString() }
$secretCode = $LASTEXITCODE
$ErrorActionPreference = $prevErr
if ($secretCode -ne 0) {
    throw 'Could not update the gateway MSP_ORIGIN secret.'
}

$url = (Get-Content -LiteralPath $urlPath -Raw).Trim()
if (-not (Test-PermanentMsp $url)) {
    throw 'The permanent gateway did not reach Mental Skills Playground.'
}
@('[InternetShortcut]', "URL=$url") | Set-Content -LiteralPath (Join-Path $runtime 'Mental-Skills-Permanent.url') -Encoding ASCII
Write-Output $url
