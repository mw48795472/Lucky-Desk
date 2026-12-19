# Android 개인 배포

정식 설치 파일은 고정된 패키지 `app.luckbunny.mobile`과 동일한 배포 인증서를 사용합니다. 기존 Android 앱을 업데이트하려면 두 값이 계속 같아야 합니다. 개발 빌드는 별도 패키지이고, 0.4.5 이하는 이전 설치로 유지할 수 있습니다.

## 자동 배포

`main`에서 `mobile/pubspec.yaml`의 버전이 바뀌면 **Luck Bunny Android release** 워크플로가 테스트, 빌드, 서명을 거쳐 `android-vX.Y.Z` 릴리스와 `Luck-Bunny-X.Y.Z.apk`를 올립니다. 같은 태그가 이미 있으면 건너뜁니다. Actions 탭에서 직접 실행할 수도 있습니다.

저장소 **Settings → Secrets and variables → Actions**에 한 번만 등록합니다.

- `ANDROID_RELEASE_P12_BASE64`: `base64 -w0 android-release.p12` 출력 (macOS: `base64 -i android-release.p12`, Windows PowerShell: `[Convert]::ToBase64String([IO.File]::ReadAllBytes("android-release.p12"))`)
- `ANDROID_RELEASE_STORE_PASS`: `store.pass`의 한 줄 비밀번호

서명 스크립트가 인증서 지문을 확인하므로 다른 키를 넣으면 배포가 중단됩니다. 저장소 쓰기 권한이 있는 사람은 이 키로 서명된 빌드를 만들 수 있다는 점에 유의하세요.

## 수동 빌드

1. `mobile/pubspec.yaml`의 버전을 `X.Y.Z+N` 형식으로 지정합니다. 공개한 최신 버전보다 버전 이름과 정수 빌드 번호를 모두 높입니다.
2. GitHub의 **Luck Bunny Android** 검사에서 테스트를 통과한 커밋을 확인합니다. 해당 커밋의 `luck-bunny-unsigned` 아티팩트를 받고, Actions에 표시된 SHA-256과 대조한 뒤 압축을 풉니다. PR이나 빌드 러너에 서명 키를 제공하지 않습니다.
3. 서명할 때는 **검토한** 커밋의 `mobile` 폴더에서 JDK 17과 Android SDK Build Tools 35.0.0을 사용합니다. `ANDROID_HOME`은 SDK 디렉터리이고 `SIGNING_DIRECTORY`는 Git 외부의 개인 전용 폴더입니다. 이 폴더에 기존 `android-release.p12`와 한 줄의 비밀번호 파일 `store.pass`가 필요합니다. 디렉터리 권한은 700으로, 파일은 600으로 제한합니다. 암호화된 키와 비밀번호는 각각 별도 안전한 곳에 백업하세요. Git, CI 로그, 릴리스, 채팅에 올리지 마세요.

```sh
bash tool/sign-release.sh /absolute/path/app-unsigned.apk /absolute/path/output
```

스크립트가 서명 전에 고정한 인증서 지문, 앱 ID, 버전 이름과 코드, 배포 빌드 여부를 검사합니다. 서명 후 Android 검증 도구로 같은 인증서와 APK 서명을 확인합니다. 키가 없거나 지문이 다르면 배포를 중단하고 백업을 복구합니다. 임의 키를 새로 만들면 기존 사용자가 업데이트할 수 없습니다.

## 게시와 확인

- 기존 설치가 있는 테스트 기기에서 파일을 설치하고 앱 데이터가 유지되는지 확인합니다. 개인 배포용 GitHub Releases의 태그는 `android-vX.Y.Z`, 파일명은 `Luck-Bunny-X.Y.Z.apk`로 지정합니다. 태그는 해당 빌드 커밋을 가리켜야 합니다. 비공개 초안은 업데이트에 노출되지 않습니다. 개인용 사전 릴리스는 노출됩니다.
- 공개 파일을 다시 내려받아 SHA-256이 서명 결과와 같은지 확인합니다. 앱은 최신 릴리스 30개에서 일치하는 공개 APK를 찾습니다. 구버전에서 **앱 업데이트**를 눌러 새 버전이 보이고 Android 확인 후 교체되는지 확인합니다.
