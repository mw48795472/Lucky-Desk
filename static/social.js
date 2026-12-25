// Generated from src/static/social.ts by npm run build.
"use strict";
const channels = [
    ['인스타그램', '인스타그램', 'https://www.instagram.com/', '프로페셔널 계정 공개 게시물'],
    ['페이스북', '페이스북', 'https://www.facebook.com/', '권한이 있는 페이지 게시물'],
    ['X', 'X(트위터)', 'https://x.com/', '공개 계정 게시물 · 유료 API'],
    ['네이버', '네이버폼', 'https://www.naver.com/', '블로그·카페 원문 링크'],
    ['카카오톡', '카카오', 'https://www.kakaocorp.com/page/service/service/KakaoTalk', '채널·공유 링크']
];
function watchMatch(e) {
    const text = [e.host, e.title, e.platform, e.source, e.prize, e.details, e.steps].join(' ').toLowerCase();
    return data.watch.some(term => text.includes(term.toLowerCase()));
}
function socialPanel(panel = 'link', note = '') {
    const tabs = [['link', '링크 저장'], ['watch', '관심 키워드'], ['discover', 'SNS 발굴'], ['tags', '해시태그'], ['setup', '연동 설정']];
    const shortcuts = channels.map(([label, mark, url]) => `<a href="${url}" rel="noopener noreferrer" target="_blank">${PlatformIcons.badge(mark, 39)}${label}</a>`).join('');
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
    else if (panel === 'discover') {
        const feed = data.feeds.find(f => f.source === 'SNS 발굴');
        const found = data.events.filter(e => e.source === 'SNS 발굴' && !e.closed).length;
        content = `<h3>검색으로 찾은 SNS 이벤트</h3>
      <p>네이버 검색 API로 인스타그램·페이스북 이벤트 게시물을 찾아 알림함에 넣어요. 인스타그램·페이스북 사이트에는 직접 접속하지 않고, 검색 결과의 공개 게시물 주소와 요약만 저장해요. 원문에서 기간·조건·주최사를 꼭 확인하세요.</p>
      <p>${feed ? (feed.fetched ? '최근 수집 ' + esc(feed.fetched.slice(0, 16).replace('T', ' ')) + ' · 진행 중 ' + found + '건' : '아직 수집 전이에요. 다음 예약 수집 때 실행돼요.') + (feed.error ? ' · ' + esc(feed.error) : '') :
            'runtime/naver.json에 네이버 검색 API 키가 있어야 켜져요. AI 링크 찾기와 같은 키를 사용해요.'}</p>
      ${found ? `<button class="watchResults" data-feed="SNS 발굴">SNS 발굴 이벤트 ${found}건 ${icon('right', 16)}</button>` : ''}
      <h3>추천 계정</h3>
      <p>지금까지 수집한 이벤트에 자주 나온 브랜드 계정이에요. 관심 키워드로 추가하면 해당 이름이 들어간 공지에 관심 표시가 붙어요.</p>
      <div class="snsSuggest"><p>불러오는 중…</p></div>`;
    }
    else if (panel === 'tags') {
        content = `<h3>인스타그램 해시태그 수집</h3>
      <p>공식 해시태그 API로 최근 24시간의 이벤트 게시물을 2시간마다 찾아요. Meta 앱 심사에서 <b>Instagram Public Content Access</b> 승인을 받은 토큰이 있어야 하고, 7일 동안 해시태그 30개까지만 조회할 수 있어요. 게시글 본문과 참여자 게시물은 저장하지 않아요.</p>
      <div class="snsTags"><p>불러오는 중…</p></div>`;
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
    if (panel === 'discover')
        void suggestAccounts();
    if (panel === 'tags')
        void hashtagPanel();
}
async function snsPost(body) {
    const res = await fetch('/api/sns', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), cache: 'no-store' });
    const info = await res.json().catch(() => null);
    if (!res.ok || !info || info.error)
        throw new Error(info?.error || '요청을 처리할 수 없습니다.');
    return info;
}
// 을 after a final consonant, 를 after a vowel or a non-Korean letter.
const objectMark = (word) => { const c = word.charCodeAt(word.length - 1) - 0xAC00; return c >= 0 && c < 11172 && c % 28 ? '을' : '를'; };
const monthDay = (iso) => iso ? `${Number(iso.slice(5, 7))}/${Number(iso.slice(8, 10))}` : '';
// Fixed tags keep their slots; the seasonal five change each Monday unless pinned.
async function hashtagPanel(status, note = '') {
    const box = modal.querySelector('.snsTags');
    if (!box)
        return;
    let s;
    try {
        s = status || await snsPost({ action: 'hashtags' });
    }
    catch (err) {
        box.innerHTML = `<p>${esc(errorMessage(err))}</p>`;
        return;
    }
    if (!s.configured) {
        box.innerHTML = `<p>runtime/social.json에 <code>"hashtags": {"enabled": false}</code>를 넣으면 이 화면에서 켜고 끌 수 있어요. 인스타그램 API 계정(feeds)의 토큰을 함께 사용해요.</p>`;
        return;
    }
    const chip = (r, season) => `<li class="${r.weak ? 'weak' : ''}"><b>#${esc(r.tag)}</b>
    <small>${season ? (r.pinned ? '고정' : r.peak ? monthDay(r.peak) + (r.hits ? ' · 공지 ' + r.hits + '건' : '') : '후보') + ' · ' : ''}${r.posts || r.events || r.frees ? `게시물 ${r.posts} · 이벤트 ${r.events}` : '조회 전'}${r.weak ? ' · 성과 낮음' : ''}</small>
    ${season ? `<button type="button" class="outline" data-tag-pin="${esc(r.tag)}" aria-pressed="${!!r.pinned}">${r.pinned ? '고정 해제' : '고정'}</button>` : ''}</li>`;
    const weakFixed = (s.fixed || []).filter(r => r.weak).length;
    box.innerHTML = `<label class="checkbox"><input type="checkbox" data-tag-set="enabled" ${s.enabled ? 'checked' : ''} ${s.ready ? '' : 'disabled'}>해시태그 수집 켜기</label>
    ${s.ready ? '' : '<p class="tagNote">사용 중인 인스타그램 API 계정이 없어요. 연동 설정 안내에 따라 feeds에 프로페셔널 계정을 먼저 넣어 주세요.</p>'}
    <p class="tagSlots"><b>이번 주 사용한 자리 ${s.used}/${s.limit}</b>${s.foreign ? ` · 다른 앱에서 ${s.foreign}개 사용 중` : ''}</p>
    <h4>계절 태그 ${(s.season || []).length}개 <small>다음 교체 ${monthDay(s.next || '')} (월)</small></h4>
    <label class="checkbox"><input type="checkbox" data-tag-set="auto" ${s.auto ? 'checked' : ''}>기념일과 수집한 공지를 보고 자동으로 고르기</label>
    <ul class="tagChips">${(s.season || []).map(r => chip(r, true)).join('') || '<li>계절 태그가 없어요.</li>'}</ul>
    <form class="tagPin"><input name="tag" maxlength="41" placeholder="직접 고정할 태그, 예) 기대평이벤트" aria-label="직접 고정할 해시태그"><button class="outline">고정 추가</button></form>
    <h4>고정 태그 ${(s.fixed || []).length}개${weakFixed ? ` <small>성과 낮은 태그 ${weakFixed}개는 social.json의 fixed에서 바꿔 보세요.</small>` : ''}</h4>
    <ul class="tagChips">${(s.fixed || []).map(r => chip(r, false)).join('')}</ul>
    <p class="snsStatus" role="status">${esc(note)}</p>`;
    const pins = (s.season || []).filter(r => r.pinned).map(r => r.tag);
    const change = async (body, done) => {
        try {
            await hashtagPanel(await snsPost({ action: 'hashtagSettings', ...body }), done);
            await load();
        }
        catch (err) {
            $('.snsStatus', box).textContent = errorMessage(err);
        }
    };
    box.onchange = ev => {
        const input = ev.target.closest('[data-tag-set]');
        if (!input)
            return;
        const key = input.dataset.tagSet;
        void change({ [key]: input.checked }, key === 'enabled' ? (input.checked ? '다음 예약 수집부터 해시태그를 확인해요.' : '해시태그 수집을 껐어요.') : '계절 태그를 다시 골랐어요.');
    };
    box.onclick = ev => {
        const btn = ev.target.closest('[data-tag-pin]');
        if (!btn)
            return;
        ev.stopPropagation();
        const tag = btn.dataset.tagPin;
        void change({ pinned: pins.includes(tag) ? pins.filter(t => t !== tag) : [...pins, tag] }, pins.includes(tag) ? `#${tag} 고정을 풀었어요.` : `#${tag}${objectMark(tag)} 고정했어요.`);
    };
    $('.tagPin', box).onsubmit = ev => {
        ev.preventDefault();
        const tag = String(new FormData(ev.target).get('tag') || '').trim().replace(/^#/, '');
        if (tag)
            void change({ pinned: [...pins, tag] }, `#${tag}${objectMark(tag)} 계절 자리에 고정했어요.`);
    };
}
async function suggestAccounts() {
    const box = modal.querySelector('.snsSuggest');
    if (!box)
        return;
    const post = async (body) => {
        const res = await fetch('/api/sns', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), cache: 'no-store' });
        const info = await res.json().catch(() => null);
        if (!res.ok || !info || info.error)
            throw new Error(info?.error || '요청을 처리할 수 없습니다.');
        return info;
    };
    let result;
    try {
        result = await post({ action: 'suggest' });
    }
    catch (err) {
        box.innerHTML = `<p>${esc(errorMessage(err))}</p>`;
        return;
    }
    if (!result.rows.length) {
        box.innerHTML = '<p>아직 추천할 계정이 없어요. 수집한 공지에 SNS 계정 링크가 쌓이면 보여 드릴게요.</p>';
        return;
    }
    box.innerHTML = `<ul class="snsAccounts">${result.rows.map((r, i) => `<li><div><b>${esc(r.label)} · @${esc(r.account)}</b>
      <small>공지 ${r.events}건${r.open ? ' · 진행 중 ' + r.open + '건' : ''}${r.hosts.length ? ' · ' + esc(r.hosts.join(', ')) : ''}</small></div>
      <div class="snsActions">${externalLink(r.url, '프로필 열기', 'outline')}
      <button type="button" class="outline" data-sns-watch="${i}">관심 키워드 추가</button>
      ${result.follow.includes(r.provider) ? `<button type="button" class="primary" data-sns-follow="${i}">API로 구독</button>` : ''}</div></li>`).join('')}</ul>
    <p class="snsStatus" role="status"></p>`;
    const status = $('.snsStatus', box);
    box.addEventListener('click', async (ev) => {
        const btn = ev.target.closest('[data-sns-watch],[data-sns-follow]');
        if (!btn)
            return;
        ev.stopPropagation();
        const row = result.rows[Number(btn.dataset.snsWatch ?? btn.dataset.snsFollow)];
        btn.disabled = true;
        try {
            if (btn.dataset.snsWatch !== undefined) {
                if (data.watch.length >= 20)
                    throw new Error('관심 키워드는 최대 20개예요.');
                await api('watch', { terms: [...data.watch, row.account] });
                status.textContent = `@${row.account}을 관심 키워드에 추가했어요.`;
            }
            else {
                const { feed } = await post({ action: 'follow', provider: row.provider, account: row.account });
                status.textContent = `${feed} 구독을 추가했어요. 다음 예약 수집부터 새 게시물을 확인해요.`;
            }
            await load();
            btn.closest('li')?.remove();
        }
        catch (err) {
            status.textContent = errorMessage(err);
            btn.disabled = false;
        }
    });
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
