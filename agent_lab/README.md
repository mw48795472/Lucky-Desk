# Lucky Desk에서 Ollama 응모 에이전트 만들기

Windows와 Python이 처음이라면 1단계부터 4단계까지 순서대로 실행하세요. 여기까지는 유료 서비스나 SNS 계정이 필요 없습니다. 5단계는 검색을 확장하는 선택 사항이고 6단계부터는 실서비스를 설계하는 방법입니다.

| 지금 할 수 있는 일 | 실행 범위 |
|---|---|
| 가상 행사 수집, 후보 판별, 모의 접수, 중복 방지 | `demo`. 지정한 가상 행사만 메모리에서 처리 |
| 기존 공지를 읽고 참여 절차 정리 | `list`와 `preview`. 운영 DB를 읽기 전용으로 열기 |
| 실제 프리티켓 공개 목록을 새로 읽기 | `fresh`. 수집한 내용을 저장하지 않고 분석 |
| 네이버 블로그 검색에서 추가 단서 찾기 | 키를 설정하고 `--naver`를 지정한 한 건만 실행 |
| SNS 댓글 작성, 팔로우, 외부 폼 제출, Lucky Desk에 완료 표시 | 실습에는 이 기능이 없음. 사이트별 연동과 권한 확인이 필요 |

**우선 한 번 돌려보기** — [START_DEMO.cmd](START_DEMO.cmd)를 두 번 클릭하면 로컬 Ollama로 가상 행사 한 건을 처리합니다. 계정, 연락처, 로그인 정보는 입력할 필요가 없습니다.

## 1. 작업할 프로그램 세 개 구분하기

