# Deploy the Luck Bunny web app (lucky-desk.vercel.app) from GitHub main.
# Run DEPLOY_WEB.cmd. Steps: update this folder, download the live source,
# prepare a deploy folder (tools/update_web.py), confirm, deploy with Vercel,
# then check the published helper ZIP. Nothing is deployed without "Y".
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$project = 'lucky-desk'
$site = 'https://lucky-desk.vercel.app'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$work = Join-Path $env:TEMP "luckbunny-web-$stamp"
$live = Join-Path $work 'live'
$deploy = Join-Path $work 'deploy'

function Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }
function Need($name, $hint) {
  if (-not (Get-Command $name -ErrorAction SilentlyContinue)) { throw "$name 이(가) 없습니다. $hint" }
}

Need git 'Git for Windows를 설치하세요.'
Need node 'Node.js 22 이상을 설치하세요.'
Need python 'Python을 설치하세요.'
Need vercel.cmd 'npm i -g vercel 로 Vercel CLI를 설치하고 vercel.cmd login 하세요.'

Step '1/6 최신 코드 받기 (GitHub main)'
git -C $repo fetch origin main
if ($LASTEXITCODE) { throw 'git fetch 실패. 인터넷 연결을 확인하세요.' }
$branch = git -C $repo rev-parse --abbrev-ref HEAD
if ($branch -eq 'main') {
  git -C $repo merge --ff-only origin/main
  if ($LASTEXITCODE) { throw '이 폴더에 직접 고친 내용이 있어 main을 받을 수 없습니다. Claude에게 알려 주세요.' }
} else {
  Write-Host "현재 브랜치가 $branch 입니다. 배포는 origin/main 기준으로 합니다."
}

Step '2/6 현재 운영 중인 웹 원본 내려받기'
New-Item -ItemType Directory -Path $work | Out-Null
node (Join-Path $PSScriptRoot 'vercel-source.mjs') $project $live
if ($LASTEXITCODE) { throw '웹 원본을 내려받지 못했습니다. vercel.cmd login 상태를 확인하세요.' }

Step '3/6 바뀔 파일 확인'
python -X utf8 (Join-Path $PSScriptRoot 'update_web.py') $live $deploy --ref origin/main --check
if ($LASTEXITCODE) { throw '배포를 중단했습니다. 위 목록을 Claude에게 보여 주세요.' }

$answer = Read-Host "`n위 내용으로 $site 에 배포할까요? (Y/N)"
if ($answer -notin @('Y', 'y')) { Write-Host '배포하지 않았습니다.'; return }

Step '4/6 배포 폴더 만들기'
python -X utf8 (Join-Path $PSScriptRoot 'update_web.py') $live $deploy --ref origin/main
if ($LASTEXITCODE) { throw '배포 폴더를 만들지 못했습니다.' }

Step '5/6 Vercel 배포'
Push-Location $deploy
try {
  if (-not (Test-Path '.vercel\project.json')) {
    vercel.cmd link --yes --project $project
    if ($LASTEXITCODE) { throw "Vercel 프로젝트($project) 연결에 실패했습니다." }
  }
  vercel.cmd deploy --prod
  if ($LASTEXITCODE) { throw 'Vercel 배포에 실패했습니다. 위 오류를 Claude에게 보여 주세요.' }
} finally { Pop-Location }

Step '6/6 배포 확인'
$want = (git -C $repo show origin/main:naver_assist/manifest.json | ConvertFrom-Json).version
$zip = Join-Path $work 'check.zip'
Invoke-WebRequest "$site/luck-bunny-naver.zip" -OutFile $zip -UseBasicParsing
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead($zip)
try {
  $reader = New-Object System.IO.StreamReader(($archive.Entries | Where-Object Name -eq 'manifest.json').Open())
  $got = ($reader.ReadToEnd() | ConvertFrom-Json).version
  $reader.Close()
} finally { $archive.Dispose() }
if ($got -eq $want) { Write-Host "확장 프로그램 ZIP 버전 $got 확인" -ForegroundColor Green }
else { Write-Host "확장 프로그램 ZIP 버전이 $got 입니다 (기대 $want). 잠시 후 다시 확인하세요." -ForegroundColor Yellow }

Write-Host "`n배포 완료: $site"
Write-Host '새 DB 변경이 있으면 Supabase SQL 편집기에서 직접 실행하세요 (예: cloud_survey/survey-release/web_handoffs.sql).'
Write-Host "작업 폴더: $work (확인 후 지워도 됩니다)"
