# Luck Bunny 설문 초안과 응모 준비

웹과 Android 0.4.4에서 같은 계정으로 로그인한 뒤, 이벤트 목록에서 **네이버폼**, **구글폼** 또는 원하는 플랫폼을 고른다. 웹은 이벤트의 **AI 초안**, Android는 설문 링크가 있는 이벤트의 **설문 초안 열기** 아이콘을 누른다. 이벤트 상세의 **설문 답변 · AI 초안**에서도 들어갈 수 있다. 공지에 링크가 없으면 공개 설문 주소를 붙여 넣고 **문항 불러오기**를 누른다.

넓은 화면은 왼쪽에 초안, 오른쪽에 실제 설문을 표시한다. 좁은 화면에서는 초안과 설문 원본 탭을 전환한다. 원본에는 검증한 설문 주소만 전달한다. 로그인이나 외부 사이트 저장소 제한 때문에 원본이 보이지 않을 때에는 웹의 **문항 목록**을 확인하거나 원본을 새 탭 또는 브라우저에서 연다. 원본에서 직접 작성한 내용은 초안에 저장되지 않는다.

1. 서술형을 선택하고 참고할 공지와 내 의견을 확인한다. AI 사용은 선택 사항이다. 동의하면 해당 문항, 의견, 참고 내용이 Vercel AI Gateway를 거쳐 NVIDIA 모델에 전달된다. 제공업체가 입력을 보관할 수 있다. 개인정보 필터에는 한계가 있으므로 전송 전 확인한다.
2. 초안을 다듬고 답변 저장을 누른다. 다른 기기에서 같은 이벤트의 저장본을 다시 불러온다. 이벤트당 최대 12개, 12KB이며 의견과 참고 내용은 보관하지 않는다. 전체 삭제 후 저장하면 기존 내용이 지워진다. 동시에 수정했으면 내 답변을 복사해 두고 최신 저장본을 확인한다.
3. 응모 준비에서 답변을 확인한다. 구글폼은 최신 문항의 번호와 제목을 재확인한 일반 서술형만 미리 채울 수 있다. 이 링크를 열면 URL을 통해 Google로 전달되며 브라우저 기록에 남을 수 있다. 원본만 열 수도 있다. 네이버폼은 Android 0.4.1 이상 또는 PC용 [Chrome·Edge 도우미](../naver_assist/README.md)에서 사용할 수 있다. 검토 후 자동 입력을 누르면 공개 설문에서 제목과 유형이 일치하는 빈 서술형 칸만 채운다. 이미 입력된 값과 개인정보·동의 문항은 그대로 둔다. 다음 쪽으로 이동하면 해당 쪽의 문항을 확인한다. 일치하는 문항이 없으면 답변을 복사해 직접 입력할 수 있다.
4. 원본의 개인정보 입력, 필수 동의와 제출은 사용자가 직접 한다. 제출 확인 후 응모 상태를 변경한다. 링크 열기와 초안 저장은 응모 기록을 변경하지 않는다.

**한국어 초안 검사**는 웹과 Android 공용 서버, PC용 Ollama에서 같은 규칙을 쓴다. 사용자의 제안과 요청을 살려 쉬운 말로 작성한다. 외국어가 섞이거나 200자를 넘긴 경우 같은 문항과 의견으로 한 번만 다시 작성한다. 개인정보가 검출된 답변은 즉시 거절한다. 초안 생성에 실패해도 사용자가 작성한 답변을 덮어쓰지 않는다. 질문 원문과 직접 작성한 답변은 영어도 그대로 유지한다.


## 구독 인증 캡처

**구독 인증** 필터는 공지에서 구독, 팔로우, 화면 캡처와 사진 첨부 등의 단서를 찾는다. 실제 필수 여부는 원문을 확인한다. 목록의 **인증 캡처**나 이벤트 상세, 댓글 체크리스트, 설문 준비 화면의 **구독 인증 캡처**로 연다.

