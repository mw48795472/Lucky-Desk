# Prepare C:\temp\web-deploy from the downloaded Vercel source (C:\temp\web-src)
# with the new cloud worker files from GitHub main. Run:
#   powershell -ExecutionPolicy Bypass -File prepare-web.ps1
$ErrorActionPreference = 'Stop'
$src = 'C:\temp\web-src'
$dst = 'C:\temp\web-deploy'
$raw = 'https://raw.githubusercontent.com/mw48795472/Lucky-Desk/main/'
$files = @(
  @{ Path = 'pc_link_service.py'; Url = 'cloud_survey/survey-release/pc_link_service.py'
     Old = '4ac666fc867b45a0f3105d79eef7844ab0bd501e039a25f33e30aabd5dbf97e3'
     New = 'e698b236b56621d48b55dfa718af3091f95eb0bc3e65ced44183d1a2c8c022a6' },
  @{ Path = 'web\pc-links.js'; Url = 'cloud_survey/survey-release/web/pc-links.js'
     Old = '5ae237f0230a0e3e04dfd9fbbfd1618799c59617f4f51cc3207842b38bf39570'
     New = '98b3c99bace7fc333d3ea7e9114a61f8f7f2b773f114afbdcb3185856f84339c' }
)
function Sha($p) { (Get-FileHash $p -Algorithm SHA256).Hash.ToLower() }
if (-not (Test-Path "$src\api\cloud.py")) { throw "원본 폴더($src)를 찾을 수 없습니다." }
if (Test-Path $dst) { throw "$dst 폴더가 이미 있습니다. 지우거나 이름을 바꾼 뒤 다시 실행하세요." }
$warn = $false
foreach ($f in $files) {
  $h = Sha "$src\$($f.Path)"
  if ($h -eq $f.New) { "$($f.Path): 이미 새 버전" }
  elseif ($h -eq $f.Old) { "$($f.Path): 이전 버전 확인 (교체 대상)" }
  else { "$($f.Path): 예상과 다른 버전 $($h.Substring(0,12))"; $warn = $true }
}
Copy-Item $src $dst -Recurse
foreach ($f in $files) {
  Invoke-WebRequest ($raw + $f.Url) -OutFile "$dst\$($f.Path)" -UseBasicParsing
  if ((Sha "$dst\$($f.Path)") -ne $f.New) { throw "$($f.Path) 다운로드 확인 실패" }
}
'--- api\cloud.py: PC 요청 처리 부분 ---'
Select-String -Path "$src\api\cloud.py" -Pattern 'pc_link|op ?== ?.pc.|\bpc\b' -Context 3,3 | Out-String -Width 220
if ($warn) { '주의: 예상과 다른 버전이 있습니다. 배포하기 전에 Claude에게 위 내용을 알려주세요.' }
else { "준비 완료: $dst (배포 전에 위 내용을 Claude에게 보여주세요)" }
