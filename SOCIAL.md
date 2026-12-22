# Luck Bunny에서 SNS 사용하기

## 공개 게시물 저장과 응모

1. START.cmd로 서버를 켜고 http://127.0.0.1:8765/#sns 를 엽니다.
2. 인스타그램, 페이스북, X, 네이버, 카카오톡 채널에서 복사한 게시물 주소를 붙여 넣습니다.
   응모 방법을 추가하면 첫 줄을 제목으로 쓰고 본문에서 참여 방식을 추정합니다.
   카카오톡 대화에서 받은 다른 사이트 주소는 대시보드의 ‘이벤트 추가’로 등록하세요.
3. ‘내용 확인’을 누르고 마감일과 주최사 등을 보완한 뒤 저장합니다.
   포털 비밀번호, 인증용 주소, 개인 대화와 개인 정보는 넣지 마세요.
4. 응모하기 창에서 원문을 열고 체크리스트를 이용합니다. 평소 해당 SNS에 로그인한
   Chrome 또는 Edge 프로필에서 Luck Bunny도 열어야 로그인 상태를 이어 쓸 수 있습니다.
   내장 브라우저는 별도 프로필입니다. 계정 선택, 팔로우, 댓글, 제출은 직접 합니다.
   체크 상태는 이 브라우저에만 남습니다. 응모 기록은 ‘기록 저장’으로 별도 반영하세요.

## Chrome과 Edge의 저장 버튼

1. Chrome 주소창에 chrome://extensions 또는 Edge 주소창에 edge://extensions 를 입력합니다.
2. 개발자 모드를 켜고 ‘압축해제된 확장 프로그램을 로드합니다’를 누릅니다.
3. 설치 폴더 안의 extension 폴더를 선택합니다. manifest.json이 보이는 폴더입니다.
4. ‘Luck Bunny에 저장’을 도구 모음에 고정합니다. 이 PC의 8765번 서버가 실행 중이어야 합니다.
   로그인 보호를 켰다면 같은 브라우저에서 먼저 Luck Bunny에 로그인하세요.
5. 공개 게시물에서 버튼을 누르면 주소와 탭 제목을 직접 등록하고 상세 창을 엽니다.
   선택한 문장을 포함하려면 텍스트를 드래그하고 우클릭 메뉴로 저장합니다.
   공개 글 일부만 직접 선택하세요. 글 등록과 실제 응모는 별개입니다.
6. SNS 저장 기능은 클릭한 탭 정보와 직접 선택한 글만 사용합니다.
   주소창에는 일회용 번호만 나타납니다. 임시 자료는 브라우저 세션에서만 처리합니다.

## 프리티켓 공식 페이지로 이동

확인된 **바로가기**에는 확장 프로그램이나 API 키가 필요 없습니다. 연결 주소가 없는 공지에서
중간 버튼을 한 번 덜 누르려면 위 확장 프로그램 1.1.0 이상을 사용하세요. 이미 설치했다면
확장 관리 화면에서 새로고침하고 프리티켓 상세 페이지 접근 권한을 확인한 뒤 대시보드를 새로고침합니다.

1. Chrome 또는 Edge에서 http://127.0.0.1:8765/ 를 열고 행사 제목을 누릅니다.
2. **공식 페이지로 이동**을 누르면 프리티켓 원문이 새 탭에서 열립니다. 요청한 탭에서 주소와
   마감 시각이 일치할 때 원문의 ‘공식 페이지에서 참여’ 버튼을 한 번 실행합니다.
   프리티켓은 참여함으로 표시할 수 있습니다. 원문만 보려면 **원문 보기**를 누르세요.
3. 30초가 지나거나 탭이 비활성 상태이거나 버튼을 확실히 구분할 수 없으면 원문에 머뭅니다.
   이 경우 원문에서 직접 이동하세요. 내장 브라우저는 Chrome·Edge 확장 프로그램을 사용하지 않습니다.

확장 프로그램은 실제 응모나 결과 확인을 수행하지 않습니다. 수집 중에 참여 버튼을 누르거나
SNS 탭의 이동 내역을 추적하지 않습니다. 프리티켓 원문 주소와 이동 요청은 해당 탭에만 연결됩니다.
   설치를 해제하려면 확장 관리 페이지에서 이 확장 프로그램을 삭제하세요.

