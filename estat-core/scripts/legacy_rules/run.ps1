# Eski logic_*.js -> rules/<forma>/<yil>.json: o'girish, birlashtirish, dry-run, differensial test.
#
#   $env:ESTAT_USER='...'; $env:ESTAT_PASSWORD='...'
#   .\run.ps1 -Form 602 -Year 2025 -FormId 12 -VersionId 12 -Skip '0,2,3' -Keep 'form_602_2,form_602_3'
#   .\run.ps1 ... -Import          # testlardan keyin repodagi faylni yangilab, bazaga yuklash
#
# Talablar: python 3.10+ (esprima - requirements.txt, .venv avtomatik), node, ishlab turgan estat_app konteyneri.
param(
    [Parameter(Mandatory)] [string]$Form,
    [Parameter(Mandatory)] [int]$Year,
    [Parameter(Mandatory)] [int]$FormId,
    [Parameter(Mandatory)] [int]$VersionId,
    [string]$LegacyRoot = 'C:\Users\a.toshtonov\PycharmProjects\stat_backend\static\js',
    [string]$Skip = '',
    [string]$Keep = '',
    [int]$Cases = 30,
    [switch]$Import
)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$core = (Resolve-Path "$here\..\..").Path
$work = Join-Path $here ".work\$Form-$Year"
New-Item -ItemType Directory -Force $work | Out-Null
$legacy = Join-Path $LegacyRoot "$Form\$Year"
$repoRules = Join-Path $core "app\rules\$Form\$Year.json"
$py = Join-Path $here '.venv\Scripts\python.exe'

function Run([string]$what, [string]$exe, [string[]]$argv) {
    & $exe @argv
    if ($LASTEXITCODE -ne 0) { throw "$what xato bilan tugadi (kod $LASTEXITCODE)" }
}

# --- muhit
if (-not (Test-Path $py)) { Run 'venv' 'python' @('-m', 'venv', (Join-Path $here '.venv')) }
& $py -c 'import esprima' 2>$null
if ($LASTEXITCODE -ne 0) {
    # mavjud bo'lmagan CA fayliga ko'rsatgan o'zgaruvchilar pip'ni buzadi
    foreach ($v in 'REQUESTS_CA_BUNDLE', 'SSL_CERT_FILE', 'CURL_CA_BUNDLE', 'PIP_CERT') {
        $p = [Environment]::GetEnvironmentVariable($v)
        if ($p -and -not (Test-Path $p)) { Remove-Item "Env:$v" }
    }
    Run 'pip install' $py @('-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r', (Join-Path $here 'requirements.txt'))
}

Write-Host "1) bo'limlar tuzilishi (T3)"
Run 'dump_version' $py @("$here\dump_version.py", $FormId, $VersionId, "$work\version.json")

Write-Host "2) o'girish"
$a = @("$here\convert.py", $legacy, "$work\version.json", "$work\out.json", "$work\report.txt")
if ($Skip) { $a += @('--skip', $Skip) }
Run 'convert' $py $a

Write-Host "3) birlashtirish"
$base = if (Test-Path $repoRules) { $repoRules } else { '-' }
$a = @("$here\merge.py", $base, "$work\out.json", "$work\merged.json")
if ($Keep) { $a += @('--keep', $Keep) }
Run 'merge' $py $a

Write-Host "4) dry-run"
Run 'docker cp' 'docker' @('cp', "$work\merged.json", 'estat_app:/tmp/merged_rules.json')
Run 'dry-run' 'docker' @('exec', '-w', '/app', 'estat_app', 'python', 'cli.py', 'import-rules', '--file', '/tmp/merged_rules.json', '--dry-run')

Write-Host "5) differensial test (eski JS va engine)"
$env:PYTHONPATH = Join-Path $core 'app'
$h = "$here\harness.py"; $out = "$work\out.json"; $ver = "$work\version.json"
Run 'gen' $py @($h, 'gen', $out, $ver, "$work\cases.json", '--n', $Cases)
Run 'legacy' 'node' @("$here\legacy_runner.js", "$work\cases.json", "$work\legacy.jsonl")
Run 'cmp' $py @($h, 'cmp', $out, "$work\cases.json", "$work\legacy.jsonl", "$work\diff_check.txt")
Run 'never' $py @("$here\never.py", "$work\diff_check.json", "$work\never.json")
Run 'gen never' $py @($h, 'gen', $out, $ver, "$work\cases_never.json", '--n', '400', '--seed', '7', '--wide', '--rules', "$work\never.json")
Run 'legacy never' 'node' @("$here\legacy_runner.js", "$work\cases_never.json", "$work\legacy_never.jsonl")
Run 'cmp never' $py @($h, 'cmp', $out, "$work\cases_never.json", "$work\legacy_never.jsonl", "$work\diff_never.txt")
Run 'gen calc' $py @($h, 'gen', $out, $ver, "$work\cases_calc.json", '--n', '40', '--calc')
Run 'legacy calc' 'node' @("$here\legacy_runner.js", "$work\cases_calc.json", "$work\legacy_calc.jsonl")
Run 'cmp calc' $py @($h, 'cmp', $out, "$work\cases_calc.json", "$work\legacy_calc.jsonl", "$work\diff_calc.txt")
Run 'classify' $py @("$here\classify.py", $out, "$work\diff_check.json") | Select-Object -First 2
Run 'dupes' $py @("$here\dupes.py", $out)
Run 'empty sources' $py @("$here\empty_sources.py", $out, "$work\cases.json", "$work\empty_sources.txt")

if ($Import) {
    Write-Host "6) repodagi faylni yangilash va yuklash"
    Copy-Item "$work\merged.json" $repoRules -Force
    Run 'docker cp' 'docker' @('cp', $repoRules, "estat_app:/app/rules/$Form/$Year.json")
    Run 'import' 'docker' @('exec', '-w', '/app', 'estat_app', 'python', 'cli.py', 'import-rules', '--file', "rules/$Form/$Year.json")
}
Write-Host "Natijalar: $work"
