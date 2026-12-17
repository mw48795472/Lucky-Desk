# Luck Bunny 설문 초안과 응모 준비

웹과 Android 0.4.0 이상에서 같은 계정으로 로그인한 뒤 이벤트 상세에서 **설문 답변 · AI 초안**을 연다. 공개 구글폼·네이버폼 주소를 불러오거나 질문을 직접 적을 수 있다. 로그인과 본인 인증이 필요한 설문은 원본에서 확인한다.

1. 서술형을 선택하고 참고할 공지와 내 의견을 확인한다. AI 사용은 선택 사항이다. 동의하면 해당 문항, 의견, 참고 내용이 Vercel AI Gateway를 거쳐 NVIDIA 모델에 전달된다. 제공업체가 입력을 보관할 수 있다. 개인정보 필터에는 한계가 있으므로 전송 전 확인한다.
2. 초안을 다듬고 답변 저장을 누른다. 다른 기기에서 같은 이벤트의 저장본을 다시 불러온다. 이벤트당 최대 12개, 12KB이며 의견과 참고 내용은 보관하지 않는다. 전체 삭제 후 저장하면 기존 내용이 지워진다. 동시에 수정했으면 내 답변을 복사해 두고 최신 저장본을 확인한다.
3. 응모 준비에서 답변을 확인한다. 구글폼은 최신 문항의 번호와 제목을 재확인한 일반 서술형만 미리 채울 수 있다. 이 링크를 열면 URL을 통해 Google로 전달되며 브라우저 기록에 남을 수 있다. 원본만 열 수도 있다. 네이버폼은 Android 0.4.1 이상 또는 PC용 [Chrome·Edge 도우미](../naver_assist/README.md)에서 사용할 수 있다. 검토 후 자동 입력을 누르면 공개 설문에서 제목과 유형이 일치하는 빈 서술형 칸만 채운다. 이미 입력된 값과 개인정보·동의 문항은 그대로 둔다. 다음 쪽으로 이동하면 해당 쪽의 문항을 확인한다. 일치하는 문항이 없으면 답변을 복사해 직접 입력할 수 있다.
4. 원본의 개인정보 입력, 필수 동의와 제출은 사용자가 직접 한다. 제출 확인 후 응모 상태를 변경한다. 링크 열기와 초안 저장은 응모 기록을 변경하지 않는다.

## 서버 및 데이터베이스

- 운영 웹과 Android는 기존 계정 쿠키와 계정 헤더를 사용해 `POST /api/cloud?op=survey`를 호출한다. `load`, `read`, `draft`, `save`, `prepare`는 이벤트 ID를 받는다. 저장과 준비 요청은 마지막으로 읽은 `rev`가 필요하다.
- `survey-release/survey_drafts.sql`은 기존 Supabase 계정 서비스에 한 번 적용하는 마이그레이션이다. 비공개 테이블 두 개와 RPC 하나를 추가한다. 계정 세션이나 소유자 인증과 서버 증명을 검사한다. 회원 삭제 시 해당 회원의 저장본과 요청 제한 자료도 삭제한다. 소유자 계정 로그인 방식들은 같은 보관 공간을 쓴다.
- AI 요청은 계정별 분당 5회, 24시간에 30회까지다. Vercel 함수는 요청별 OIDC를 사용하고 로컬 실행에는 서버 전용 `VERCEL_OIDC_TOKEN` 또는 `AI_GATEWAY_API_KEY`가 필요하다. 입력·출력 단가가 0으로 확인될 때만 지정 모델을 호출한다.
- 이 저장소의 PC 버전과 운영 웹의 계정 서비스는 별도 빌드다. 기존 비공개 웹 원본을 보유한 환경에서 아래 명령으로 변경 파일과 설치용 확장 프로그램 ZIP을 생성한다. 기준 소스의 SHA-256이 달라지면 먼저 변경점을 검토해야 한다. 생성한 파일을 해당 원본의 별도 복사본에 덮어쓰고 `node build.mjs`를 실행한다. 인증 모듈은 빌드 시 준비되므로 원본 복사본마다 한 번만 빌드한다.

```sh
cd cloud_survey
python3 apply.py /path/to/unbuilt-web /path/to/new-overlay
PYTHONPATH=survey-release python3 -B -m unittest -q test_survey_v1_forms test_survey_v1_service
PGLITE_ROOT=/path/to/npm-project python3 -B test_survey_v1_sql.py
PYTHONPATH=.. LUCK_BUNNY_WEB_SOURCE=/path/to/combined-web python3 -B test_survey_v1_web.py
```

SQL 테스트는 `@electric-sql/pglite`를 설치한 디렉터리를 사용한다. 웹 테스트에는 Playwright와 Chromium이 필요하다. 비공개 웹 빌드가 끝나면 해당 폴더에서 `PYTHONPATH=. python3 -B /path/to/cloud_survey/check_survey_wsgi.py`로 실제 라우팅과 모의 저장소 조합을 확인한다. 테스트는 외부 설문을 제출하지 않는다.
