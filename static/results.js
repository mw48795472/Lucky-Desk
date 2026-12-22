// Generated from src/static/results.ts by npm run build.
'use strict';
// Entered events whose result should be out by now. The user opens the
// announcement and records won or lost; nothing is checked automatically.
const ResultCheck = (() => {
    const GRACE = 14; // days after the deadline when no announcement date is known
    function addDays(day, n) {
        const d = new Date(day + 'T00:00:00Z');
        d.setUTCDate(d.getUTCDate() + n);
        return d.toISOString().slice(0, 10);
    }
    function due(events, today) {
        const cutoff = addDays(today, -GRACE);
        return events.filter(e => e.state === 'entered' && (e.announcement ? e.announcement <= today : !!e.end && e.end <= cutoff))
            .sort((a, b) => (a.announcement || a.end).localeCompare(b.announcement || b.end));
    }
    function links(e) {
        const out = [];
        const result = (e.result || '').match(/https:\/\/[^\s<>"']+/)?.[0];
        if (result)
            out.push(['발표 안내', result]);
        if (e.url)
            out.push(['원문 공지', e.url]);
        if (e.directUrl && e.directUrl !== e.url)
            out.push(['응모 페이지', e.directUrl]);
        // Only public event details go to the search page, and only on click.
        out.push(['당첨자 발표 검색', 'https://search.naver.com/search.naver?query=' + encodeURIComponent([e.host, e.title, '당첨자 발표'].join(' '))]);
        return out;
    }
    function banner() {
        const rows = due(data.events, data.today);
        return rows.length ? `<button type="button" class="resultDue" data-action="results">${icon('trophy', 18)} 발표가 지난 응모 ${rows.length}건 · 당첨 여부 기록하기 ${icon('right', 16)}</button>` : '';
    }
    function row(e) {
        const when = e.announcement ? '발표 ' + byDate(e.announcement, true) : '마감 ' + byDate(e.end, true) + ' · 발표일 미정';
        return `<li data-result="${esc(e.id)}"><label class="rc-pick"><input type="checkbox" value="${esc(e.id)}"><span><b>${esc(e.title)}</b><small>${esc(e.host)} · ${when}</small></span></label>
      <div class="rc-links">${links(e).map(([label, url]) => externalLink(url, label, 'outline')).join('')}</div>
      <div class="rc-actions"><button type="button" class="outline" data-rc="won" data-id="${esc(e.id)}">당첨</button><button type="button" class="outline" data-rc="lost" data-id="${esc(e.id)}">미당첨</button></div></li>`;
    }
    function show() {
        const rows = due(data.events, data.today);
        dialog('당첨 확인', rows.length ? `<div class="resultCheck">
      <p>발표일이 지났거나, 발표일이 없고 마감 후 ${GRACE}일이 지난 응모예요. 발표를 확인한 뒤 기록하세요.</p>
      <div class="rc-bulk"><label><input type="checkbox" class="rc-all"> 전체 선택</label>
        <button type="button" class="outline" data-rc-bulk="won">선택 당첨</button><button type="button" class="primary" data-rc-bulk="lost">선택 미당첨</button></div>
      <ul>${rows.map(row).join('')}</ul><p class="rc-status" role="status"></p></div>` :
            '<p>확인할 발표가 없어요.</p>', 'wide greenDialog');
        const root = modal.querySelector('.resultCheck');
        if (!root)
            return;
        const status = $('.rc-status', root);
        const picks = () => [...root.querySelectorAll('.rc-pick input:checked')].map(i => i.value);
        root.querySelector('.rc-all')?.addEventListener('change', ev => {
            const on = ev.target.checked;
            root.querySelectorAll('.rc-pick input').forEach(i => i.checked = on);
        });
        root.addEventListener('click', async (ev) => {
            const btn = ev.target.closest('[data-rc],[data-rc-bulk]');
            if (!btn)
                return;
            ev.stopPropagation();
            const state = (btn.dataset.rc || btn.dataset.rcBulk);
            const ids = btn.dataset.rc ? [btn.dataset.id] : picks();
            if (!ids.length) {
                status.textContent = '기록할 이벤트를 선택하세요.';
                return;
            }
            if (ids.length > 1 && !confirm(`${ids.length}건을 ${state === 'won' ? '당첨' : '미당첨'}으로 기록할까요?`))
                return;
            root.querySelectorAll('button').forEach(b => b.disabled = true);
            try {
                for (const id of ids)
                    await api('mark', { id, state });
                await load();
                show();
                toast(`${ids.length}건을 ${state === 'won' ? '당첨' : '미당첨'}으로 기록했어요.`);
            }
            catch (err) {
                status.textContent = errorMessage(err);
                root.querySelectorAll('button').forEach(b => b.disabled = false);
            }
        });
    }
    return { due, banner, show };
})();