1. 채널 이름과 구독 상태가 보이는 창을 준비한다. 지원되는 브라우저에서는 **화면 캡처**를 누르고 창 또는 탭을 고른다. 첫 화면 한 장을 가져오면 공유가 종료된다. 운영체제에서 캡처한 이미지를 붙여 넣거나 **이미지 선택**으로 열어도 된다. PNG·JPG·WebP 파일은 15 MiB, 한 변 8,192픽셀, 총 2천만 화소까지 지원한다.
2. **자르기**로 남길 범위를, **가리기**로 계정명과 알림 등 감출 범위를 드래그한다. 방향키와 Enter로도 영역을 지정할 수 있다. 채널 이름과 구독 표시가 남았는지 확인한다.
3. **PNG 저장**으로 별도 파일을 만든다. 가림 영역은 불투명한 픽셀로 합쳐진다. 원본은 수정하지 않는다. **응모 양식 열기**로 주최사 원본을 열어 저장한 파일을 직접 첨부한다. 채널이나 양식 주소를 찾지 못한 경우 공지에서 직접 연다.

편집 중인 이미지는 현재 탭에서만 다룬다. 웹 서버와 AI로 전송하지 않으며 계정에 저장하지 않는다. 창을 닫으면 편집 내역이 사라진다. 캡처나 파일 저장으로 참여 체크 및 응모 상태를 변경하지 않는다. 관련 테이블, API 키, 추가 권한 설정은 필요하지 않다.

## 인스타그램·페이스북 댓글 응모

이벤트 목록에서 **댓글형**을 선택하고 해당 이벤트의 댓글 도우미를 연다. 목록에서 분류되지 않은 이벤트는 상세 화면에서 연다. 주최사 공지에 포함된 참여 안내를 확인하고 필요한 경우 원문을 복사해 보충한다. 개별 게시물 주소와 인증 폼 주소는 따로 관리한다. 로그인한 SNS 본문을 자동 수집하거나 계정 비밀번호를 요청하지 않는다.

1. 공지에 나온 팔로우·좋아요·공유·친구 태그·댓글과 별도 인증 조건을 검토한다. 자동 분류는 안내용이다. 필수 조건은 원문에서 확인한다.
2. **내 정보 → 댓글 설정**에서 본인 SNS 정보, 친구 아이디, 말투·관심사·이모지 사용을 선택한다. 친구 목록은 인스타그램용이며 최대 10명이다. 페이스북에서는 실제 친구를 직접 선택한다.
3. 주제와 의견을 확인한 후 동의하면 한국어 댓글 세 가지를 제안한다. 퀴즈 정답은 직접 확인해 작성한다. 생성 요청에는 게시물 주소, 공지 전문, 전화번호, 친구 목록을 포함하지 않는다. 직접 적은 주제와 의견, 선택한 관심사와 말투는 AI에 보낼 수 있으므로 민감한 내용을 제외한다.
4. 선택한 초안을 수정하고 필요한 태그를 붙인다. **저장**을 눌러 최종 편집한 댓글·게시물 링크·체크 상태를 다른 기기와 공유한다. 주소만 열거나 댓글을 복사해도 응모 완료로 기록되지 않는다. 원문에서 댓글을 직접 게시하고 추가 인증을 마친 후 이벤트의 응모 상태를 변경한다. 댓글을 지워도 SNS에 직접 게시한 내용에는 영향을 주지 않는다.

## 내 정보

회원가입할 때 이름과 국내 전화번호를 선택 입력할 수 있다. 기존 회원은 대시보드나 설문 작성 화면에서 **내 정보**를 열고 두 항목을 따로 등록하거나 수정한다. 기본 화면에서는 일부 글자를 가린다. **보기**로 확인하거나 **복사**를 눌러 원하는 칸에 직접 붙여 넣는다. 복사한 값은 기기 클립보드에 남을 수 있다. 각 항목을 비우고 저장하거나 **정보 지우기**로 두 값을 지울 수 있다.

연락처는 같은 계정으로 웹과 앱에서 내 정보를 열 때마다 불러온다. 로그인이나 복구 수단으로 사용하지 않는다. 외부 설문, 자동 입력, AI 초안, 이벤트 데이터에는 프로필을 전달하지 않는다. 가입 후 연락처 저장이 실패하면 다시 가입하지 않고 내 정보에서 등록한다.

## 관리자

소유자 계정만 관리자다. Android는 `data` 응답에 `"admin": true`가 있을 때만 계정 메뉴에 **관리자**를 보여준다. 서버는 `POST /api/cloud?op=admin` 요청마다 소유자인지 다시 확인하고, 아니면 403을 돌려준다. 모든 동작은 최신 `overview`를 돌려준다.

