// Generated from src/static/app.ts by npm run build.
"use strict";
// Where AI text goes. Cloudflare failures are retried on this PC.
function aiTarget() {
    return data.ai.backend === 'local' ? '이 PC의 Ollama(qwen3:4b)' : 'Cloudflare Workers AI(연결 실패 시 이 PC의 Ollama)';
}
async function api(path, body, signal) {
    const res = await fetch('/api/' + path, body ? {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), cache: 'no-store', signal
    } : {});
    const info = await res.json().catch(() => null);
    if (info && typeof info === 'object') {
        if ('error' in info && typeof info.error === 'string' && info.error)
            throw new Error(info.error);
        if (res.ok)
            return info;
    }
    throw new Error('요청을 처리할 수 없습니다.');
}
// Required elements come from the current page template. Optional elements
// such as asynchronous dialog content use querySelector with a null check.
function $(selector, root = document) {
    const element = root.querySelector(selector);
    if (!element)
        throw new Error('화면 요소를 찾을 수 없습니다. ' + selector);
    return element;
}
const paths = {
    chart: '<path d="M4 3v17h17M9 15v-4m5 4V5m5 10V8"/>',
    bell: '<path d="M18 9a6 6 0 0 0-12 0c0 5-2 6-2 8h16c0-2-2-3-2-8M10 20a2.4 2.4 0 0 0 4 0"/>',
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><rect x="14" y="14" width="7" height="7" rx="1.4"/>',
    bookmark: '<path d="M5.5 5a2 2 0 012-2h9a2 2 0 012 2v16L12 17l-6.5 4z"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4m8-4v4"/>',
    checkCircle: '<circle cx="12" cy="12" r="9.5"/><path d="m8 12 3 3 5-6"/>',
    settings: '<path d="m10 2-.5 2.3-2.3 1.3L5 5 3 8.5 4.7 10v3.7L3 15.5 5 19l2.2-.6 2.3 1.3L10 22h4l.6-2.3 2.2-1.3 2.2.6 2-3.5-1.7-1.8V10L21 8.5 19 5l-2.2.6-2.2-1.3L14 2Z"/><circle cx="12" cy="12" r="3.3"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    sparkles: '<path fill="currentColor" stroke="none" d="M10 3Q11.5 12 20 13Q11.5 14 10 23Q8.5 14 0 13Q8.5 12 10 3M18 0Q19 5 24 6Q19 7 18 12Q17 7 12 6Q17 5 18 0M19 16Q20 19 23 20Q20 21 19 24Q18 21 15 20Q18 19 19 16"/>',
    arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
    filter: '<path d="M3 7h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="7" r="2.5"/><circle cx="15" cy="17" r="2.5"/>',
    refresh: '<path d="M20 10a8 8 0 0 0-14-4L3 9m0-5v5h5m-4 5a8 8 0 0 0 14 4l3-3m0 5v-5h-5"/>',
    search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
    down: '<path d="m6 9 6 6 6-6"/>', right: '<path d="m9 6 6 6-6 6"/>', left: '<path d="m15 6-6 6 6 6"/>',
    external: '<path d="M14 4h6v6m0-6L10 14M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    gift: '<rect x="3" y="8" width="18" height="4.5" rx="1"/><path d="M5 12.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-7.5M12 8v13M12 8C3 9 4 3 7.5 3 10 3 12 8 12 8Zm0 0c9 1 8-5 4.5-5C14 3 12 8 12 8Z"/>',
    trophy: '<path d="M7 3h10v6c0 5-3 7-5 7s-5-2-5-7ZM7 5H3c0 5 2 7 4.8 7M17 5h4c0 5-2 7-4.8 7M12 16v5m-4 0h8"/>',
    x: '<path d="m6 6 12 12M6 18 18 6"/>', check: '<path d="m5 12 4 4L19 6"/>',
    download: '<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
};
function icon(name, size = 18) {
    return `<svg class="ico" aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
}
document.querySelectorAll('[data-icon]').forEach(el => {
    const key = el.dataset.icon;
    if (key && Object.hasOwn(paths, key))
        el.outerHTML = icon(key);
});
const esc = WinInsights.escape;
const labels = { open: '미응모', entered: '응모 완료', won: '당첨', lost: '미당첨' };
const blank = () => ({ method: '', source: '', sns: '', winners: '', time: '', watch: '' });
const ui = { view: 'home', tab: 'active', mineStatus: '', filter: blank(), sort: 'end', page: 1, query: null, day: '', month: '', busy: false };
let data, toastTimer;
const eventById = (id) => data.events.find(e => e.id === id);
function requireEvent(id) {
    const item = eventById(id);
    if (!item)
        throw new Error('이벤트가 변경되었습니다. 목록을 새로고침해 주세요.');
    return item;
}
const byDate = (d, year = false) => d ? d.slice(year ? 0 : 5).replaceAll('-', '.') : '미정';
const modal = $('#modal');
const keyword = $('#keyword');
const questionInput = $('#question');
const pageSize = 12;
let autoAI = false;
function syncAiSwitches() {
    document.querySelectorAll('[data-action="autoAI"]').forEach(el => el.setAttribute('aria-checked', String(autoAI)));
}
function toggleAutoAI() {
    autoAI = !autoAI;
    syncAiSwitches();
    try {
        localStorage.setItem('luckyDesk.autoAI', String(autoAI));
    }
    catch {
        toast('이 탭에서만 설정을 유지합니다.');
        return;
    }
    if (!modal.open)
        toast(autoAI ? '다음 검색부터 AI로 요약합니다.' : 'AI 요약을 수동으로 전환했습니다.');
}
const localDate = () => new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
function toast(msg) {
    const target = $('#toast');
    target.textContent = msg;
    target.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => target.hidden = true, 3000);
}
function errorMessage(e) {
    if (!(e instanceof Error))
        return '요청을 처리할 수 없습니다.';
    return e.message === 'Failed to fetch' ? '로컬 서버 연결을 확인하세요.' : e.message;
}
function error(e) { toast(errorMessage(e)); }
function group(e) { return data.events.filter(other => other.group === e.group && e.id !== other.id); }
function endTime(e) { return e.until && !e.until.includes('T00:00:00') ? e.until.slice(11, 16) : ''; }
const dueWithin = (e, days) => !e.closed && e.days !== null && e.days >= 0 && e.days <= days;
const dateScopes = {
    '90days': { label: '90일 이내', matches: e => dueWithin(e, 90) },
    '2027': { label: '2027년', matches: e => !e.closed && e.end?.startsWith('2027-') }
};
function dueLabel(e, unknownLabel = '미정') {
    return e.closed ? '마감' : e.days === null ? unknownLabel : e.days === 0 ? '오늘 마감' : 'D-' + e.days;
}
function deadline(e) {
    const value = dueLabel(e);
    return `<div class="deadline ${e.closed ? 'closed' : e.days !== null && e.days <= 2 ? 'urgent' : ''}"><b>${value}</b><small>${e.end ? byDate(e.end, e.end.slice(0, 4) !== data.today.slice(0, 4)) : ''} ${endTime(e)}</small></div>`;
}
function art(e) {
    const s = (e.title + ' ' + e.prize).toLowerCase();
    const art = /(?:네이버|naver|엔|n)\s*(?:페이|pay)/.test(s) ? ['pay', '<path fill="#08c75a" d="M6 5h28v30H6z" rx="8"/><path fill="white" d="M12 12h5l6 8.5V12h5v16h-5l-6-8.5V28h-5Z"/>'] :
        /커피|라떼|아메리카노|카페|스타벅스|투썸|음료|라테/.test(s) ? ['coffee', '<g transform="rotate(10 20 20)"><path fill="#fcfaf3" d="M9 11h22l-3.2 24q-8 3-15.6 0Z"/><path fill="#e4d5be" d="M25 12h6l-3 23-4 .8Z"/><path fill="#92532e" d="M8 7h24l1.3 5H6.7Z"/><path fill="#653924" d="M10 4h20l1 4H9Z"/><path fill="#169367" d="m9.5 16 21 .1L29 29H11Z"/><circle cx="20" cy="22" r="4.6" fill="#fffcdf"/><path d="M18 24q-3-5 4-5-3 1-4 5M22 20q3 5-3 5Z" fill="#37825f"/></g>'] :
            /치킨|버거|피자|햄버거/.test(s) ? ['food', '<path stroke="#fff6e7" stroke-linecap="round" stroke-width="6" d="M9 31l11-11M7 28l4 5"/><path fill="#e68220" d="M11 24C10 14 19 3 27 5c12 2 11 20-4 22l-8 1Z"/><path stroke="#ffc65b" stroke-linecap="round" stroke-width="4" d="M18 16q3-7 9-6"/>'] :
                /상품권|쿠폰|권|카드|기프티|티켓|초대/.test(s) ? ['ticket', '<g transform="rotate(-15 20 20)"><rect x="6" y="8" width="30" height="21" rx="4" fill="#7c64d8"/><rect x="3" y="12" width="31" height="20" rx="4" fill="#ac8bfd"/><path d="M25 12v20" stroke="#fff" stroke-dasharray="3 2"/><path fill="#fff" d="m14 15 2 4.5 5 .7-3.6 3.6.9 5-4.3-2.4-4.3 2.4.9-5L7 20l5-.5Z"/></g>'] :
                    ['box', '<rect fill="#ff876e" x="6" y="14" width="28" height="21" rx="3"/><path stroke="#eb6b57" stroke-width="3" fill="none" d="M20 13Q4 11 10 5Q16 1 20 13Q24 1 30 5Q36 11 20 13Z"/><rect fill="#ff624f" x="3" y="12" width="34" height="8" rx="2"/><path fill="#ffe082" d="M17 12h6v23h-6z"/>'];
    return `<span class="art ${art[0]}"><svg viewBox="0 0 40 40" width="34" height="34" aria-hidden="true">${art[1]}</svg></span>`;
}
function bookmark(e) {
    const label = e.saved ? '보관함에서 빼기' : '보관함에 담기';
    return `<button data-action="save" data-id="${e.id}" class="icon save ${e.saved ? 'on' : ''}" title="${label}" aria-label="${esc(e.title)} ${label}" aria-pressed="${e.saved}">${icon('bookmark', 20)}</button>`;
}
function externalLink(url, label, cls = '') {
    return url ? `<a class="${cls}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}${icon('external', 15)}</a>` : '';
}
function siteLink(url, label) {
    return externalLink(url, label).replace('>', '>' + PlatformIcons.badge(label, 20));
}
const currentPages = () => (data.officialPages || []).filter(([, end]) => end >= localDate());
function directLink(e) {
    if (e.closed)
        return '';
    return e.directUrl || '';
}
function entryLabel(url) {
    const { hostname: host, pathname } = new URL(url);
    if (host === 's.kric.com')
        return '설문조사 열기';
    if (host === 'modu.go.kr')
        return '소통24에서 열기';
    if (host === 'www.epeople.go.kr')
        return '국민생각함 설문 열기';
    if (host === 'mvoting.seoul.go.kr')
        return '엠보팅 투표 열기';
    if (host === 'blog.naver.com' || host === 'm.blog.naver.com')
        return '네이버 블로그 글 열기';
    if (host === 'form.naver.com')
        return '네이버폼 열기';
    if (host === 'docs.google.com' && pathname.startsWith('/forms/'))
        return '구글폼 열기';
    if (host === 'bizformplus.kakao.com')
        return '카카오폼 열기';
    if (/(^|\.)instagram\.com$/.test(host))
        return '인스타그램 게시물 열기';
    if (/(^|\.)(facebook\.com|fb\.me|fb\.watch)$/.test(host))
        return '페이스북에서 열기';
    if (/(^|\.)(x|twitter)\.com$/.test(host))
        return 'X 게시물 열기';
    if (/(^|\.)(naver\.com|naver\.me)$/.test(host))
        return '네이버에서 열기';
    if (/(^|\.)(kakao\.com|kakao\.link|kakaotalk\.com)$/.test(host))
        return '카카오에서 열기';
    if (/(^|\.)(youtu\.be|youtube\.com)$/.test(host))
        return '유튜브에서 열기';
    return '응모 페이지 바로가기';
}
function entryButton(url) {
    const label = entryLabel(url);
    if (label === '네이버 블로그 글 열기')
        return '블로그';
    return label === '응모 페이지 바로가기' ? '바로가기' : label.split(' ')[0].replace(/에서$/, '');
}
function channelLink(e) {
    if (!e.channelPage || e.closed || directLink(e))
        return '';
    const [label, url] = e.channelPage;
    return `<div class="channelPage">${externalLink(url, label + ' 열기', 'outline')}
    <small>개별 응모 주소를 확인하기 전에는 안내용으로만 표시해요.</small></div>`;
}
function entryPanel(e) {
    if (e.closed)
        return '';
    const direct = directLink(e), saved = e.directKind === 'saved';
    const editable = ['프리티켓', '이벤트하우스', '딸깍'].includes(e.source);
    const origin = e.directKind && { official: '공식 이벤트 페이지', checked: '확인된 응모 페이지', saved: '내가 저장한 링크', listing: '공개 목록의 응모 주소', catalog: '딸깍 개별 공지에서 응모 폼 확인', detail: '공식 참여 버튼에서 확인', web: 'MCP 웹 탐색으로 확인', post: '웹 검색으로 찾은 주최사 게시물', agent: 'AI가 공식 경로와 대조', directory: '딸깍에서 주최사·마감일·당첨 인원·경품 확인' }[e.directKind];
    const hint = direct ? [esc(new URL(direct).hostname), origin, '새 탭에서 열립니다.'].filter(Boolean).join(' · ') : '';
    const forward = e.source === '프리티켓' && !direct && e.until;
    if (!direct && !editable) {
        if (!e.url)
            return '';
        const portal = ['문화포털', '경기도 여론조사'].includes(e.source);
        const label = portal ? '참여 목록 보기' : e.source === '직접 등록' ? '등록한 링크 보기' : '공식 공지 보기';
        return `<div class="entryLink">${externalLink(e.url, label, 'outline')}${portal ? '<small>목록에서 같은 제목의 참여 버튼을 선택해 주세요.</small>' : ''}</div>`;
    }
    return `<div class="entryLink">
    ${direct ? `<div class="entryTarget">${externalLink(direct, entryLabel(direct), 'primary')}<small>${hint}</small></div>` :
        `<div class="entryTarget"><b>아직 응모 주소를 확인하지 못했어요</b>
      ${e.lookup && e.end ? `<button type="button" class="outline" data-agent="run" data-id="${e.id}" ${data.agent.running ? 'disabled' : ''}>
        ${icon('sparkles', 16)}${data.agent.running ? '분석 진행 중' : e.analysis ? 'AI로 링크 다시 찾기' : 'AI로 응모 링크 찾기'}</button>` : ''}
      ${e.lookup && e.end ? `<button type="button" class="outline" data-agent="web" data-id="${e.id}" ${data.agent.running ? 'disabled' : ''}>MCP 웹 탐색 · ${webProvider(data.agent.webProvider)}</button>
        <small>공개 행사 정보를 검색하고 경유 링크를 엽니다. 방문 기록이 남을 수 있습니다.</small>` : ''}
      <small>수집처 링크는 아래 출처에서 열 수 있어요.</small></div>`}
    ${webResult(e)}${e.analysis?.web ? agentCandidates(e) : ''}
    ${e.directKind === 'directory' && e.directory?.proofChannel && e.directory.proofChannel === e.platform && !e.directory.form && e.directory.url === direct ?
        `<small>폼을 제출하기 전에 ${esc(e.platform)} 댓글 작성과 캡처 등 응모 절차를 확인하세요.</small>` : ''}
    ${forward ? `<div class="ticketForward">
      <button class="outline" type="button" data-ticket-link="${esc(e.url)}" data-until="${esc(e.until)}">확장 프로그램으로 공식 링크 확인 ${icon('external', 15)}</button>
      <small>프리티켓을 거쳐 이동하며, 프리티켓에는 ‘참여함’으로 표시될 수 있어요.</small>
    </div>` : ''}
    ${e.relatedLinks?.length ? `<div class="relatedLinks">${e.relatedLinks.map(([label, url]) => externalLink(url, label, 'outline')).join('')}</div>` : ''}
    ${channelLink(e)}
    ${!direct ? googlePanel(e) : ''}
    ${editable ? `<details class="linkEditor"><summary>${saved ? '바로가기 수정' : direct ? '다른 응모 링크 지정' : '응모 링크 저장'}</summary>
      <form id="destination" class="form" data-id="${e.id}" data-end="${esc(e.end)}">
        <label>게시물 또는 응모 페이지 주소<input type="url" name="url" maxlength="2048" required
          placeholder="https://www.instagram.com/p/…" value="${saved ? esc(direct) : ''}"></label>
        <small>단축 링크나 링크 모음은 먼저 열고, 실제 제출 폼이나 참여 게시물의 주소를 저장하세요.</small>
        <div class="bottom">${saved ? '<button type="button" class="outline" data-action="resetLink">기본 링크로 복원</button>' : ''}
          <button class="primary">바로가기 저장</button></div>
      </form></details>` : ''}</div>`;
}
function sites() {
    const pages = currentPages();
    const house = 'https://www.eventhouse.kr/sites/';
    const listings = [
        ['오늘 마감', house + '?view=4'], ['단순 응모', house + 'index.php?category=2&view=1'],
        ['설문·투표', house + 'index.php?category=6&view=1'], ['당첨자 발표', house + '?view=3'],
        ['웹사이트', house + 'website.php'], ['인스타그램', house + 'instagram.php'],
        ['유튜브', house + 'youtube.php'], ['블로그', house + 'blog.php']
    ];
    const more = [
        ['슈퍼투데이', 'https://www.suto.co.kr/bbs/board.php?bo_table=cpevent'],
        ['대한민국 구석구석', 'https://korean.visitkorea.or.kr/list/travelbenefit.do?service=event']
    ];
    const grid = (items) => `<div class="siteGrid">${items.map(([label, url]) => siteLink(url, label)).join('')}</div>`;
    dialog('응모 사이트', `<div class="directory">
    <h3>자동 수집하는 사이트</h3>
    ${data.feeds.map(f => `<div class="feed">${externalLink(f.url, f.source)}
      <button data-feed="${esc(f.source)}">진행 중 ${data.events.filter(e => !e.closed && e.source === f.source).length}건 보기 ${icon('right', 14)}</button></div>`).join('')}
    ${pages.length ? `<h3>주최사 공식 페이지</h3>${pages.map(([, end, host, title, url]) => `<div class="feed">${externalLink(url, host + ' · ' + title)}<small>~ ${byDate(end)}</small></div>`).join('')}` : ''}
    <h3>이벤트하우스 유형별 모아보기</h3>${grid(listings)}
    <h3>직접 찾아보기</h3>${grid(more)}
    <p>슈퍼투데이는 개인용 자동 수집도 제한해 직접 열기만 지원합니다.</p>
    <button class="outline" data-action="create">${icon('plus')}이벤트 추가</button>
  </div>`, 'wide greenDialog');
}
let predictDraw = () => null;
function estimateMini(e) {
    const label = WinInsights.estimateLabel(predictDraw(e));
    return label ? `<span class="estimateMini">${label}</span>` : '';
}
const askKey = () => (data.snsAsk || []).map(r => r.account).join(',');
// Brands seen in several notices: offer to subscribe until the user says later.
function snsAsk() {
    const box = $('#snsAsk'), rows = data.snsAsk || [];
    let later = false;
    try {
        later = localStorage.getItem('luckyDesk.snsAsk') === askKey();
    }
    catch {
        later = false;
    }
    box.hidden = !rows.length || later;
    if (box.hidden)
        return;
    box.innerHTML = `<p><b>공지에 자주 나오는 인스타그램 계정이 있어요. 구독할까요?</b>
    <span>${rows.map(r => `@${esc(r.account)} <small>공지 ${r.events}건</small>`).join(' · ')}</span>
    <small>구독하면 새 이벤트 글을 예약 수집 때 차례로 확인해요.</small></p>
    <div><button type="button" class="primary" data-social="discover">계정 보고 구독하기</button>
    <button type="button" class="outline" data-action="snsAskLater">나중에</button></div>`;
}
function row(e) {
    const duplicate = group(e).some(other => other.state !== 'open');
    const entered = e.state !== 'open';
    const direct = directLink(e);
    return `<article data-row="${e.id}" class="row ${e.closed ? 'past' : ''}">
    ${bookmark(e)}
    <button class="event" data-id="${e.id}" data-action="detail">${art(e)}
      <span class="desc"><strong>${e.unread ? '<b class="fresh">신규</b>' : ''}${esc(e.title)}</strong>
        <small class="byline"><span class="organizer">${esc(e.host)}</span>${e.host === e.source ? '' : '<span class="sourceName"><em>·</em>' + esc(e.source) + '</span>'}${duplicate ? ' <b class="alert">유사 응모</b>' : ''} ${estimateMini(e)}</small>
      </span></button>
    <div class="type">${PlatformIcons.list(e)}<span class="tag m${data.methods.indexOf(e.method)}">${esc(e.method)}</span></div>
    <div class="people">${e.winners ? e.winners.toLocaleString() + '명' : '미정'}</div>
    ${deadline(e)}
    <div class="rowActions">
    ${entered ? `<button class="status ${e.state}" data-id="${e.id}" data-action="detail">${icon(e.state === 'won' ? 'trophy' : 'check', 16)}${labels[e.state]}</button>` :
        (direct ? externalLink(direct, entryButton(direct), 'outline direct') :
            `<button class="outline" data-id="${e.id}" data-action="detail" aria-haspopup="dialog">${e.lookup && e.end ? '링크 찾기' : '상세 보기'}${icon('right', 14)}</button>`) +
            `<button class="icon done" data-id="${e.id}" data-action="done" aria-label="${esc(e.title)} 응모 완료로 표시" title="응모 완료로 표시">${icon('checkCircle', 22)}</button>`}
    </div></article>`;
}
function counters() {
    const active = data.events.filter(e => !e.closed);
    const values = [['gift', '진행 중', 'active', active.length], ['clock', '오늘 마감', 'today', active.filter(e => e.days === 0).length],
        ['checkCircle', '응모 완료', 'entered', data.events.filter(e => e.state !== 'open').length],
        ['trophy', '당첨', 'won', data.events.filter(e => e.state === 'won').length]];
    $('#stats').innerHTML = values.map(([img, label, key, count]) => `<button data-stat="${key}">
    <span class="statIcon ${key}">${icon(img, 24)}</span><span class="statText">${label}<b>${count.toLocaleString()}<small>건</small></b></span>${icon('right', 16)}</button>`).join('');
    const due = $('#resultDue');
    due.innerHTML = ResultCheck.banner();
    due.hidden = !due.innerHTML;
}
// Bookmarks and entry states are independent. Filter one list so overlaps appear once.
const mineScopes = {
    all: e => e.saved || e.state !== 'open',
    saved: e => e.saved,
    entered: e => e.state !== 'open'
};
const mineStates = [['', '모든 상태'], ['new', '미응모'], ['pending', '발표 대기'], ['won', '당첨'], ['lost', '미당첨'], ['closed', '마감']];
function availableStates(tab) {
    return mineStates.filter(([key]) => tab !== 'entered' || key !== 'new');
}
function tabs() {
    if (ui.query)
        return [['all', '검색 결과'], ['new', '미응모'], ['saved', '보관함']];
    if (ui.view === 'mine')
        return [['all', '전체'], ['saved', '보관함'], ['entered', '응모 내역']];
    if (ui.view === 'calendar')
        return [['all', '전체'], ['end', '마감일'], ['announcement', '발표일']];
    return [['active', '진행 중'], ['today', '오늘 마감'], ['90days', dateScopes['90days'].label], ['2027', dateScopes['2027'].label],
        ['new', '미응모'], ['manual', '직접 등록'], ['closed', '마감']];
}
function filtered() {
    let rows = ui.query ? ui.query.ids.map(eventById).filter(e => e !== undefined) : [...data.events];
    if (ui.filter.watch)
        rows = rows.filter(watchMatch);
    if (ui.view === 'mine')
        rows = rows.filter(mineScopes[ui.tab]);
    if (ui.view === 'calendar')
        rows = rows.filter(e => (ui.tab !== 'announcement' && e.end === ui.day) || (ui.tab !== 'end' && e.state !== 'open' && e.announcement === ui.day));
    const rules = { active: e => !e.closed, today: e => e.days === 0 && !e.closed, new: e => !e.closed && e.state === 'open',
        saved: e => e.saved, manual: e => e.source === '직접 등록', closed: e => e.closed, pending: e => e.state === 'entered',
        won: e => e.state === 'won', lost: e => e.state === 'lost' };
    const rule = dateScopes[ui.tab]?.matches || rules[ui.view === 'mine' ? ui.mineStatus : ui.tab];
    if (rule)
        rows = rows.filter(rule);
    const { method, source, sns, winners, time } = ui.filter;
    const term = keyword.value.trim().toLowerCase().replaceAll(' ', '');
    rows = rows.filter(e => (!method || method === e.method) && (!source || source === e.source) && (!sns || e.sns === (sns === 'yes')) &&
        (!winners || e.winners >= Number(winners)) && (!time || dueWithin(e, Number(time))) &&
        (!term || [e.host, e.title, e.steps, e.prize, e.source, e.platform, e.details, e.memo].join(' ').toLowerCase().replaceAll(' ', '').includes(term)));
    const when = (e) => (e.end || '9999') + 'T' + (endTime(e) || '23:59');
    if (ui.sort === 'end') {
        const seen = new Set(), repeats = new Set();
        for (const e of rows) {
            if (seen.has(e.group))
                repeats.add(e.id);
            seen.add(e.group);
        }
        rows.sort((a, b) => when(a).localeCompare(when(b)) || Number(repeats.has(a.id)) - Number(repeats.has(b.id)) || b.winners - a.winners);
    }
    if (ui.sort === 'newest')
        rows.sort((a, b) => b.created.localeCompare(a.created));
    if (ui.sort === 'most')
        rows.sort((a, b) => b.winners - a.winners);
    if (ui.sort === 'estimate') {
        const scores = new Map(rows.map(e => [e, predictDraw(e)?.probability ?? -1]));
        rows.sort((a, b) => (scores.get(b) ?? -1) - (scores.get(a) ?? -1) || when(a).localeCompare(when(b)));
    }
    if (ui.sort === 'applied')
        rows.sort((a, b) => b.applied.localeCompare(a.applied));
    if (ui.sort === 'result')
        rows.sort((a, b) => (a.announcement || '9999').localeCompare(b.announcement || '9999'));
    return rows;
}
function opts(items, selected) {
    return items.map(v => { const [key, label] = Array.isArray(v) ? v : [v, v]; return `<option value="${esc(key)}" ${selected === key ? 'selected' : ''}>${esc(label)}</option>`; }).join('');
}
function filterLabel(key, val) {
    if (key === 'sns')
        return val === 'no' ? 'SNS 없이' : 'SNS 참여';
    if (key === 'winners')
        return val + '명 이상';
    if (key === 'time')
        return val + '일 이내 마감';
    return val;
}
function list() {
    const items = filtered();
    const pages = Math.ceil(items.length / pageSize);
    ui.page = Math.max(1, Math.min(ui.page, pages));
    const start = (ui.page - 1) * pageSize;
    const names = { home: ui.query ? '검색 결과' : '이벤트 목록', mine: '내 이벤트', calendar: byDate(ui.day) + ' 일정' };
    $('#listTitle').textContent = dateScopes[ui.tab] ? dateScopes[ui.tab].label + ' 마감' : names[ui.view];
    $('#count').textContent = String(items.length);
    const mine = ui.view === 'mine';
    $('#mineFilter').hidden = !mine;
    if (mine)
        $('#mineStatus').innerHTML = opts(availableStates(ui.tab), ui.mineStatus);
    $('#tabs').innerHTML = tabs().map(([key, label]) => {
        const scope = mine ? mineScopes[key] : key === '2027' ? dateScopes[key].matches : null;
        const count = scope ? `<span class="scopeCount">${data.events.filter(scope).length}</span>` : '';
        return `<button data-tab="${key}" aria-pressed="${key === ui.tab}">${label}${count}</button>`;
    }).join('');
    const sorts = [['end', '마감 임박순'], ['newest', '최신 등록순'], ['most', '당첨 인원순'], ['result', '발표일순']];
    sorts.push(['estimate', '내 예상 확률순']);
    if (mine)
        sorts.unshift(['applied', '응모 최신순']);
    if (ui.query)
        sorts.unshift(['rank', '관련도순']);
    $('#sort').innerHTML = opts(sorts, ui.sort);
    const filters = Object.entries(ui.filter).filter(([, val]) => val);
    $('#filterCount').textContent = filters.length ? String(filters.length) : '';
    $('#filterBtn').classList.toggle('selected', !!filters.length);
    $('#appliedFilters').innerHTML = filters.map(([key, val]) => `<button class="chip" data-clear="${key}">${esc(filterLabel(key, val))}${icon('x', 14)}</button>`).join('');
    const hints = { all: '책갈피로 보관하거나 응모 완료로 표시한 이벤트가 여기에 모입니다.',
        saved: '책갈피를 눌러 관심 있는 이벤트를 담아보세요.', entered: '응모 완료로 표시하면 여기에 기록됩니다.' };
    const empty = ui.busy ? '공개 이벤트를 불러오고 있습니다.' : ui.view === 'calendar' ? '이 날짜에 해당하는 일정이 없습니다.' :
        mine && !filters.length && !ui.mineStatus && !keyword.value.trim() ? hints[ui.tab] : '조건에 맞는 이벤트가 없습니다.';
    $('#results').innerHTML = items.length ? `<div class="columns"><span></span><span>이벤트 · 경품</span><span>참여 방식</span><span>당첨 인원</span><span>마감일</span><span>응모 관리</span></div>` +
        items.slice(start, start + pageSize).map(row).join('') : `<div class="empty">${icon('gift', 32)}${empty}<button class="outline" data-nav="home">전체 목록 보기</button></div>`;
    let nums = '';
    const first = Math.max(1, Math.min(pages - 4, ui.page - 2));
    for (let n = first; n <= Math.min(pages, first + 4); n++)
        nums += `<button class="${n === ui.page ? 'active' : ''}" data-page="${n}">${n}</button>`;
    $('#pages').innerHTML = pages < 2 ? '' : `<button data-page="${ui.page - 1}" ${ui.page === 1 ? 'disabled' : ''} aria-label="이전 페이지">${icon('left')}</button>${nums}<button data-page="${ui.page + 1}" ${ui.page === pages ? 'disabled' : ''} aria-label="다음 페이지">${icon('right')}</button>`;
}
const preview = $('#dayPreview');
let previewDay = null, previewTimer;
function hidePreview() {
    clearTimeout(previewTimer);
    previewDay?.removeAttribute('aria-controls');
    previewDay = null;
    preview.hidden = true;
}
function leavePreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(hidePreview, 140);
}
function previewRow(e, announcement) {
    const state = e.state === 'open' ? (e.saved ? '보관함' : '') : labels[e.state];
    const kind = announcement ? '발표' : e.closed ? '마감됨' : '마감';
    return `<button class="previewEvent" data-action="detail" data-id="${esc(e.id)}" aria-haspopup="dialog">
    <span class="previewKind ${announcement ? 'result' : ''}">${kind}</span>
    <span class="previewInfo"><b class="organizer">${esc(e.host)}</b>${state ? `<small>${state}</small>` : ''}
      <span>${esc(e.title)}</span></span>${icon('right', 14)}</button>`;
}
function showPreview(button, ends, results) {
    hidePreview();
    if (!button.isConnected || modal.open || (!ends.length && !results.length))
        return;
    const day = button.dataset.day;
    if (!day)
        return;
    const caption = [ends.length && '마감 ' + ends.length, results.length && '발표 ' + results.length].filter(Boolean).join(' · ');
    // Keep announcements visible even on dates with many deadlines.
    preview.innerHTML = `<div class="previewHead"><strong>${Number(day.slice(5, 7))}월 ${Number(day.slice(8))}일</strong>
    <span>${caption}</span><button data-day="${day}">전체 보기 ${icon('right', 14)}</button></div>
    <div class="previewList">${results.map(e => previewRow(e, true)).join('')}${ends.map(e => previewRow(e, false)).join('')}</div>`;
    previewDay = button;
    button.setAttribute('aria-controls', preview.id);
    const rect = button.getBoundingClientRect(), margin = 10, gap = 2;
    const above = rect.top - margin - gap, below = innerHeight - rect.bottom - margin - gap;
    preview.hidden = false;
    preview.style.maxHeight = Math.min(360, Math.max(above, below)) + 'px';
    const { width, height } = preview.getBoundingClientRect();
    const left = Math.min(document.documentElement.clientWidth - width - margin, rect.left + (rect.width - width) / 2);
    preview.style.left = Math.max(margin, left) + 'px';
    preview.style.top = (below >= height || below >= above ? rect.bottom + gap : rect.top - gap - height) + 'px';
}
function bindPreview(button, ends, results) {
    const show = () => showPreview(button, ends, results);
    button.onpointerenter = ev => {
        if (ev.pointerType === 'touch')
            return;
        clearTimeout(previewTimer);
        if (previewDay === button)
            return;
        hidePreview();
        previewTimer = setTimeout(show, 120);
    };
    button.onpointerleave = leavePreview;
    button.onfocus = () => { if (button.matches(':focus-visible'))
        show(); };
    button.onblur = checkPreviewExit;
    button.onkeydown = ev => {
        if (ev.key === 'ArrowDown' && previewDay === button) {
            ev.preventDefault();
            preview.querySelector('button')?.focus();
        }
    };
}
preview.onpointerenter = () => clearTimeout(previewTimer);
preview.onpointerleave = leavePreview;
function checkPreviewExit(ev) {
    if (!(ev.relatedTarget instanceof Node) || !preview.contains(ev.relatedTarget))
        hidePreview();
}
preview.addEventListener('focusout', checkPreviewExit);
document.addEventListener('keydown', ev => {
    if (ev.key === 'Escape' && previewDay) {
        if (preview.contains(document.activeElement))
            previewDay.focus({ preventScroll: true });
        hidePreview();
    }
});
window.addEventListener('scroll', hidePreview, { passive: true });
window.addEventListener('resize', hidePreview);
window.addEventListener('blur', hidePreview);
function calendar() {
    const month = new Date(ui.month + '-01T00:00:00Z'), year = month.getUTCFullYear(), m = month.getUTCMonth();
    const days = new Date(Date.UTC(year, m + 1, 0)).getUTCDate();
    let html = '<div class="calHead"><button class="icon" data-month="-1" aria-label="이전 달">' + icon('left') + '</button><h2>' + year + '년 ' + (m + 1) + '월</h2><button class="icon" data-month="1" aria-label="다음 달">' + icon('right') + '</button><button class="outline" data-month="0">오늘</button></div>';
    html += '<div class="week">' + Array.from('일월화수목금토').map(d => '<b>' + d + '</b>').join('') + '<span></span>'.repeat(month.getUTCDay());
    const schedule = new Map();
    function add(day, kind, e) {
        if (!day.startsWith(ui.month + '-'))
            return;
        const slot = schedule.get(day) ?? { ends: [], results: [] };
        slot[kind].push(e);
        schedule.set(day, slot);
    }
    for (const e of data.events) {
        add(e.end, 'ends', e);
        if (e.state !== 'open')
            add(e.announcement, 'results', e);
    }
    for (let i = 1; i <= days; i++) {
        const day = ui.month + '-' + String(i).padStart(2, '0');
        const slot = schedule.get(day), end = slot?.ends.length, announce = slot?.results.length;
        html += `<button class="${day === data.today ? 'now' : ''}" data-day="${day}" aria-pressed="${ui.day === day}"><b>${i}</b>${end ? '<small>마감 ' + end + '</small>' : ''}${announce ? '<small class="prize">발표 ' + announce + '</small>' : ''}</button>`;
    }
    $('#calendar').innerHTML = html + '</div>';
    $('#calendar').querySelectorAll('[data-day]').forEach(button => {
        const slot = schedule.get(button.dataset.day || '');
        if (slot)
            bindPreview(button, slot.ends, slot.results);
    });
}
const insights = WinInsights.create($('#insights'), {
    error: toast,
    edit: e => details(e),
    save: async (e, counts) => {
        await api('draw', { id: e.id, end: e.end, listed: e.winners, ...counts });
        await load();
        toast(counts.clear ? '인원 설정을 지웠습니다.' : '추첨 인원을 저장했습니다.');
    },
    add: () => edit()
});
function render() {
    hidePreview();
    const unread = data.events.filter(e => e.unread).length;
    $('#badge').hidden = !unread;
    $('#badge').textContent = unread > 99 ? '99+' : String(unread);
    $('.bell').setAttribute('aria-label', unread ? `알림함 · 안 읽은 알림 ${unread}건` : '알림함');
    document.querySelectorAll('nav button').forEach(el => el.classList.toggle('active', ui.view === el.dataset.nav));
    $('#hero').hidden = ui.view !== 'home';
    $('#stats').hidden = ui.view !== 'home' || !!ui.query;
    $('#calendar').hidden = ui.view !== 'calendar';
    $('#listing').hidden = ['agent', 'insights'].includes(ui.view);
    $('#agent').hidden = ui.view !== 'agent';
    $('#insights').hidden = ui.view !== 'insights';
    if (ui.view === 'insights') {
        $('#response').hidden = true;
        insights.update(data.events, data.today);
        return;
    }
    if (ui.view === 'agent') {
        $('#response').hidden = true;
        renderAgent();
        return;
    }
    $('#response').hidden = !ui.query;
    if (ui.view === 'calendar')
        calendar();
    if (ui.query)
        showAnswer();
    const stamp = data.feeds.map(x => x.fetched).filter(Boolean).sort().pop();
    $('#syncTime').textContent = ui.busy ? '수집 중…' : stamp ? collectedAt(stamp) + ' 업데이트' : '목록 새로고침';
    $('.refresh').disabled = ui.busy;
    const errors = data.feeds.filter(f => f.error);
    $('#warning').hidden = !errors.length && !data.socialError;
    $('#warning').textContent = [data.socialError, ...errors.map(f => f.source + ' · ' + f.error)].filter(Boolean).join(' ');
    snsAsk();
    counters();
    list();
}
function syncViewLink() {
    let hash = '';
    if (ui.view === 'insights')
        hash = '#insights';
    if (ui.view === 'agent' || ui.view === 'calendar')
        hash = '#' + ui.view;
    if (ui.view === 'agent' && agentView.tab === 'lookup')
        hash = '#agent/web';
    if (ui.view === 'agent' && agentView.tab === 'forms')
        hash = '#agent/forms';
    if (ui.view === 'home' && dateScopes[ui.tab])
        hash = '#' + ui.tab;
    if (ui.view === 'mine') {
        hash = '#mine';
        if (ui.tab !== 'all' || ui.mineStatus)
            hash += '/' + ui.tab;
        if (ui.mineStatus)
            hash += '/' + ui.mineStatus;
    }
    if (hash !== location.hash && (hash || /^#(agent|calendar|insights|mine|saved|history|90days|2027)(\/|$)/.test(location.hash))) {
        history.replaceState(null, '', location.pathname + location.search + hash);
    }
}
function go(view = 'home', tab = '', query = null, mineStatus = '') {
    if (view === 'agent')
        checkAgentModel();
    Object.assign(ui, { view, tab, query, mineStatus, filter: blank(), page: 1, day: data.today, month: data.today.slice(0, 7),
        sort: query ? 'rank' : view === 'mine' && tab === 'entered' ? 'applied' : 'end' });
    ui.tab = tab || tabs()[0][0];
    syncViewLink();
    keyword.value = '';
    questionInput.value = query?.text || '';
    render();
    window.scrollTo(0, 0);
}
async function load() {
    data = await api('data');
    predictDraw = WinInsights.estimates(data.events, data.today);
    render();
}
async function refresh(auto = false) {
    if (ui.busy)
        return;
    ui.busy = true;
    render();
    try {
        const { changes, failed, updated, partial } = await api('refresh', { auto });
        await load();
        const added = Object.values(changes).reduce((a, b) => a + b, 0);
        const count = Object.keys(changes).length;
        const changed = Object.values(updated).reduce((a, b) => a + b, 0);
        if (!auto || added || changed)
            toast(!count && !failed.length ? '최근에 수집했어요. 1분 후 다시 시도하세요.' :
                `${count}곳 수집 · 신규 ${added}건 · 변경 ${changed}건` +
                    (partial.length ? ' · 일부 수집 ' + partial.length + '곳' : '') + (failed.length ? ' · 실패 ' + failed.length + '곳' : ''));
    }
    finally {
        ui.busy = false;
        render();
    }
}
const collectedAt = (stamp) => stamp ? (stamp.startsWith(data.today) ? '오늘' : byDate(stamp.slice(0, 10))) + ' ' + stamp.slice(11, 16) : '수집 전';
function alerts() {
    const items = data.events.filter(e => e.alert).sort((a, b) => (b.alert ?? 0) - (a.alert ?? 0));
    const unread = items.filter(e => e.unread);
    const recent = items.filter(e => !e.unread).slice(0, 30);
    const last = data.status.completed;
    const line = (e) => `<button class="alertItem" data-id="${e.id}" data-action="detail">
    ${art(e)}<span class="desc"><strong>${watchMatch(e) ? '<b class="fresh">관심</b>' : ''}${esc(e.title)}</strong>
    <small>${esc(e.source)} · ${collectedAt(e.created)}</small></span>
    <span class="alertEnd">${e.closed ? '마감' : e.days === 0 ? '오늘 마감' : e.end ? byDate(e.end) + ' 마감' : '미정'}</span>
    ${icon('right', 15)}</button>`;
    dialog('알림함', `<div class="inbox">
    <div class="summary">${icon('refresh', 16)} ${last ? collectedAt(last) + ' 수집 · 새 이벤트 ' + data.status.added + '건' : '수집을 기다리고 있어요.'}</div>
    <div class="inboxHead"><h3>안 읽은 알림 <b>${unread.length}</b></h3>
      <button data-social="watch">관심 키워드</button>
      ${unread.length ? `<button data-action="readAll" data-through="${items[0].alert}">${icon('check', 16)}모두 읽음</button>` : ''}</div>
    ${unread.length ? unread.map(line).join('') : '<p>새 이벤트가 수집되면 여기에 표시돼요.</p>'}
    ${recent.length ? '<h3>최근 읽은 알림</h3>' + recent.map(line).join('') : ''}
  </div>`, 'wide greenDialog');
}
function dialog(title, body, cls = '') {
    hidePreview();
    modal.className = cls;
    modal.innerHTML = `<div class="dialogTop"><h2 id="dialogTitle">${esc(title)}</h2><button class="icon" data-action="close" aria-label="닫기">${icon('x', 22)}</button></div>${body}`;
    if (!modal.open)
        modal.showModal();
    modal.scrollTop = 0;
}
function filters() {
    const f = ui.filter;
    const select = (key, label, items) => `<label>${label}<select name="${key}">${opts([['', '전체'], ...items], f[key])}</select></label>`;
    dialog('상세 필터', `<form id="filters" class="form">
    ${select('source', '수집처', [...data.feeds.map(f => f.source), '직접 등록'])}
    ${select('method', '참여 방식', data.methods)}
    ${select('sns', '소셜 미디어', [['no', 'SNS 없이 참여'], ['yes', 'SNS 참여']])}
    ${select('winners', '당첨 인원', ['10', '50', '100', '500'].map(v => [v, v + '명 이상']))}
    ${select('time', '마감일', ['1', '3', '7', '30', '90'].map(v => [v, v + '일 이내 마감']))}
    <div class="bottom"><button class="outline" type="button" data-action="reset">초기화</button><button class="primary">필터 적용</button></div></form>`);
}
function details(e) {
    const info = (key, value) => value ? `<dt>${key}</dt><dd>${esc(value)}</dd>` : '';
    const similar = group(e);
    const manual = e.source === '직접 등록';
    const target = directLink(e);
    const steps = e.steps.split(/\s*→\s*|\n+/).map(s => s.trim()).filter(Boolean);
    const due = dueLabel(e, '마감일 미정');
    dialog(!e.closed && e.state === 'open' && target ? '응모하기' : '이벤트 상세', `<div class="detail">
    <div class="entryHero">
      <div class="heading"><div><small>${esc(e.host)}</small><h3>${esc(e.title)}</h3></div>${bookmark(e)}</div>
      <div class="entryMeta"><b>${icon('clock', 15)}${due}</b>${e.end ? `<span>${byDate(e.end, true)} ${endTime(e)}</span>` : ''}${PlatformIcons.tags(e)}
        ${e.winners ? `<span>당첨 ${e.winners.toLocaleString()}명</span>` : ''}</div>
    </div>
    ${SurveyDraft.panel(e)}
    ${AutoEntry.panel(e)}
    ${entryPanel(e)}
    <button type="button" class="drawShortcut" data-action="draw" data-id="${e.id}">${icon('chart')} 당첨 확률 계산${e.applicants ? ' · ' + WinInsights.percent(WinInsights.chance(e)) : ''}</button>
    ${WinInsights.explanation(predictDraw(e))}
    ${e.applicantsEstimate && e.applicants ? `<p class="drawNote">응모자 수는 ${esc(e.applicantsEstimate)} ${e.applicants.toLocaleString()}로 추정했어요. 실제 인원을 알면 당첨 확률 계산에서 고쳐 주세요.</p>` : ''}
    ${e.analysis ? agentSummary(e) : ''}
    ${similar.length ? `<section class="notice">${e.samePost ? '같은 인스타그램 게시물을 가리키는 공지가 있습니다.' : '주최사와 마감일, 인원이 같은 공지가 있습니다.'} 중복 응모 여부를 확인하세요.
    ${similar.map(s => `<button data-action="detail" data-id="${s.id}">${esc(s.title)} · ${labels[s.state]} ${icon('right', 14)}</button>`).join('')}</section>` : ''}
    ${steps.length ? `<section class="entrySteps"><h3>응모 방법</h3><ol>${steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol></section>` : ''}
    <dl>${info('경품', e.prize)}${info('참여 방식', e.platform + ' · ' + e.method)}${info('발표일', byDate(e.announcement, true))}
    ${info('공지 내용', e.details)}${info('발표 안내', e.result !== e.announcement ? e.result : '')}
    ${info('해시태그', e.foundTags?.length ? e.foundTags.map(t => '#' + t).join(' ') + '에서 발견' + (e.hostCheck === 'verified' ? ' · 공식 계정 게시물 확인' : e.hostCheck === 'guess' ? ' · 주최 계정은 본문으로 추정' : '') + (e.regrams ? ` · 참여 글 ${e.regrams}개` : '') : '')}
    <dt>출처</dt><dd>${e.url ? externalLink(e.url, e.source + ' · ' + new URL(e.url).hostname) : esc(e.source)}</dd>
    ${info('응모 기록', e.applied ? byDate(e.applied.slice(0, 10), true) + ' ' + e.applied.slice(11, 16) : '')}</dl>
    ${checklist(e)}
    <form class="form" id="record" data-id="${e.id}"><label>응모 상태<select name="state">${opts(Object.entries(labels), e.state)}</select></label>
    <label>개인 메모<textarea name="memo" maxlength="2000" rows="2" placeholder="응모 계정, 수령 여부 등을 메모하세요.">${esc(e.memo)}</textarea></label>
    <div class="bottom"><button class="outline" type="button" data-action="close">닫기</button><button class="primary">기록 저장</button></div></form>
    ${manual ? `<div class="modify"><button data-action="edit" data-id="${e.id}">이벤트 수정</button><button class="alert" data-id="${e.id}" data-action="delete">삭제</button></div>` : ''}</div>`, 'wide greenDialog');
    SurveyDraft.bind(e);
    AutoEntry.bind(e);
}
function edit(e = {}) {
    function input(key, label, placeholder = '', type = 'text', extra = '') {
        return `<label>${label}<input name="${key}" value="${esc(e[key])}" placeholder="${placeholder}" type="${type}" ${extra}></label>`;
    }
    dialog(e.id ? '이벤트 수정' : '이벤트 추가', `<form class="form" id="edit" data-id="${e.id || ''}">
    ${!e.id && !e.url ? '<button type="button" data-social="link" class="outline">SNS 게시물에서 추가</button>' : ''}
    ${input('title', '이벤트명 *', '예: 연말 만족도 조사', 'text', 'required maxlength="200"')}
    ${input('url', '원문 링크', 'https://', 'url', 'maxlength="2048"')}
    <div class="two">${input('host', '주최사', '기관 또는 브랜드')}${input('platform', '참여 사이트', '웹사이트, 인스타그램 등')}</div>
    ${input('prize', '경품', '예: 아메리카노 1잔', 'text', 'maxlength="500"')}
    <div class="two">${input('end', '마감일', '', 'date')}${input('announcement', '발표일', '', 'date')}</div>
    <div class="two"><label>참여 방식<select name="method">${opts(data.methods, e.method || '기타')}</select></label>${input('winners', '당첨 인원', '미정', 'number', 'min="0" max="99999999"')}</div>
    <label class="checkbox"><input type="checkbox" name="sns" ${e.sns ? 'checked' : ''}>SNS 계정이 필요해요</label>
    <label>참여 방법과 공지 본문<textarea rows="4" name="steps" maxlength="12000" placeholder="응모 조건과 유의사항을 붙여 넣으면 AI 검색에 활용됩니다.">${esc(e.steps)}</textarea></label>
    <div class="bottom"><button type="button" class="outline" data-action="close">취소</button><button class="primary">이벤트 저장</button></div></form>`, 'wide');
}
async function settings() {
    dialog('설정 및 데이터', `<div class="settings"><h3>공개 이벤트 수집</h3>
    <p>${data.status.scheduled ? '최근 예약 실행 · ' + collectedAt(data.status.scheduled) + '<br>' : '아직 예약 실행 기록이 없습니다.<br>'}Windows 예약 작업은 로그인할 때와 매시 5분에 실행됩니다. 화면을 열 때도 마지막 시도에서 1시간이 지난 사이트를 갱신합니다.</p>
    <button class="outline" data-action="alerts">${icon('bell', 16)}알림함 열기</button>
    <p>공개 목록을 사이트별로 최대 10페이지까지 확인해요. 딸깍에서는 목록과 별도로 상세 공지 최대 10건을 읽어 응모 폼을 찾아요. 새 공지만 알림함에 추가하고, 변경된 공지는 응모 기록을 유지하며 갱신해요. 수동 수집은 사이트별 1분 간격으로 가능합니다.</p>
    ${data.feeds.map(f => `<div class="feed"><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.source)} ${icon('external', 14)}</a><small>${f.fetched ? f.fetched.slice(0, 16).replace('T', ' ') + (f.pages ? ' · ' + f.pages + '페이지' : '') + ' · ' + f.size + '건' + (f.updated ? ' · 변경 ' + f.updated + '건' : '') : '수집 전'}</small></div>`).join('')}
    <h3>SNS 연결</h3><p>${data.login ? esc(data.login) + ' 로그인 사용 중' : '이 PC 전용'} · 예약 수집 계정 ${data.socialFeeds.length}개</p>
    <button class="outline" data-social="setup">계정과 확장 프로그램 설정</button>
    <h3>AI 요약</h3><p id="model">AI 연결 확인 중…</p>
    <button class="aiSwitch" data-action="autoAI" role="switch" aria-checked="false">검색할 때 AI 자동 요약<span></span></button>
    <p>검색한 상위 공지 2건과 질문만 ${aiTarget()}에 보냅니다. 메모는 포함하지 않습니다. 응모와 발표 확인은 원문에서 직접 진행하세요.</p>
    <h3>자동 응모</h3><p>선택한 이벤트의 구글폼을 내 정보로 채워 열어요. 기본은 제출 전 확인입니다.</p>
    <button class="outline" data-action="autoEntry">내 정보와 응모 기록</button>
    <h3>내 데이터</h3><p>등록된 이벤트 ${data.events.length}건과 개인 기록은 이 PC의 SQLite 파일에 저장됩니다.</p>
    <button class="outline" data-action="export">${icon('download')} 전체 기록 내보내기 (.json)</button></div>`, 'greenDialog');
    syncAiSwitches();
    const model = await api('model');
    const status = document.querySelector('#model');
    if (status)
        status.textContent = model.ready ? (model.backend === 'local' ? '연결됨 · ' : '사용 중 · ') + model.label : 'Ollama에서 qwen3:4b를 실행하면 AI 요약을 사용할 수 있습니다.';
}
function exportData() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'LuckBunny-' + data.today + '.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
}
function showAnswer() {
    const q = ui.query;
    if (!q)
        return;
    const rows = (q.refs || q.ids).slice(0, 2).map(eventById).filter(e => e !== undefined);
    const msg = rows.length ? rows.map((e, i) => {
        const date = q.text.includes('발표') ? '발표 ' + (e.announcement || e.result || '미정') : '마감 ' + byDate(e.end);
        const text = /자격|주의|제한/.test(q.text) && e.details ? e.details : e.steps || e.method;
        return `[${i + 1}] ${e.host} · ${e.title} (${date}) — ${text.slice(0, 125)}${text.length > 125 ? '…' : ''}`;
    }).join('\n') : '일치하는 자료가 없습니다. 경품명이나 참여 방식으로 다시 검색해 보세요.';
    $('#response').innerHTML = `<div class="titlebar"><h3>${icon('sparkles')} ${q.answer ? 'AI 요약' : '공지 검색'} · ${esc(q.text)}</h3><button class="icon" data-nav="home" aria-label="검색 종료">${icon('x')}</button></div>
    <p>${esc(q.answer || msg)}</p><div class="sources">${rows.map((e, i) => `<button class="chip" data-action="detail" data-id="${e.id}">[${i + 1}] ${esc(e.host)} ${icon('right', 14)}</button>`).join('')}
    ${!q.answer && rows.length ? `<button class="primary" data-action="ai" ${q.loading ? 'disabled' : ''}>${icon('sparkles', 16)}${q.loading ? 'AI 요약 중…' : 'AI로 요약하기'}</button>` : ''}</div>
    ${q.note ? '<small>' + esc(q.note) + '</small>' : ''}`;
}
let serial = 0;
async function search(text) {
    if (!text.trim())
        return;
    const ticket = ++serial;
    const { ids } = await api('search', { question: text });
    if (ticket !== serial)
        return;
    go('home', 'all', { text, ids });
    if (autoAI && ids.length)
        await generate();
}
async function generate() {
    const q = ui.query;
    if (!q || q.loading)
        return;
    q.loading = true;
    q.note = 'AI가 공지를 읽는 동안 아래 목록을 이용할 수 있습니다.';
    showAnswer();
    const started = performance.now();
    const timer = setInterval(() => {
        const label = document.querySelector('#response [data-action="ai"]');
        if (ui.query === q && label)
            label.textContent = 'AI 요약 중 · ' + Math.floor((performance.now() - started) / 1000) + '초';
    }, 1000);
    try {
        const out = await api('answer', { question: q.text });
        q.answer = out.answer;
        q.refs = out.refs;
        const messages = {
            cached: '같은 질문과 공지의 이전 요약입니다. 응모 전 원문을 확인하세요.',
            generated: out.model + ' · 응모 전 원문을 확인하세요.',
            busy: '이전 요약을 생성 중입니다. 잠시 후 다시 시도하세요.',
            offline: 'Ollama 또는 qwen3:4b를 찾지 못했습니다. 공지 검색은 계속 이용할 수 있습니다.',
            invalid: '답변의 출처를 확인하지 못해 공지 내용을 보여드립니다.',
            empty: '일치하는 공지가 없습니다. 다시 검색해 보세요.'
        };
        q.note = messages[out.status] || 'AI 요약에 실패해 공지 내용을 보여드립니다.';
    }
    catch (e) {
        q.note = 'AI 요약에 실패했습니다. 공지 내용은 계속 볼 수 있습니다.';
    }
    finally {
        clearInterval(timer);
        q.loading = false;
        if (ui.query === q)
            showAnswer();
    }
}
async function mark(id, fields) {
    await api('mark', { id, ...fields });
    await load();
    if (modal.open && modal.querySelector('#record')?.dataset.id === id && 'saved' in fields) {
        const bookmarkButton = modal.querySelector('.save');
        if (bookmarkButton)
            bookmarkButton.outerHTML = bookmark(requireEvent(id));
    }
}
async function click(event) {
    if (!data || !(event.target instanceof Element))
        return;
    const btn = event.target.closest('button');
    const hit = btn || event.target.closest('[data-row]');
    if (!hit || event.target.closest('a'))
        return;
    const d = hit.dataset;
    const id = d.id || d.row;
    if (d.nav)
        go(d.nav);
    else if (d.action === 'autoEntry')
        await AutoEntry.settings();
    else if (d.action === 'results')
        ResultCheck.show();
    else if (d.action === 'draw') {
        modal.close();
        go('insights');
        insights.select(requireEvent(id).id);
    }
    else if (d.agent && btn)
        await agentAction(d, btn);
    else if (d.action === 'editLink') {
        details(requireEvent(id));
        const editor = modal.querySelector('.linkEditor');
        if (editor) {
            editor.open = true;
            editor.querySelector('input')?.focus();
        }
    }
    else if (d.action === 'resetLink' && btn?.form)
        await saveDestination(btn.form, '');
    else if (d.social)
        socialPanel(d.social);
    else if (d.action === 'snsAskLater') {
        try {
            localStorage.setItem('luckyDesk.snsAsk', askKey());
        }
        catch { /* Shown again next time. */ }
        $('#snsAsk').hidden = true;
    }
    else if (d.action === 'logout') {
        await api('logout', {});
        history.replaceState(null, '', '/');
        location.reload();
    }
    else if (d.action === 'watchResults') {
        modal.close();
        go();
        ui.filter.watch = '관심 키워드';
        ui.sort = 'newest';
        list();
        $('#listing').scrollIntoView();
    }
    else if (d.action === 'alerts')
        alerts();
    else if (d.action === 'readAll') {
        await api('read', { through: Number(d.through) });
        await load();
        if (modal.open && modal.querySelector('.inbox'))
            alerts();
    }
    else if (d.action === 'sites')
        sites();
    else if (d.feed) {
        modal.close();
        go();
        ui.filter.source = d.feed;
        list();
        $('#listing').scrollIntoView();
    }
    else if (d.stat === 'won' || d.stat === 'entered')
        go('mine', 'entered', null, d.stat === 'won' ? 'won' : '');
    else if (d.stat)
        go('home', d.stat);
    else if (d.tab) {
        if (ui.view === 'mine' && d.tab !== ui.tab) {
            ui.mineStatus = '';
            if (d.tab === 'entered' && ui.sort === 'end')
                ui.sort = 'applied';
            else if (d.tab !== 'entered' && ui.sort === 'applied')
                ui.sort = 'end';
        }
        ui.tab = d.tab;
        ui.page = 1;
        syncViewLink();
        list();
    }
    else if (d.query)
        await search(d.query);
    else if (d.page) {
        ui.page = Number(d.page);
        list();
        $('#listing').scrollIntoView();
    }
    else if (d.clear && Object.hasOwn(ui.filter, d.clear)) {
        ui.filter[d.clear] = '';
        ui.page = 1;
        list();
    }
    else if (d.day) {
        const all = preview.contains(btn);
        hidePreview();
        ui.day = d.day;
        ui.tab = 'all';
        ui.page = 1;
        $('#calendar').querySelectorAll('[data-day]').forEach(day => day.setAttribute('aria-pressed', String(day.dataset.day === ui.day)));
        if (all) {
            ui.filter = blank();
            keyword.value = '';
        }
        list();
        if (all)
            $('#listing').scrollIntoView();
    }
    else if (d.month) {
        const dt = new Date(ui.month + '-01T00:00:00Z');
        dt.setUTCMonth(dt.getUTCMonth() + Number(d.month));
        ui.day = d.month === '0' ? data.today : dt.toISOString().slice(0, 10);
        ui.month = ui.day.slice(0, 7);
        ui.page = 1;
        render();
    }
    else if (d.action === 'save') {
        const e = requireEvent(id);
        await mark(e.id, { saved: !e.saved });
        toast(e.saved ? '보관함에서 뺐습니다.' : '보관함에 담았습니다.');
    }
    else if (d.action === 'done') {
        await mark(requireEvent(id).id, { state: 'entered' });
        toast('응모 완료로 기록했습니다. 상세 화면에서 변경할 수 있습니다.');
    }
    else if (d.action === 'detail' || d.row) {
        const e = requireEvent(id);
        details(e);
        if (e.unread) {
            await api('read', { id: e.id });
            await load();
        }
    }
    else if (d.action === 'create')
        edit();
    else if (d.action === 'edit')
        edit(requireEvent(id));
    else if (d.action === 'close')
        modal.close();
    else if (d.action === 'filters')
        filters();
    else if (d.action === 'reset') {
        ui.filter = blank();
        modal.close();
        ui.page = 1;
        list();
    }
    else if (d.action === 'settings')
        await settings();
    else if (d.action === 'export')
        exportData();
    else if (d.action === 'refresh')
        await refresh();
    else if (d.action === 'ai')
        await generate();
    else if (d.action === 'autoAI')
        toggleAutoAI();
    else if (d.action === 'delete') {
        const e = requireEvent(id);
        dialog('이벤트 삭제', `<div class="form"><p>‘${esc(e.title)}’ 이벤트와 응모 기록을 삭제할까요?</p><div class="bottom"><button class="outline" data-id="${id}" data-action="detail">취소</button><button class="danger" data-id="${id}" data-action="remove">삭제</button></div></div>`);
    }
    else if (d.action === 'remove') {
        await api('delete', { id });
        modal.close();
        await load();
        toast('삭제했습니다.');
    }
}
async function saveDestination(form, url) {
    const { id, end } = form.dataset;
    await api('destination', { id, end, url });
    await load();
    // Updating only the button area keeps an unsaved memo and status untouched.
    if (form.isConnected) {
        const panel = form.closest('.entryLink');
        if (panel)
            panel.outerHTML = entryPanel(requireEvent(id));
        modal.querySelector('.entryLink a')?.focus();
    }
    toast(url ? '바로가기를 저장했습니다.' : '기본 링크로 복원했습니다.');
}
async function submit(form) {
    const fields = {};
    for (const [name, value] of new FormData(form)) {
        if (typeof value === 'string')
            fields[name] = value;
    }
    const id = form.dataset.id;
    if (form.id === 'ask')
        await search(questionInput.value.trim());
    else if (form.id === 'destination')
        await saveDestination(form, fields.url);
    else if (form.id === 'socialLink')
        edit(await api('clip', { url: fields.url, text: fields.text }));
    else if (form.id === 'watch') {
        const terms = fields.terms.split(',').map(s => s.trim()).filter(Boolean);
        await api('watch', { terms });
        await load();
        socialPanel('watch', '관심 키워드를 저장했습니다.');
    }
    else if (form.id === 'filters') {
        ui.filter = { ...blank(), ...fields };
        ui.page = 1;
        modal.close();
        list();
    }
    else if (form.id === 'record') {
        await mark(requireEvent(id).id, fields);
        modal.close();
        toast('기록을 저장했습니다.');
    }
    else if (form.id === 'edit') {
        const result = await api('save', { ...fields, id, sns: fields.sns === 'on' });
        modal.close();
        await load();
        if (ui.view !== 'insights')
            go('home', 'manual');
        details(requireEvent(result.id));
        toast('저장했습니다.');
    }
}
document.addEventListener('click', ev => click(ev).catch(error));
document.addEventListener('submit', ev => {
    ev.preventDefault();
    const form = ev.target;
    if (!data || !(form instanceof HTMLFormElement))
        return;
    form.querySelector('.error')?.remove();
    submit(form).catch((e) => {
        if (form.id === 'ask')
            return error(e);
        const p = document.createElement('p');
        p.className = 'error';
        p.textContent = errorMessage(e);
        form.querySelector('.bottom')?.before(p);
    });
});
modal.addEventListener('click', ev => {
    if (ev.target === modal) {
        const b = modal.getBoundingClientRect();
        if (ev.clientX < b.left || ev.clientX > b.right || ev.clientY < b.top || ev.clientY > b.bottom)
            modal.close();
    }
});
function bindListControls() {
    const mineStatus = $('#mineStatus');
    const sort = $('#sort');
    mineStatus.onchange = () => { ui.mineStatus = mineStatus.value; ui.page = 1; syncViewLink(); list(); };
    keyword.oninput = () => { ui.page = 1; list(); };
    sort.onchange = () => { ui.sort = sort.value; ui.page = 1; list(); };
}
async function checkUpdates() {
    if (document.hidden || modal.open || ui.busy)
        return;
    const last = data.status;
    const current = await api('status');
    if (modal.open || ui.busy || last !== data.status)
        return;
    if (localDate() !== data.today || data.events.some(e => !e.closed && e.until && Date.parse(e.until) <= Date.now()) ||
        JSON.stringify(current) !== JSON.stringify(last)) {
        await load();
        const added = (data.status.latest ?? 0) - (last.latest ?? 0);
        if (added > 0)
            toast(`새 이벤트 ${added}건이 도착했어요. 알림함에서 확인하세요.`);
    }
}
async function start() {
    try {
        autoAI = localStorage.getItem('luckyDesk.autoAI') === 'true';
    }
    catch {
        autoAI = false;
    }
    syncAiSwitches();
    await load();
    bindListControls();
    function openPanel() {
        const [page, section, status] = location.hash.slice(1).split('/');
        if (page === 'mine') {
            const tab = Object.hasOwn(mineScopes, section) ? section : 'all';
            go('mine', tab, null, availableStates(tab).some(([key]) => key === status) ? status : '');
        }
        if (page === 'saved' || page === 'history')
            go('mine', page === 'saved' ? 'saved' : 'entered');
        if (Object.hasOwn(dateScopes, page))
            go('home', page);
        if (!page && (ui.view === 'mine' || ui.view === 'calendar' || ui.view === 'insights' || dateScopes[ui.tab]))
            go('home');
        if (location.hash === '#insights')
            go('insights');
        if (location.hash === '#calendar')
            go('calendar');
        if (location.hash === '#agent')
            go('agent');
        if (location.hash === '#agent/web' || location.hash === '#agent/forms') {
            Object.assign(agentView, { tab: section === 'forms' ? 'forms' : 'lookup', keyword: '', limit: 10 });
            go('agent');
        }
        if (location.hash === '#sites')
            sites();
        if (location.hash === '#alerts')
            alerts();
        if (location.hash === '#sns')
            socialPanel();
        if (location.hash === '#sns/setup')
            socialPanel('setup');
    }
    openPanel();
    window.addEventListener('hashchange', () => { if (!modal.open)
        openPanel(); });
    modal.addEventListener('close', () => {
        if (['#sites', '#alerts', '#sns', '#sns/setup'].includes(location.hash))
            history.replaceState(null, '', location.pathname + location.search);
        checkUpdates().catch(error);
    });
    setInterval(() => checkUpdates().catch(error), 30000);
    document.addEventListener('visibilitychange', () => checkUpdates().catch(error));
    let agentTick = 0;
    setInterval(() => {
        agentTick = (agentTick + 1) % 3;
        if (!agentTick || (data.agent.running && isLinkBatch(data.agent)))
            pollAgent().catch(error);
    }, 1000);
    if (pendingClip)
        await saveCapture();
    if (data.feeds.some(f => !data.socialFeeds.includes(f.source) && (!f.attempted || Date.now() - Date.parse(f.attempted) >= 3600000)))
        await refresh(true);
}
start().catch(error);