## 관심 키워드와 예약 수집

‘SNS 연결 → 관심 키워드’에 계정명, 주최사, 경품을 쉼표로 구분해 입력합니다.
기존 수집처를 포함한 공지에서 한 단어라도 일치하면 알림함에 ‘관심’ 표시가 붙습니다.
관심 키워드 화면에서 진행 중인 공지를 모아 볼 수 있습니다. 키워드는 내 PC에 저장됩니다.
추가한 단어로 네이버 검색을 열 수도 있습니다. 공식 검색 결과를 자동 저장하지 않습니다.

## SNS 발굴과 추천 계정

‘SNS 연결 → SNS 발굴’에서 확인합니다.

- **검색으로 찾은 SNS 이벤트**: `runtime/naver.json`에 네이버 검색 API 키가 있으면(AI 링크 찾기와 같은 키) 수집할 때마다
  ‘인스타그램 이벤트 기대평’ 같은 검색어 4개로 웹문서·블로그 검색을 실행합니다. 결과 중 인스타그램·페이스북의 **공개 게시물 주소**만
  수집처 ‘SNS 발굴’로 알림함에 넣습니다. 인스타그램·페이스북 사이트에는 접속하지 않으며, 검색 결과의 제목·요약과 주소만 저장합니다.
  당첨자 발표·종료 문구가 있거나 요약에 적힌 마감일이 지난 게시물은 제외합니다. 검색에 색인되기까지 며칠 늦을 수 있습니다.
- **추천 계정**: 지금까지 수집한 공지에 링크되거나 ‘인스타그램 @계정’으로 적힌 브랜드 계정을 자주 나온 순으로 보여 줍니다.
  **관심 키워드 추가**를 누르면 계정명이 관심 키워드에 들어갑니다. 아래 API 설정에 사용 중인 인스타그램 계정이 있으면
  **API로 구독**으로 같은 토큰을 써서 그 계정의 새 게시물을 예약 수집에 추가합니다(최대 10개). 페이스북 페이지는 숫자 ID가 필요해
  관심 키워드로만 추가할 수 있습니다.

댓글, 팔로우, 응모는 원문에서 직접 합니다.

## API 설정 파일

아래 기능은 기본적으로 꺼져 있습니다. 브라우저 확장과 직접 등록에는 키가 필요 없습니다.

1. 프로젝트 폴더 안의 social.example.json을 runtime/social.json으로 복사합니다.
   이미 설정 파일이 있다면 기존 파일을 편집하세요. 키를 예제 파일에 넣지 마세요.
2. 메모장 등으로 runtime/social.json에서 사용할 항목만 채우고 enabled를 true로 바꿉니다.
   토큰과 비밀 키는 암호화되지 않은 로컬 파일에 남습니다. Windows 폴더 권한을 본인으로
   제한하고 채팅, 원격 저장소, 공유 폴더에 올리지 마세요. runtime은 Git에서 제외됩니다.
3. STOP.cmd와 START.cmd 순서로 다시 실행합니다. ‘SNS 연결 → 연동 설정’에서 확인하세요.
   예약 작업은 실행마다 설정을 다시 읽습니다. 설정을 중단하려면 enabled를 false로 돌리고
   서버를 다시 시작합니다. 필요한 경우 공급자 콘솔에서 토큰도 폐기합니다.

## Luck Bunny 로그인 보호 (선택 사항)

이 PC의 127.0.0.1 전용입니다. 공개 배포용 HTTPS·세션 구성은 별도로 필요합니다.
login에 아래 공급자 중 하나를 지정하고, 해당 앱 콘솔에서 콜백 주소를 정확히 등록하세요.
콘솔이 로컬 HTTP 주소를 허용할 때만 사용하세요. 임의로 외부 포트를 열지 마세요.

- 네이버 → provider는 naver, client_id는 Client ID, client_secret은 Client Secret
  콜백 http://127.0.0.1:8765/oauth/callback/naver
  https://developers.naver.com/apps/#/register
  https://developers.naver.com/docs/login/api/api.md
- 카카오 → provider는 kakao, client_id는 REST API 키, client_secret은 카카오 로그인용 클라이언트 시크릿
  카카오 로그인 사용 설정을 켜고 리다이렉트 URI를 등록합니다.
  콜백 http://127.0.0.1:8765/oauth/callback/kakao
  https://developers.kakao.com/console/app
  https://developers.kakao.com/docs/ko/kakaologin/rest-api
