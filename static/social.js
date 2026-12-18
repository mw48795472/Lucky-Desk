// Generated from src/static/social.ts by npm run build.
"use strict";
const channels = [
    ['인스타그램', 'IG', 'https://www.instagram.com/', '프로페셔널 계정 공개 게시물'],
    ['페이스북', 'f', 'https://www.facebook.com/', '권한이 있는 페이지 게시물'],
    ['X', 'X', 'https://x.com/', '공개 계정 게시물 · 유료 API'],
    ['네이버', 'N', 'https://www.naver.com/', '블로그·카페 원문 링크'],
    ['카카오톡', '톡', 'https://www.kakaocorp.com/page/service/service/KakaoTalk', '채널·공유 링크']
];
function watchMatch(e) {
    const text = [e.host, e.title, e.platform, e.source, e.prize, e.details, e.steps].join(' ').toLowerCase();
    return data.watch.some(term => text.includes(term.toLowerCase()));
}
function socialPanel(panel = 'link', note = '') {
    const tabs = [['link', '링크 저장'], ['watch', '관심 키워드'], ['setup', '연동 설정']];
    const shortcuts = channels.map(([label, mark, url], i) => `<a href="${url}" rel="noopener noreferrer" target="_blank" class="ch${i}"><b>${mark}</b>${label}</a>`).join('');
    const active = data.events.filter(e => !e.closed && watchMatch(e));
    const guide = `<a href="/connect" class="outline" target="_blank" rel="noopener">설치 및 API 설정 안내 ${icon('external', 14)}</a>`;
    let content;
    if (panel === 'link') {
        content = `<div class="channels">${shortcuts}</div>
      <form id="socialLink" class="form">
        <label>게시물 링크<input type="url" name="url" placeholder="https://www.instagram.com/p/…" maxlength="2048" required></label>
        <label>이벤트 내용 (선택)<textarea name="text" rows="3" maxlength="12000" placeholder="복사한 응모 방법과 경품 정보를 붙여 넣으세요."></textarea></label>
        <p>공개 게시물만 등록하세요. 카카오톡 채널 외의 일반 행사 링크는 <button type="button" data-action="create">이벤트 추가</button>에서 저장할 수 있어요.</p>
        <div class="bottom"><button type="button" data-social="setup">확장 프로그램 설치 안내</button>
        <button class="primary">내용 확인 ${icon('right', 15)}</button></div>
      </form>`;
    }
    else if (panel === 'watch') {
        content = `<form id="watch" class="form">
      <label>관심 계정명, 브랜드, 경품<input name="terms" value="${esc(data.watch.join(', '))}" placeholder="예) 경기도, 스타벅스, 네이버페이" maxlength="1039"></label>
      <p>쉼표로 최대 20개까지 구분하세요. 수집한 공지에 해당 단어가 있으면 알림함에 관심 표시가 붙어요. SNS 자체를 검색하지는 않아요.</p>
      <div class="bottom"><button class="primary">키워드 저장</button></div></form>
      <button class="watchResults" data-action="watchResults" ${!data.watch.length ? 'disabled' : ''}>진행 중인 관심 이벤트 ${active.length}건 ${icon('right', 16)}</button>
      ${data.watch.length ? `<h3>네이버에서 직접 찾기</h3><div class="watchSearch">${data.watch.map(t => externalLink('https://search.naver.com/search.naver?query=' + encodeURIComponent(t + ' 이벤트'), t)).join('')}</div>` : ''}`;
    }
    else {
        content = `<h3>브라우저에서 바로 저장</h3>
      <p>Chrome·Edge에서 확장 프로그램을 설치한 뒤 게시물 페이지에서 Luck Bunny 버튼을 눌러 보세요. 선택한 글은 우클릭 메뉴로 함께 저장할 수 있어요.</p>
      ${guide}
      <h3>계정과 수집 범위</h3>
      <p>Luck Bunny 로그인 · ${data.login ? esc(data.login) : '사용 안 함 (이 PC 전용)'}<br>원문은 이 브라우저의 로그인 상태로 열립니다. 댓글과 참여는 직접 진행하세요.</p>
      ${channels.map(([name, , , scope]) => `<div class="feed"><b>${name}</b><small>${scope}</small></div>`).join('')}
      <p>예약 수집 계정 ${data.socialFeeds.length}개 · ${data.socialFeeds.map(esc).join(', ') || '설정된 API가 없습니다.'}</p>
      ${data.login ? '<button class="outline" data-action="logout">Luck Bunny 로그아웃</button>' : ''}`;
    }
    dialog('SNS 연결', `<div class="social"><div class="socialTabs">${tabs.map(([key, name]) => `<button data-social="${key}" aria-pressed="${key === panel}">${name}</button>`).join('')}</div>
    ${note ? `<p role="status" class="summary">${esc(note)}</p>` : ''}${content}</div>`, 'wide greenDialog');
}
function checklist(e) {
    if (!e.sns)
        return '';
    let done = [];
    try {
        const stored = JSON.parse(localStorage.getItem('tasks.' + e.id) || '[]');
        if (Array.isArray(stored))
            done = stored;
    }
    catch { /* Corrupted or inaccessible local storage leaves the checklist empty. */ }
    const steps = ['참여 계정과 마감일 확인'];
    const text = e.title + ' ' + e.steps + ' ' + e.method;
    if (/팔로|구독|친구 추가/.test(text))
        steps.push('팔로우·구독 조건 확인');
    if (/좋아요|공유|리포스트|리트윗/.test(text))
        steps.push('좋아요·공유 조건 확인');
    if (/댓글|태그|멘션/.test(text))
        steps.push('댓글·태그 조건 확인');
    steps.push('원문에서 참여 후 제출 결과 확인');
    return `<section class="tasks"><h3>참여 체크리스트</h3>
    <small>이 브라우저에만 저장돼요. 응모 상태는 아래에서 따로 기록하세요.</small>
    ${steps.map(s => `<label><input type="checkbox" data-task="${e.id}" value="${s}" ${done.includes(s) ? 'checked' : ''}>${s}</label>`).join('')}</section>`;
}
document.addEventListener('change', event => {
    if (!(event.target instanceof HTMLInputElement))
        return;
    const id = event.target.dataset.task;
    if (!id)
        return;
    const done = [...document.querySelectorAll('[data-task]:checked')].map(el => el.value);
    try {
        localStorage.setItem('tasks.' + id, JSON.stringify(done));
    }
    catch {
        toast('체크 상태를 저장할 수 없습니다.');
    }
});
function isClipData(payload) {
    return !!payload && typeof payload === 'object'
        && 'url' in payload && typeof payload.url === 'string'
        && 'title' in payload && typeof payload.title === 'string'
        && 'text' in payload && typeof payload.text === 'string';
}
const pendingClip = location.hash.match(/^#clip=([a-f0-9-]{36})$/);
const captured = pendingClip && new Promise(resolve => {
    function receive(event) {
        const msg = event.data;
        if (event.source !== window || event.origin !== location.origin || !msg || typeof msg !== 'object' ||
            !('type' in msg) || msg.type !== 'lucky-clip' || !('key' in msg) || msg.key !== pendingClip?.[1])
            return;
        const payload = 'payload' in msg ? msg.payload : null;
        finish(isClipData(payload) ? payload : null);
    }
    function finish(payload) {
        clearTimeout(timer);
        window.removeEventListener('message', receive);
        resolve(payload);
    }
    const timer = setTimeout(() => finish(null), 6000);
    window.addEventListener('message', receive);
});
async function saveCapture() {
    const payload = await captured;
    history.replaceState(null, '', location.pathname);
    if (!payload)
        return socialPanel('link', '연결 시간이 지났어요. 게시물에서 저장 버튼을 다시 눌러주세요.');
    try {
        const result = await api('clip', { ...payload, save: true });
        await load();
        go('home', 'manual');
        details(requireEvent(result.id));
    }
    catch (e) {
        socialPanel('link', errorMessage(e));
    }
}