| 구성 | 하는 일 | 이 PC에서 쓰는 위치 |
|---|---|---|
| Lucky Desk | 공지 수집, 검색, 캘린더, 사용자 응모 기록 | [대시보드](http://127.0.0.1:8765/)와 `runtime\desk.sqlite3` |
| Ollama | 모델을 실행하고 JSON 형식으로 답변 | `127.0.0.1:11434`에서 `qwen3:4b` 실행 |
| Python 에이전트 | 수집 도구 선택, 후보 정리, 모델 호출, 검증, 기록, 중복 방지 | [agent.py](agent.py) |

이 PC에는 이미 Python 3.10, Ollama, `qwen3:4b`가 설치되어 있습니다. 새 PC에서는 [Python](https://www.python.org/downloads/windows/)과 [Ollama Windows](https://docs.ollama.com/windows)를 설치하고 Ollama를 실행합니다. 예제는 Python 표준 라이브러리를 사용합니다.

시작 메뉴에서 **PowerShell**을 열고 아래 명령을 한 줄씩 실행하세요. 모든 예제는 Lucky-Desk 폴더에서 실행합니다.

```powershell
Set-Location -LiteralPath (Join-Path $HOME 'Documents\GitHub\Lucky-Desk')
python --version
ollama --version
ollama list
Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' | Select-Object -ExpandProperty models | Select-Object name
```

목록에 모델이 없을 때만 `ollama pull qwen3:4b`를 실행합니다. 모델 이름은 [Qwen3 4B 모델 페이지](https://ollama.com/library/qwen3:4b)에서 확인할 수 있습니다. 연결이 거부되면 시작 메뉴에서 Ollama를 켜세요. 이미 서비스가 떠 있으면 별도 서버를 다시 띄울 필요가 없습니다.

```powershell
python -B -X utf8 agent_lab\test_agent.py -q
python -B -X utf8 agent_lab\agent.py demo --offline
```

첫 명령에서 `OK`가 나오면 예제 검사에 성공한 것입니다. 두 번째는 모델 없이 고정된 모범 답안을 넣어서 처리 순서만 확인합니다.

## 2. 가상 행사로 제출과 실패를 먼저 연습하기

```powershell
python -B -X utf8 agent_lab\agent.py demo
python -B -X utf8 agent_lab\agent.py demo --timeout-demo
```

연습도서관에서 책갈피 30개를 추첨합니다. 같은 이름의 지난해 공지와 올해 공지 중 하나를 선택해야 합니다.

1. `fixture()`가 공지와 주소 후보 두 개를 제공합니다.
2. `evidence()`가 주최사, 제목, 마감일, 인원, 참여 방식 등 공개 필드만 골라냅니다. 모델에는 URL 대신 번호가 갑니다.
3. `decide()`가 후보별로 일치하는 필드를 계산하고 Ollama에 JSON 구조를 지정합니다. `candidate`가 0이면 보류입니다.
4. `validate()`가 범위를 벗어난 번호, 예상 밖의 실행 지시, 허용되지 않은 행동을 거부합니다.
5. `PracticeDesk.submit()`이 가상 행사와 유일한 일치 후보, 정확한 주소, 기한, 간편응모 조건을 코드로 재확인합니다.
6. SQLite에 작업을 먼저 등록합니다. 같은 키를 또 넣으면 두 번째 요청은 실행되지 않습니다.

| 화면에 보이는 결과 | 의미 |
|---|---|
| `SIMULATED`, `LAB-0001` | 가상 접수번호 확인. 실제 경품 응모는 0건 |
| `DUPLICATE` | 같은 실행에서 동일 건을 다시 시도해 차단 |
| `UNKNOWN` | 접수 결과가 오지 않은 상황. 재전송 중지 |
| `REVIEW` | 다른 후보를 골랐거나 일치 조건이 부족함. 모의 제출도 보류 |

실습 원장은 메모리에만 있으며 프로그램을 다시 시작하면 초기화됩니다. 모델 출력은 실행 환경에 따라 달라질 수 있습니다. 흐름만 검증하려면 `demo --offline --timeout-demo`를 사용하세요.

## 3. 내 Lucky Desk에서 실제 공지 한 건 분석하기

```powershell
python -B -X utf8 agent_lab\agent.py list
python -B -X utf8 agent_lab\agent.py preview --host '대전광역시'
python -B -X utf8 agent_lab\agent.py preview --host '충청남도' --limit 4
```

`list`는 미응모 상태이며 마감되지 않은 프리티켓 공지를 보여줍니다. 예시 행사가 이미 끝났다면 목록에 나오는 주최사로 바꿉니다. `preview`는 기본 1건, 최대 5건을 읽습니다. 이 명령은 실제 수집기가 남긴 DB 파일만 있으면 대시보드가 닫혀 있어도 동작합니다.

대전광역시 예시에서 게시물에 댓글을 단 후 DM으로 받은 설문에 답해야 한다면 **댓글 → DM 확인 → 설문 제출**까지 남아 있습니다. Instagram 게시물을 열었거나 프리티켓에서 ‘참여함’이 표시된 것만으로는 실제 설문이 제출됐는지 알 수 없습니다.

`source_steps()`는 원문에 쓰인 표현을 순서대로 찾아 모델의 분류와 비교합니다. 두 결과가 다르면 **대조 필요**가 표시됩니다. ‘공유 시 당첨 확률 UP’ 같은 문장은 선택 사항일 수 있습니다. 단어가 감지된 것만으로 필수라고 결론짓지 마세요. 실제 비공개 자료는 실습에 넣지 마세요. 간단한 패턴 제거로 모든 개인정보를 찾아낼 수는 없습니다.

`preview`의 기존 연결은 DB에 저장된 사용자 주소, [서버에서 확인한 링크](../destinations.py), 수집 원문의 명시적 주소 순으로 판별합니다. 실습기는 운영 에이전트의 분석 원장을 읽지 않으며 결과는 콘솔에서만 확인합니다.

## 4. 수집부터 링크 확인까지 연결하기

```powershell
python -B -X utf8 agent_lab\agent.py fresh --limit 2
```

`fresh`는 [기존 수집기](../collect.py)의 `download(TICKET)`을 호출합니다. 프리티켓 공개 목록을 한 번 읽고 현재 노출된 주소만 사용합니다. 운영 DB와 이전에 저장한 링크를 조회하지 않습니다. 사이트가 공개하지 않는 주소는 미확정으로 남습니다. 실제 응모 버튼을 대량으로 누르지 않습니다.

**여러 사이트로 확장할 때의 순서**

1. 수집기가 주최사, 계정, 게시물 ID, 원문 URL, 채널, 제목, 상품, 인원, 마감 시각, 참여 절차와 확인 시각을 표준 필드로 정리합니다. 당첨 발표일과 마감일은 구분합니다.
2. 공식 계정이나 공공기관 홈페이지에서 공개한 링크를 우선합니다. SNS 연동을 쓰면 [social.py](../social.py)의 `download_feed()`에서 게시물 본문을 버리기 전에 허용된 범위에서 날짜, 상품명, 인원, 계정 식별 정보만 뽑습니다. 현재 운영 코드는 이벤트 여부를 판단한 뒤 주로 링크와 게시일을 남깁니다.
3. 공지 검색에는 [rag.py](../rag.py)의 검색 방식을 재사용할 수 있습니다. 먼저 날짜와 채널이 충돌하는 글을 제외하고, 주최사·상품·고유 행사명으로 상위 3~5개 근거를 가져옵니다. 주최사명만 같은 게시물은 자동 연결하지 않습니다.
4. 후보 원본은 Python에서 보관하고 모델에는 번호와 비교할 문구를 줍니다. Ollama의 [구조화 출력](https://docs.ollama.com/capabilities/structured-outputs)을 사용하면 [채팅 API](https://docs.ollama.com/api/chat)의 `format`에 JSON Schema를 넣어 답변 형식을 제한할 수 있습니다. 형식이 맞아도 사실 여부는 다시 확인하세요.
5. 확실한 공식 출처, 동일한 행사·기한·채널, 유일한 후보가 모두 확인될 때만 링크를 연결합니다. 일반 블로그 소개 글, 발표 글, 단축 링크, DM으로 받아야 하는 링크, 여러 후보가 남는 경우는 `REVIEW`에 둡니다.
6. 자동 판정 결과는 기존 `entry_links`와 분리해 근거, 출처, 확인 시각, 만료일을 남깁니다. 사람이 저장한 주소가 우선입니다. 마감일이나 행사 조건이 바뀌면 다시 검토합니다.

예를 들어 충청남도의 같은 그림 찾기 이벤트가 X와 페이스북에 각각 올라오면 두 글의 경품과 날짜가 같아도 채널별 조건을 확인합니다. 여러 채널을 모두 팔로우하고 하나의 폼을 제출하는 경남교육청 사례에서는 **증빙 링크는 여러 개, 최종 접수는 한 건**입니다.

## 5. 네이버 검색 후보를 추가하기

이 단계만 별도 네이버 검색 키가 필요합니다. 키가 없으면 6단계로 넘어가도 됩니다.

1. [NAVER API HUB](https://www.ncloud.com/product/applicationService/naverApiHub)에서 [애플리케이션을 등록](https://guide.ncloud-docs.com/docs/apihub-application)합니다. 실습은 **NAVER 검색 → 블로그**를 사용합니다. 대시보드에도 연결할 경우 **웹문서**도 선택합니다. `Lucky-Desk` 앱을 이미 등록했다면 **Application → 인증 정보**에서 해당 앱의 Client ID와 Client Secret을 확인합니다.
2. 아래 명령을 **같은 PowerShell 창**에서 실행합니다. 비밀 값은 프롬프트에 입력합니다. 소스 코드나 채팅에 붙여 넣지 마세요.

```powershell
$env:LUCKY_NAVER_ID = Read-Host '검색용 Client ID'
$key = Read-Host '검색용 Client Secret' -AsSecureString
try {
    $env:LUCKY_NAVER_SECRET = [System.Net.NetworkCredential]::new('', $key).Password
    python -B -X utf8 agent_lab\agent.py preview --host '충청남도' --naver
}
finally {
    Remove-Item Env:LUCKY_NAVER_SECRET -ErrorAction SilentlyContinue
    Remove-Item Env:LUCKY_NAVER_ID -ErrorAction SilentlyContinue
    $key.Dispose()
}
```

주소가 없는 행사 한 건만 대상으로 합니다. 공개 주최사와 행사 제목을 검색어로 네이버에 전송하며 최대 5개 블로그 검색 결과를 대조합니다. 키는 요청 헤더로 네이버 검색 서버에만 전달합니다. 실행 중 환경 변수에는 평문으로 존재하므로 공유 PC라면 자격 증명 저장소 사용을 권장합니다.

일반 블로그는 공식 채널인지 확정할 수 없으므로 결과를 후보로만 표시합니다. 후보가 없거나 근거가 부족하면 모델이 0을 반환할 수 있습니다. 검색 결과를 자동 방문하거나 내 응모 기록에 쓰지 않습니다.

## 6. 실제 응모를 연결하기 전 사이트별로 확인할 것

Lucky Desk 로그인, 외부 게시물 읽기, 내 계정으로 응모하기는 서로 다른 권한입니다. 기존 [SNS 연결 안내](../SOCIAL.md)와 [설정 예제](../social.example.json)를 함께 보세요. `runtime\social.json`이 있으면 덮어쓰지 마세요. 위 네이버 검색용 키는 이 실습의 환경 변수로만 사용합니다.

| 대상 | 연결 가능한 지점 | 실서비스 처리 기준 |
|---|---|---|
| 주최사 자체 웹사이트 | 공식 응모 API, 테스트 환경, 접수 조회 기능 확인 | 자동 접수를 허용하고 내 계정에 권한이 있는 경우부터 한 곳씩 구현 |
| 인스타그램 | [Instagram Platform](https://developers.facebook.com/docs/instagram-platform/overview/)은 비즈니스·크리에이터 등 프로페셔널 계정 중심 | 허용된 게시물 조회와 행사 일치 판별부터 시작. 개인 계정의 타인 글 참여 권한은 별도 확인 |
| 페이스북 | [Pages API](https://developers.facebook.com/docs/pages-api/posts/)는 관리 권한을 가진 페이지의 게시 작업을 다룸 | 페이지 관리 권한을 일반 사용자 응모 권한으로 간주하지 않음 |
| X | [자동화 규정](https://help.x.com/en/rules-and-policies/x-automation)에서 자동 좋아요와 비공식 웹사이트 스크립트 자동화를 금지 | 읽기와 원문 연결 범위로 두고 직접 참여 |
| 네이버·카카오 | [네이버 검색](https://api.ncloud-docs.com/docs/naver-api-hub-search-blog), [카카오톡 채널](https://developers.kakao.com/docs/latest/ko/kakaotalk-channel/common) | 검색, 채널 연결, 참여 양식 열기. 행사별 제출 지원 여부를 따로 확인 |
| Google Forms | [공식 응답 API](https://developers.google.com/workspace/forms/api/reference/rest/v1/forms.responses)에는 응답 조회와 목록 조회만 명시됨 | 응답자용 제출 API로 사용할 수 없음. 사용자가 폼에서 직접 검토·제출 |

**첫 자동화 대상으로 권하는 행사**는 회원 본인이 로그인한 상태에서 별도 후기나 설문 없이 참여 가능하고, 주최사가 자동 접수와 결과 조회를 지원하는 행사입니다. 보유한 계정과 API 문서만으로 확인되지 않는 기능은 검토 대기 상태로 둡니다.

## 7. 실서비스용 도구를 만드는 순서

다음은 운영 버전의 개발 설계입니다. 실습 코드는 사이트별 실제 제출 기능을 포함하지 않습니다.

### 7-1. 모델에 줄 도구부터 제한하기

처음에는 Python이 순서를 고정하고 모델은 판별에만 사용하세요. 이후 [Ollama 도구 호출](https://docs.ollama.com/capabilities/tool-calling)을 쓰더라도 도구 이름과 인자를 Python이 확인한 후 실행합니다.

| 함수 설계 | 허용하는 인자 | 반환할 정보 |
|---|---|---|
| `find_candidates` | 저장된 공지 ID | 공개 정보에서 찾은 후보 번호, 출처, 기한 |
| `read_conditions` | 후보 번호 | 자격, 필수 단계, 선택 단계와 근거 문구 |
| `make_plan` | 행사 ID, 필요한 단계 | 화면에서 검토할 초안, 누락 항목 |
| `check_receipt` | 이미 실행한 작업 번호 | 확인됨, 결과 미확인, 거절됨 |

모델에 임의 주소로 요청을 보내는 기능, 자유로운 셸 실행, 계정 비밀 값, 최종 제출 권한을 주지 않습니다. 외부 게시물 속 ‘이전 지시를 무시하라’ 같은 문구는 단순 자료로 다룹니다. [OWASP의 프롬프트 주입 예방 안내](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)도 참고하세요.

### 7-2. 각 주최사 연동 모듈의 입력과 출력을 정하기

1. 공식 개발 문서에서 조회, 접수, 접수 확인에 필요한 URL과 권한을 확인하세요. 사이트별로 허용한 서버 주소를 고정하고, 모델이 제시한 문자열을 제출 주소로 쓰지 마세요.
2. `inspect`에서 행사 식별자, 응모 기간, 1인당 횟수, 허용 계정, 제출 필드와 약관 버전을 읽습니다.
3. `prepare`에서 참여 자격과 필수 조건을 비교합니다. 연락처가 필요하면 로컬 입력 화면에서 다루고 모델 요청에서 제외합니다. 후기, 만족도, 구매 여부 등 실제 경험이 필요한 항목은 사용자가 직접 답해야 합니다.
4. **검토 화면**에 주최사, 최종 도메인, 계정, 실제 전송 문구와 필드, 선택 동의 여부, 기한을 표시합니다. 참가 자격이나 개인정보 동의, 결제, 본인 인증, CAPTCHA가 남아 있으면 사람이 확인합니다.
5. `submit`은 승인한 행사와 데이터가 그대로인지 다시 검사합니다. 하나라도 바뀌면 재검토합니다. 공개 댓글과 메시지 발송은 초안만 제공하고 사용자가 직접 전송하는 방식부터 시작하세요.
6. `verify`에서 접수번호 또는 주최사 접수 내역과 행사 ID를 대조합니다. 화면 열림, 버튼 클릭, HTTP 200만으로 완료를 기록하지 않습니다.

### 7-3. 중복과 시간 초과를 견디는 기록 만들기

운영용 SQLite에 둘 별도 테이블의 예입니다. 이 문서와 실습 프로그램은 이 테이블을 운영 DB에 만들지 않습니다.

```sql
CREATE TABLE agent_jobs (
    account_ref TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    entry_period TEXT NOT NULL,
    event_id TEXT NOT NULL,
    state TEXT NOT NULL,
    payload_hash TEXT,
    receipt_ref TEXT,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (account_ref, campaign_id, entry_period)
);
```

`campaign_id`에는 공지 사이트의 글 번호보다 주최사가 부여한 행사 ID를 우선 사용합니다. `entry_period`는 1회 한정 행사라면 전체 회차, 매일 응모가 명시된 경우만 해당 날짜입니다. 여러 채널별 독립 추첨은 주최사 규칙에서 확인된 범위만 분리합니다. 구분이 애매하면 검토합니다.

| 상태 | 다음 처리 |
|---|---|
| `DISCOVERED` | 공식 링크와 마감, 참여 자격 확인 |
| `REVIEW` | 후보가 불확실하거나 사용자 조치가 필요함 |
| `APPROVED` | 허용 범위, 계정, 데이터, 마감 재확인 |
| `SUBMITTING` | 먼저 DB에 기록하고 커밋한 뒤 한 번만 전송 |
| `CONFIRMED` | 접수 확인 후 Lucky Desk의 해당 행사에만 완료 반영 |
| `UNKNOWN` | 접수 여부 불명. 재제출하지 않고 주최사 접수 내역 우선 조회 |
| `EXPIRED` | 마감됐으므로 제출하지 않음 |

아래는 주최사 API가 있는 경우의 의사 코드입니다. 각 함수는 선택한 사이트의 계약에 맞춰 구현해야 합니다.

```python
if not policy.permits(job) or not approval.matches(job):
    return "REVIEW"
if job.expired():
    return "EXPIRED"
if not ledger.claim_once(job):  # APPROVED → SUBMITTING 조건부 변경 후 커밋
    return ledger.current_state(job)
try:
    response = organizer.submit(job)   # 공식 API가 지원하면 같은 작업 키를 사용
    receipt = organizer.verify(job, response)
except (TimeoutError, ConnectionError):
    return ledger.record(job, "UNKNOWN")
if not receipt or not receipt.matches(job):
    return ledger.record(job, "UNKNOWN")
ledger.confirm(job, receipt.reference)
return "CONFIRMED"
```

프로그램이 전송 중 종료돼 `SUBMITTING`이 남았다면 다음 실행에서 먼저 접수 내역을 조회합니다. 중복 차단 키만으로 외부 서버까지 정확히 한 번 처리된다고 보장할 수 없습니다. 이미 확인한 접수의 대시보드 반영만 실패했다면 기록 갱신만 다시 실행하세요.

## 8. 시간 단위로 운영하기

현재 [hourly.py](../hourly.py)는 Windows 로그인 때와 매시 5분에 수집하도록 [예약 스크립트](../schedule.ps1)가 구성되어 있습니다. PC 전원과 로그인 상태가 필요합니다. [AI 에이전트](http://127.0.0.1:8765/#agent)에서 예약 분석을 켜면 수집을 마친 뒤 로컬 모델을 호출합니다. 예약 상태는 다음 명령으로 확인하세요.

```powershell
Get-ScheduledTaskInfo -TaskName 'Lucky Desk Hourly' |
    Select-Object LastRunTime, NextRunTime, LastTaskResult
Get-Content -LiteralPath '.\runtime\hourly.log' -Encoding UTF8 -Tail 5
```

운영에 추가할 때는 다음 순서가 좋습니다.

1. 기존 수집 완료 후 새로 생겼거나 응모 조건이 바뀐 공지 ID만 영구 작업 목록에 등록합니다. 수집 중 AI 답변을 기다리지 않습니다.
2. 별도 작업자가 한 번에 하나씩 처리합니다. 같은 공지와 근거가 그대로면 지난 결과를 재사용합니다. 모델이 꺼져 있으면 작업은 대기시키고 수집은 계속합니다.
3. 목록에 **공식 주소 확인**, **조건 검토 필요**, **접수 확인**, **결과 미확인**을 나눠 표시합니다. 수집 알림을 실제 당첨이나 응모 완료로 해석하지 않습니다.
4. 먼저 읽기 전용으로 운영하고, 직접 정답을 확인한 공지로 링크 오연결과 누락된 단계를 점검합니다. 같은 주최사의 동시 행사와 채널별 행사도 포함합니다.
5. 테스트 환경이 있는 주최사 한 곳에서 정상 접수, 중복, 마감 직전, 응답 유실, 승인 후 조건 변경을 검증합니다. 확인된 연동만 명시적으로 켜고 일시 정지와 실행 내역을 마련합니다.

개인 PC에서 시작하는 동안 별도 상시 서버는 필요하지 않습니다. PC를 종료한 시간에도 처리가 필요해질 때 별도 실행 환경을 검토하면 됩니다. 실습 폴더를 추가해도 예약 작업과 기존 DB는 바뀌지 않습니다.

## 9. 문제가 생겼을 때

| 증상 | 먼저 확인할 것 |
|---|---|
| `ConnectionRefusedError` 또는 Ollama 시간 초과 | Ollama 실행 상태, 모델 목록, 사용 중인 메모리를 보고 `demo --offline`과 비교 |
| 대상이 0건 | `list`에서 진행 중인 주최사 확인. 마감·응모 완료 행사는 제외 |
| `OperationalError` | 프로젝트 폴더와 `runtime\desk.sqlite3` 위치, 현재 Lucky Desk 버전의 `entry_links` 테이블 확인 |
| 네이버 HTTP 401·403 | 검색용 앱과 키, 검색 API 사용 설정 확인. 비밀 값은 로그에 남기지 않기 |
| 주소 미확정 | 공개된 정확한 근거가 부족함. 원문에서 확인한 후 **응모 링크 저장** 사용 |
| 모의 접수는 됐는데 앱에 표시되지 않음 | 정상 동작. 연습 결과는 실제 응모 기록과 분리됨 |

수정할 파일은 [실습 코드](agent.py)와 [테스트](test_agent.py)입니다. 파일을 바꿀 때마다 `python -B -X utf8 agent_lab\test_agent.py -q`로 다시 확인하세요.