- Facebook → provider는 facebook, client_id는 앱 ID, client_secret은 앱 시크릿
  Facebook 로그인 제품과 유효한 OAuth 리디렉션 URI를 설정합니다.
  콜백 http://127.0.0.1:8765/oauth/callback/facebook
  https://developers.facebook.com/apps/
  https://developers.facebook.com/documentation/facebook-login/guides/advanced/manual-flow
- X → provider는 x, 사용자 인증을 켠 OAuth 2.0 웹 앱의 Client ID와 Client Secret을 사용합니다.
  tweet.read와 users.read를 요청합니다. 프로필 조회 비용이 발생할 수 있습니다.
  콜백 http://127.0.0.1:8765/oauth/callback/x
  https://console.x.com/
  https://docs.x.com/fundamentals/authentication/oauth-2-0/user-access-token

최초에는 owner_id를 빈 문자열로 두고 enabled만 true로 바꿔 재시작합니다.
본인 계정으로 로그인하면 설정할 앱 전용 ID만 화면에 나타나고 데이터는 잠겨 있습니다.
이 ID를 따옴표 안에 넣어 owner_id로 저장한 뒤 다시 시작하고 같은 계정으로 로그인하세요.
공급자를 바꾸면 owner_id도 비운 뒤 다시 등록합니다. 세션은 8시간 또는 서버 종료 시 만료됩니다.
설정의 ‘Luck Bunny 로그아웃’은 SNS 사이트 자체의 로그인 상태를 바꾸지 않습니다.
인스타그램 개인 계정을 Luck Bunny 로그인 수단으로 쓰는 기능은 제공하지 않습니다.

## SNS 본문을 확인하는 추가 예약 수집 (선택 사항)

지원 대상을 feeds 배열에 계정당 하나씩 등록합니다. 최대 10개이며 웹 새로고침은
인증 API를 호출하지 않습니다. 켜 둔 계정은 Windows 예약 수집 때만 조회합니다.
처음에는 직전 게시물 최대 10개를 확인하고 이후에도 최근 10개만 확인합니다.
응모·이벤트·경품·추첨·증정·giveaway 문구로 후보를 고릅니다. 저장 항목은 출처, 게시물 식별자,
날짜와 링크 중심입니다. 본문·사진은 저장하지 않습니다. 마감일은 미정이므로 원문을 확인하세요.
게시물이 많거나 이미지에만 공지가 있으면 누락될 수 있습니다. 오류 시 기존 기록을 유지합니다.

- Instagram → provider는 instagram. Facebook 로그인 연동이 가능한 Instagram 프로페셔널
  계정과 연결된 Facebook 페이지가 필요합니다. ig_user_id에는 본인 IG 숫자 ID,
  account에는 대상 프로페셔널 계정 사용자 이름(@ 제외), token에는 Business Discovery
  권한을 받은 사용자 액세스 토큰을 넣습니다. 일반 개인 계정이나 비공개 피드는 지원하지 않습니다.
  https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery
- Facebook → provider는 facebook. account에는 페이지 숫자 ID를 넣고 token에는 페이지
  게시물 읽기 권한이 있는 액세스 토큰을 넣습니다. 다른 페이지는 Page Public Content Access
  승인 등 추가 요건을 확인하세요. 개인 친구 피드를 일괄로 가져오지 않습니다.
  https://developers.facebook.com/docs/graph-api/reference/page/feed/
- X → provider는 x. account는 대상의 숫자 사용자 ID, token은 읽기용 앱 Bearer Token입니다.
  매시간 조회 비용이 발생할 수 있어 enabled와 allow_paid를 둘 다 true로 지정해야 합니다.
  https://docs.x.com/x-api/getting-started/pricing
- 네이버 → 현재는 공개 링크 저장과 검색 바로가기를 제공합니다. 검색 API 결과의 독립 표시와
  보관 제약 때문에 검색 결과를 DB에 누적하지 않습니다.
  https://developers.naver.com/products/intro/faq/faq.md
- 카카오톡 → 공개 채널·공유 링크를 직접 등록하세요. 개인 채팅방을 읽거나 메시지를 보내지 않습니다.
  https://developers.kakao.com/docs/ko/kakaotalk-message/common