- `{"action":"overview"}`
- `{"action":"suspend","account":"april"}`, `{"action":"resume","account":"april"}`: 정지한 계정은 로그인과 이후 요청을 거절한다. 기록은 남긴다.
- `{"action":"delete","account":"april","confirm":"april"}`: `confirm`이 아이디와 같을 때만 일반 회원 삭제와 같은 방식으로 지운다.
- 소유자 계정은 정지하거나 삭제할 수 없다.

```json
{
  "members": [{"account": "april", "owner": false, "joined": "2026-12-01T00:00:00Z",
               "lastSeen": "2026-12-21T07:00:00Z", "events": 12, "entered": 5, "won": 1, "suspended": false}],
  "collector": {"lastRun": "…", "lastSuccess": "…", "added24h": 14, "events": 563,
                "sources": [{"source": "프리티켓", "state": "ok|error|skipped", "added": 9, "checked": "…", "reason": ""}],
                "failures": [{"reason": "blocked", "label": "접속 차단", "count": 6}],
                "ai": {"provider": "Workers AI", "requests24h": 21, "limit": 300, "errors24h": 0}}
}
```

회원의 이름, 전화번호, 이메일 원문, 댓글, 설문 답변과 비밀번호 정보는 응답에 넣지 않는다. 이메일 계정은 기존처럼 `em…` 식별자로만 보낸다.

## 계정 삭제

