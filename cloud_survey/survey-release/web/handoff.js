// Generated from src/cloud_survey/survey-release/web/handoff.ts by npm run build.
'use strict';
// /handoff#code=... opened by the Android app. The code is single use and
// expires in 60 seconds. Remove it from the address bar before anything else.
(async () => {
    const status = document.getElementById('status');
    const say = (text) => { if (status)
        status.textContent = text; };
    const code = new URLSearchParams(location.hash.slice(1)).get('code') || '';
    history.replaceState(null, '', location.pathname);
    if (!/^[A-Za-z0-9_-]{43}$/.test(code)) {
        say('연결 정보가 없어요. 앱에서 "웹앱 열기"를 다시 눌러 주세요.');
        return;
    }
    try {
        const res = await fetch('/api/cloud?op=web-handoff', {
            method: 'POST', credentials: 'same-origin', cache: 'no-store', referrerPolicy: 'no-referrer',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'redeem', code })
        });
        const info = await res.json().catch(() => null);
        if (res.ok && info && typeof info === 'object' && 'ok' in info && info.ok === true &&
            'account' in info && typeof info.account === 'string') {
            // The web app reads this once at start, like the account name it keeps after a normal login.
            sessionStorage.setItem('luckyHandoffAccount', info.account);
            location.replace('/');
            return;
        }
        say(info && typeof info === 'object' && 'error' in info && typeof info.error === 'string' ?
            info.error : '로그인하지 못했어요. 앱에서 다시 열어 주세요.');
    }
    catch {
        say('연결에 실패했어요. 잠시 후 앱에서 다시 열어 주세요.');
    }
})();
