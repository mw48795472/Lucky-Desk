# Prepare C:\temp\web-deploy from the downloaded Vercel source (C:\temp\web-src)
# with the new cloud worker files from GitHub main. Run:
#   powershell -ExecutionPolicy Bypass -File prepare-web.ps1
$ErrorActionPreference = 'Stop'
$src = 'C:\temp\web-src'
$dst = 'C:\temp\web-deploy'
$raw = 'https://raw.githubusercontent.com/mw48795472/Lucky-Desk/'
$files = @(
  @{ Path = 'pc_link_service.py'; Url = 'main/cloud_survey/survey-release/pc_link_service.py'
     Old = '4ac666fc867b45a0f3105d79eef7844ab0bd501e039a25f33e30aabd5dbf97e3'
     New = 'e698b236b56621d48b55dfa718af3091f95eb0bc3e65ced44183d1a2c8c022a6' },
  # The deployed helper plus only the cloud label (3 lines).
  @{ Path = 'web\pc-links.js'; Url = 'claude/practical-volta-y3cwbf/tools/web/pc-links.js'
     Old = 'b67b5201068d313b004872e6b7e0d4db76f87a1d8ef324914d77d8e2a9d9c6ea'
     New = '820f2d7e07ce92d89b202eb4fca68798e0827a3cfdc2c9cbf7b8ed622f50167d' }
)
function Sha($p) { (Get-FileHash $p -Algorithm SHA256).Hash.ToLower() }
if (-not (Test-Path "$src\api\cloud.py")) { throw "원본 폴더($src)를 찾을 수 없습니다." }
if (Test-Path $dst) { Remove-Item $dst -Recurse -Force }  # Always rebuilt from the untouched download.
$warn = $false
foreach ($f in $files) {
  $h = Sha "$src\$($f.Path)"
  if ($h -eq $f.New) { "$($f.Path): 이미 새 버전" }
  elseif ($h -eq $f.Old) { "$($f.Path): 이전 버전 확인 (교체 대상)" }
  else { "$($f.Path): 예상과 다른 버전 $($h.Substring(0,12))"; $warn = $true }
}
if ($warn) { throw '예상과 다른 버전이 있어 중단합니다. 이 화면을 Claude에게 보여주세요.' }
Copy-Item $src $dst -Recurse
foreach ($f in $files) {
  Invoke-WebRequest ($raw + $f.Url) -OutFile "$dst\$($f.Path)" -UseBasicParsing
  if ((Sha "$dst\$($f.Path)") -ne $f.New) { throw "$($f.Path) 다운로드 확인 실패" }
}
if (-not (Select-String -Path "$dst\prepare_auth.py" -SimpleMatch 'from pc_link_service import handle' -Quiet)) {
  throw 'prepare_auth.py에서 PC 요청 연결을 찾지 못했습니다. Claude에게 알려주세요.'
}
"준비 완료: $dst"