일반 회원은 Android **계정 설정 → 계정 삭제**에서 직접 삭제한다. 서버 명세는 [Google Play 등록 준비](../mobile/PLAY_RELEASE.md#서버-명세-계정-삭제)에 있다. 서버가 404를 돌려주면 앱은 [계정 삭제 안내](../docs/delete-account.html)를 연다.

## 서버 및 데이터베이스

- 계정 및 설문 서비스 설치 후 `survey-release/comment_workspace.sql`을 한 번 적용한다. `POST /api/cloud?op=comment`는 `load`, `save`, `analyze`, `draft`, `prefs`, `savePrefs`를 지원한다. 댓글과 설정 저장에는 마지막으로 읽은 수정 번호가 필요하다. AI 초안은 기존 설문 서비스의 회원별 사용량 한도를 공유한다. 자동 게시 기능은 없다.

- 회원별 카카오톡 알림은 `survey-release/member_alerts.sql`을 한 번 적용해야 동작한다. 관리자 알림(`lucky_private.talk`)이 먼저 설치되어 있어야 한다. 설정은 서버 전용 `LUCKY_TALK_KEY`로 암호화해 회원별로 나누고, 건수는 그 회원이 보는 이벤트와 응모 기록으로만 계산한다. 연결 해제나 계정 삭제 시 함께 지워진다. 적용 전에는 회원 화면에서 오류 안내가 나오고 관리자 알림은 그대로 동작한다. 메모리 DB 검사는 `PGLITE_ROOT=... python cloud_survey/test_member_alerts_sql.py`로 한다.

- 계정 서비스 설치 후 `survey-release/member_profiles.sql`을 한 번 적용한다. `lucky_private.member_profiles`는 회원별로 분리하고, 기존 소유자의 두 로그인 방식은 같은 정보를 사용한다. 일반 회원 계정 삭제 시 회원의 연락처도 삭제된다. 두 필드를 지워도 수정 번호는 유지한다.
- `POST /api/cloud?op=profile`은 기존 쿠키, 계정 헤더, 서버 증명을 검증한다. `{"action":"load"}`로 읽고 `{"action":"save","name":"봄토끼","phone":"01000000000","rev":0}`처럼 전체 값을 저장한다. 응답은 이름, 숫자만 있는 전화번호와 최신 수정 번호다. 충돌 응답(409)이 오면 최신 정보를 다시 읽는다. 회원가입 응답의 `registeredAccount`와 열린 계정이 일치할 때만 최초 정보를 등록한다.

- 운영 웹과 Android는 기존 계정 쿠키와 계정 헤더를 사용해 `POST /api/cloud?op=survey`를 호출한다. `load`, `read`, `draft`, `save`, `prepare`는 이벤트 ID를 받는다. 저장과 준비 요청은 마지막으로 읽은 `rev`가 필요하다.
- `survey-release/survey_drafts.sql`은 기존 Supabase 계정 서비스에 한 번 적용하는 마이그레이션이다. 비공개 테이블 두 개와 RPC 하나를 추가한다. 계정 세션이나 소유자 인증과 서버 증명을 검사한다. 회원 삭제 시 해당 회원의 저장본과 요청 제한 자료도 삭제한다. 소유자 계정 로그인 방식들은 같은 보관 공간을 쓴다.
- AI 요청은 계정별 분당 5회, 24시간에 30회까지다. Vercel 함수는 요청별 OIDC를 사용하고 로컬 실행에는 서버 전용 `VERCEL_OIDC_TOKEN` 또는 `AI_GATEWAY_API_KEY`가 필요하다. 입력·출력 단가가 0으로 확인될 때만 지정 모델을 호출한다.
- 이 저장소의 PC 버전과 운영 웹의 계정 서비스는 별도 빌드다. 기존 비공개 웹 원본을 보유한 환경에서 아래 명령으로 변경 파일과 설치용 확장 프로그램 ZIP을 생성한다. 기준 소스의 SHA-256이 달라지면 먼저 변경점을 검토해야 한다. 생성한 파일을 해당 원본의 별도 복사본에 덮어쓰고 `node build.mjs`를 실행한다. 인증 모듈은 빌드 시 준비되므로 원본 복사본마다 한 번만 빌드한다.

```sh
cd cloud_survey
python3 apply.py /path/to/unbuilt-web /path/to/new-overlay
PYTHONPATH=survey-release:.. python3 -B -m unittest -q test_survey_v1_forms test_survey_v1_service test_profile_service test_comment_service test_comment_analysis test_comment_ai test_event_analysis
PGLITE_ROOT=/path/to/npm-project python3 -B test_survey_v1_sql.py
PYTHONPATH=.. LUCK_BUNNY_WEB_SOURCE=/path/to/combined-web python3 -B test_survey_v1_web.py
PYTHONPATH=.. LUCK_BUNNY_WEB_SOURCE=/path/to/combined-web python3 -B test_profile_web.py
PYTHONPATH=.. LUCK_BUNNY_WEB_SOURCE=/path/to/combined-web python3 -B test_comment_web.py
python3 -B test_proof_web.py
```

SQL 테스트는 `@electric-sql/pglite`를 설치한 디렉터리를 사용한다. 웹 테스트에는 Playwright와 Chromium이 필요하다. 비공개 웹 빌드가 끝나면 해당 폴더에서 `PYTHONPATH=. python3 -B /path/to/cloud_survey/check_survey_wsgi.py`로 실제 라우팅과 모의 저장소 조합을 확인한다. 테스트는 외부 설문을 제출하지 않는다.

## Android 이벤트 분석

`survey_service.py`와 `event_analysis.py`를 함께 배포한 뒤 Android 0.5.1 이상을 사용합니다. `POST /api/cloud?op=survey`의 `analyzeEvent` 요청은 이벤트 ID, 검토한 공지와 일회성 동의만 받습니다. 세션·계정·이벤트 권한을 확인하고 기존 `draft` 한도를 예약합니다. 공지 내용과 결과를 DB에 쓰지 않으며 스키마 변경은 필요 없습니다.

서버는 무료 모델의 가격을 확인하고 공지의 실제 문구와 일치하는 항목만 반환합니다. 분석이 실패하거나 원문에서 확인할 수 없는 응답을 받으면 오류를 표시합니다. 외부 링크 열기나 PC 작업 예약은 AI가 실행할 수 없습니다.

## 0.5.2 개인 PC 연동

계정 및 설문 마이그레이션을 적용한 환경에서 `survey-release/pc_links.sql`을 한 번 적용하고 웹 오버레이를 배포합니다. 기존 소유자용 예약과 별개로 본인이 로그인한 PC만 사용합니다. 전용 작업의 서버 경로는 `POST /api/cloud?op=pc`입니다. 작업 결과는 `op=data` 조회에 같은 계정의 `pcLinks`와 검증된 이벤트의 `directUrl`로 합쳐집니다. 서버 점검 중에는 기본 목록을 유지합니다. 비밀키와 로그인 쿠키를 외부로 복사하지 마세요.

**공용 클라우드 작업기**: `survey-release/pc_cloud.sql`을 `pc_links.sql` 다음에 한 번 적용하고, Vercel 환경 변수 `LUCKY_CLOUD_WORKER_KEY`(32자 이상 무작위 값)를 추가한 뒤 오버레이를 다시 배포합니다. GitHub Actions의 **Luck Bunny cloud AI worker**가 같은 값을 `X-Lucky-Cloud-Key` 헤더로 보내 `op=pc`의 `cloud-claim`, `cloud-complete`를 호출합니다. 계정 로그인 없이 동작하고, 본인 PC가 연결된 계정의 작업은 가져가지 않습니다. 작업기가 20분 안에 응답한 적이 있으면 PC가 없는 계정도 `queue`할 수 있으며 목록에 `pcLinks.cloud=true`로 표시됩니다.

테스트는 위 서버 단위 검사 목록에 `test_pc_link_service`를 포함하고, `python3 -B test_pc_links_web.py`로 상태와 새로고침을 검사합니다. SQL 검사에는 계정 격리와 중복 요청, 작업 만료, 공지 변경과 연결 해제가 포함됩니다.

## 앱과 같은 웹 화면

`static/survey-platforms.js`와 `static/survey-platforms.css`가 웹 목록을 Android 앱과 비슷하게 바꾼다. 비공개 `app.js`와 `index.html`은 고치지 않는다. `SurveyPlatforms.filter()`가 불린 직후 그려진 목록에 플랫폼 아이콘, 당첨 인원, 저장한 이벤트의 도구 줄을 넣고, 대시보드에 **내 당첨률** 카드와 **발표가 지난 응모** 안내를 추가한다. 예상 확률은 상세와 당첨 분석에서만 보여 준다. 750px 이하에서는 메뉴가 화면 아래로 간다. 예전 화면으로 되돌리려면 두 파일만 이전 버전으로 배포한다.

## 앱에서 웹 자동 로그인 (web-handoff)

Android 앱의 **웹앱 열기** 버튼이 앱 계정으로 로그인된 웹을 엽니다. 아이디·비밀번호 계정(회원 세션)만 해당하며, 소유자 이메일 로그인과 서버 미설치 시에는 기존처럼 로그인 화면을 엽니다.

흐름
1. 앱 → `POST /api/cloud?op=web-handoff {"action":"issue"}` (기존 세션 쿠키 + `X-Lucky-Account`). 서버는 32바이트 무작위 코드를 만들고 **SHA-256 다이제스트만** 저장합니다. 유효 60초, 1회용, 계정당 동시 5개까지.
2. 앱이 외부 브라우저로 `https://lucky-desk.vercel.app/handoff#code=…`를 엽니다. 코드는 URL **조각(#)** 에 있어 서버 로그·Referer에 남지 않습니다.
3. `/handoff` 페이지가 주소에서 코드를 지운 뒤 `POST /api/cloud?op=web-handoff {"action":"redeem","code":"…"}`를 보냅니다. 서버가 코드를 사용 처리하고 브라우저에 새 로그인 세션을 만들면 `/`로 이동합니다.

서버 연결
- `survey-release/web_handoffs.sql`을 DB에 **한 번** 적용합니다. 적용 전에는 앱이 기존처럼 로그인 화면을 엽니다.
- `survey-release/handoff_login.py`가 요청을 처리합니다. 코드가 확인되면 비밀번호 로그인과 같은 `begin-login`, `login` RPC로 새 세션을 만들고 같은 속성(HttpOnly·Secure·SameSite)의 쿠키를 보냅니다. 코드 확인 요청은 로그인과 같은 접속자별 횟수 제한을 받습니다.
- 비공개 웹 원본에 필요한 수정은 `web-edits.json`에 있습니다. `prepare_auth.py`는 `op=web-handoff`를 연결하고, `build.mjs`는 `/handoff`와 `/web/handoff.js`를 내보내며, `vercel.json`은 `/handoff`에 `Cache-Control: no-store`를 붙입니다. `web/cloud.js`는 `/handoff`가 남긴 `sessionStorage.luckyHandoffAccount`를 지웁니다. 계정명은 로그인 쿠키로 불러온 `data` 응답에서 받습니다.

시험: `PYTHONPATH=survey-release:.. python -m unittest test_web_handoff test_handoff_login`
