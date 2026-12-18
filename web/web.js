// Generated from src/web/web.ts by npm run build.
'use strict';
function $(selector, root = document) {
    const element = root.querySelector(selector);
    if (!element)
        throw Error('분석 화면에 필요한 요소가 없습니다. ' + selector);
    return element;
}
const { escape: esc, shift, chance, validCount } = WinInsights;
const today = () => new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
const methods = ['설문', '퀴즈', '댓글', '팔로우', '인증', '간편응모', '기타'];
const storage = 'lucky-desk-insights.v1';
const sheet = $('#sheet');
const notice = $('#notice');
let timer;
function notify(message) {
    clearTimeout(timer);
    notice.hidden = false;
    notice.textContent = message;
    timer = window.setTimeout(() => notice.hidden = true, 3500);
}
function examples(date) {
    const names = ['지역 축제 만족도 설문', '오늘의 상식 퀴즈', '나만의 여행지 추천 댓글', '채널 팔로우 이벤트', '걷기 챌린지 인증', '주말 경품 추첨'];
    const hosts = ['초록문화재단', '모아도서관', '여행연구소', '마을소식', '해봄스포츠', '하루마켓'];
    const titles = ['커피 교환권', '도서 상품권', '영화 관람권', '모바일 쿠폰', '편의점 금액권', '베이커리 쿠폰'];
    const items = [];
    function add(i, state, applied, winners, applicants) {
        items.push({ id: 'sample-' + items.length, title: names[i] + ' · ' + titles[(items.length + i) % 6],
            host: hosts[i], method: methods[i], source: ['프리티켓', '이벤트하우스', '딸깍', '직접 등록'][items.length % 4],
            winners, applicants, state, applied });
    }
    for (let i = 0; i < 5; i++)
        add(i, 'entered', shift(date, -i), [20, 5, 10, 30, 50][i], [400, 200, 0, 600, 1000][i] || null);
    add(5, 'open', '', 15, 250);
    [3, 2, 4, 1, 2, 1].forEach((wins, month) => {
        const d = new Date(date.slice(0, 7) + '-01T00:00Z');
        d.setUTCMonth(d.getUTCMonth() - month);
        const start = d.toISOString().slice(0, 10);
        for (let i = 0; i < 10; i++) {
            const day = shift(start, Math.max(0, (month ? 26 : Number(date.slice(8)) - 1) - i * 2));
            add((i * 5 + month) % 6, i < wins ? 'won' : 'lost', day, 10 + (i % 3) * 5, 150 + i * 50);
        }
    });
    return items;
}
let sample = examples(today());
function isRecord(value) {
    return typeof value === 'object' && value !== null && !Array.isArray(value);
}
const text = (v) => typeof v === 'string' ? v.slice(0, 240) : '';
function clean(row) {
    if (!isRecord(row) || typeof row.title !== 'string' || !row.title.trim() ||
        (row.state !== 'open' && row.state !== 'won' && row.state !== 'lost' && row.state !== 'entered') ||
        typeof row.id !== 'string' || !row.id || row.id.length > 120) {
        throw Error('이벤트 이름, ID와 응모 상태를 확인하세요.');
    }
    const applied = text(row.applied).slice(0, 10);
    if (applied && (!/^\d{4}-\d\d-\d\d$/.test(applied) || !Number.isFinite(Date.parse(applied)) || shift(applied, 0) !== applied)) {
        throw Error('응모일을 확인하세요.');
    }
    return {
        id: row.id, title: text(row.title), host: text(row.host), method: text(row.method) || '기타', source: text(row.source) || '직접 등록',
        applied, end: text(row.end), state: row.state, closed: !!row.closed, winners: validCount(row.winners) ? row.winners : 0,
        drawWinners: validCount(row.drawWinners) ? row.drawWinners : null,
        applicants: validCount(row.applicants) && chance(row) !== null ? row.applicants : null
    };
}
let mine = [], demo = true, readFailed = false;
try {
    const stored = localStorage.getItem(storage);
    if (stored !== null) {
        const rows = JSON.parse(stored);
        if (!Array.isArray(rows))
            throw Error('저장된 기록 형식 오류');
        mine = rows.map(clean);
        demo = false;
    }
}
catch {
    readFailed = true;
    notify('브라우저 저장소를 읽지 못했습니다. 기존 데이터는 유지됩니다.');
}
function current() { return demo ? sample : mine; }
function show(reset = false) {
    $('#source').textContent = demo ? '예시 기록을 보고 있어요. 예시 수정은 새로고침하면 초기화됩니다.' : '내 기록을 보고 있어요. 이 브라우저에만 저장됩니다.';
    $('#switch').textContent = demo ? '내 기록 보기' : '예시 보기';
    report.update(current(), today(), reset);
}
function storeMine(rows) {
    if (readFailed)
        throw Error('저장소 접근이 차단됐거나 기존 기록을 읽을 수 없습니다.');
    try {
        localStorage.setItem(storage, JSON.stringify(rows));
    }
    catch {
        throw Error('저장 공간 또는 브라우저 권한을 확인하세요.');
    }
    mine = rows;
}
function replace(row, value) {
    const next = current().flatMap(e => e.id === row.id ? (value ? [value] : []) : [e]);
    if (demo)
        sample = next;
    else
        storeMine(next);
    show();
}
const report = WinInsights.create($('#insights'), {
    demo: () => demo, edit: row => editor(row), add: () => editor(), error: notify,
    save(row, counts) {
        replace(row, { ...row, ...(counts.clear ? { drawWinners: null, applicants: null } : counts) });
        notify(demo ? '예시 계산을 반영했습니다.' : counts.clear ? '저장값을 삭제했습니다.' : '추첨 인원을 저장했습니다.');
    }
});
function form(title, body, commit, button = '저장', remove) {
    sheet.innerHTML = `<h2 id="sheetTitle">${title}</h2><form>${body}<p role="alert"></p>
    <div class="buttons">${remove ? '<button class="delete" type="button">삭제</button>' : ''}
    <button type="button" id="cancel">취소</button><button class="green">${button}</button></div></form>`;
    const editorForm = $('form', sheet);
    const submit = $('.green', editorForm);
    $('#cancel', sheet).onclick = () => sheet.close();
    editorForm.onsubmit = async (ev) => {
        ev.preventDefault();
        submit.disabled = true;
        try {
            await commit(new FormData(editorForm));
            sheet.close();
        }
        catch (err) {
            submit.disabled = false;
            $('[role=alert]', editorForm).textContent = err instanceof Error ? err.message : '기록을 저장하지 못했습니다.';
        }
    };
    if (remove)
        $('.delete', sheet).onclick = () => form('이 응모 기록을 삭제할까요?', '<p>삭제한 기록은 집계에서 제외됩니다.</p>', remove, '삭제');
    if (!sheet.open)
        sheet.showModal();
}
function editor(row) {
    const item = row || { state: 'entered', applied: today(), method: '설문' };
    const mySample = !!row && demo;
    const options = (list, value) => list.map(([id, title]) => `<option value="${esc(id)}" ${value === id ? 'selected' : ''}>${esc(title)}</option>`).join('');
    const all = [...new Set([...methods, item.method || '기타'])];
    form(mySample ? '예시 기록 수정' : row ? '내 기록 수정' : '내 응모 기록 추가', `
    ${!row && demo ? '<p>예시와 분리해 내 기록에 저장합니다.</p>' : ''}
    <label>이벤트명<input name="title" value="${esc(item.title)}" required maxlength="240" placeholder="예) 겨울 독서 퀴즈"></label>
    <div class="pair"><label>주최사<input name="host" value="${esc(item.host)}" maxlength="240"></label>
    <label>참여 방식<select name="method">${options(all.map(m => [m, m]), item.method)}</select></label></div>
    <div class="pair"><label>응모일<input type="date" name="applied" value="${esc(item.applied || today())}" required max="${today()}"></label>
    <label>상태<select name="state">${options([['open', '미응모'], ['entered', '결과 대기'], ['won', '당첨'], ['lost', '미당첨']], item.state)}</select></label></div>
    <div class="pair"><label>당첨 인원<input name="winners" type="number" min="1" max="999999999" value="${item.drawWinners || item.winners || ''}" placeholder="선택"></label>
    <label>전체 응모자 수<input name="applicants" type="number" min="1" max="999999999" value="${item.applicants || ''}" placeholder="선택"></label></div>`, data => {
        const fields = Object.fromEntries(data);
        const winners = Number(fields.winners), applicants = Number(fields.applicants) || null;
        if (fields.state === 'open')
            fields.applied = '';
        if (applicants && chance({ winners, applicants }) === null)
            throw Error('당첨 인원을 입력하고 응모자 수 이하인지 확인하세요.');
        const next = clean({ ...fields, id: row?.id || crypto.randomUUID(), source: item.source, end: item.end, closed: item.closed, winners, applicants });
        if (row)
            replace(row, next);
        else {
            storeMine([next, ...mine]);
            demo = false;
            show(true);
        }
        notify(mySample ? '예시를 변경했습니다.' : '내 기록을 저장했습니다.');
    }, '저장', row ? () => replace(row, null) : undefined);
    const state = $('[name=state]', sheet);
    const date = $('[name=applied]', sheet);
    function updateDate() { date.disabled = state.value === 'open'; }
    state.onchange = updateDate;
    updateDate();
}
$('#switch').onclick = () => { demo = !demo; show(true); };
$('#add').onclick = () => editor();
$('#import').onclick = () => form('Luck Bunny 기록 가져오기', `
  <p>PC 앱의 설정에서 내보낸 JSON 파일을 선택하세요. 분석에 필요한 항목만 이 브라우저에서 읽습니다. 메모·링크·계정은 가져오지 않습니다.</p>
  <label>기록 파일<input type="file" name="file" accept=".json,application/json" required></label>
  <p>같은 ID의 기록은 파일 내용으로 갱신합니다. 다른 기록은 유지됩니다. 변경 내용은 PC 앱으로 전송되지 않습니다.</p>`, async (data) => {
    const file = data.get('file');
    if (!(file instanceof File))
        throw Error('기록 파일을 선택하세요.');
    if (file.size > 30 * 1024 * 1024)
        throw Error('30MB 이하의 파일을 선택하세요.');
    let payload;
    try {
        payload = JSON.parse(await file.text());
    }
    catch {
        throw Error('올바른 JSON 파일을 선택하세요.');
    }
    if (!isRecord(payload) || !Array.isArray(payload.events) || !payload.events.length)
        throw Error('Luck Bunny의 전체 기록 파일을 선택하세요.');
    const merged = new Map(mine.map(e => [e.id, e]));
    for (const event of payload.events) {
        const row = clean(event);
        const previous = merged.get(row.id);
        if (previous && !row.applicants && previous.winners === row.winners && previous.end === row.end) {
            row.applicants = previous.applicants;
            row.drawWinners = previous.drawWinners;
        }
        merged.set(row.id, row);
    }
    storeMine([...merged.values()]);
    demo = false;
    show(true);
    notify(`이벤트 ${payload.events.length}건을 반영했습니다.`);
}, '가져오기');
$('#download').onclick = () => {
    if (!mine.length)
        return notify('내보낼 개인 기록이 없습니다.');
    const url = URL.createObjectURL(new Blob([JSON.stringify({ events: mine })], { type: 'application/json' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'LuckBunny-insights-' + today() + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
};
function nav() {
    document.querySelectorAll('nav a').forEach(a => {
        if (a.hash === (location.hash || '#insights'))
            a.setAttribute('aria-current', 'location');
        else
            a.removeAttribute('aria-current');
    });
}
window.addEventListener('hashchange', nav);
nav();
show();
