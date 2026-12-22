// Generated from src/static/agent.ts by npm run build.
"use strict";
const agentFilters = {
    all: '전체', waiting: '분석 대기', review: '검토 필요', lookup: '링크 찾기', direct: '응모 바로가기', forms: '응모 폼'
};
const agentView = {
    tab: 'all', keyword: '', limit: 10, model: null, polling: false
};
function isLinkBatch(a) {
    return ['links', 'links_full', 'web'].includes(a.mode);
}
function webProvider(provider) {
    return ({ duck: 'DuckDuckGo', naver: '네이버', ollama: 'Ollama Web Search' })[provider] || '웹 검색';
}
function webResult(e) {
    const web = e.analysis?.web;
    if (!web)
        return '';
    const states = { verified: '최종 응모 주소 확인', official: '프리티켓 공식 버튼 확인', review: '후보를 직접 확인하세요',
        ok: '검색 결과 없음', restricted: '로그인 또는 접근 제한', unresolved: '최종 주소 미확인',
        blocked: '검색 제한 또는 연결 오류', error: 'MCP 또는 Ollama 도구 호출 실패' };
    const label = states[web.state];
    const hops = web.hops ? ' · ' + web.hops + '회 이동' : '';
    return `<small class="webResult">MCP · ${webProvider(web.provider)} · ${label || '확인 필요'}${hops}</small>`;
}
function needsAnalysis(e) {
    return !e.analysis || e.analysis.status === 'links_only';
}
function needsCheck(e) {
    const a = e.analysis;
    if (!a)
        return false;
    return (!needsAnalysis(e) && a.status !== 'matched') || (a.links.length > 0 && !e.directUrl) || a.search === 'error';
}
function agentSummary(e) {
    const a = e.analysis;
    if (!a)
        return '';
    const labels = { matched: '조건 일치', review: '조건 대조 필요', offline: 'Ollama 연결 대기', error: '분석 재시도 필요',
        links_only: '링크 확인 완료 · 참여 조건 분석 대기' };
    const literal = e.cues?.join(' → ') || '원문 확인 필요';
    return `<div class="analysisNote">
    <div><b>${icon('sparkles', 15)} ${labels[a.status]}</b><small>${byDate(a.checked.slice(0, 10))} · ${esc(a.checked.slice(11, 16))}</small></div>
    <p>원문 단서 <strong>${esc(literal)}</strong></p>
    ${a.status === 'review' ? `<p>AI 추정 <strong>${esc(a.labels.join(' → '))}</strong></p>` : ''}
    ${a.status !== 'matched' ? '<p>원문에서 필수 절차와 선택 사항을 확인하세요.</p>' : ''}
  </div>`;
}
function googlePanel(e, compact = false) {
    if (!e.lookup || directLink(e))
        return '';
    const { phrase, ai, links } = e.lookup;
    const states = { empty: '개별 응모 주소 미확인', unavailable: '원문 연결 실패', multiple: '원문 주소 여러 개',
        invalid: '원문 주소 확인 필요', mismatch: '원문 정보 불일치', blocked: '원문 자동 확인 제한',
        intermediate: '경유 링크만 확인됨' };
    const state = states[e.analysis?.original ?? ''] || (e.analysis ? '응모 주소 미확인' : '분석 전');
    return `<div class="googlePanel">
    <div class="googleTitle"><b>${icon('search', 15)} Google에서 공식 글 찾기</b><small>${esc(state)}</small></div>
    <p><span>${ai ? 'Ollama 추천' : '기본 검색어'}</span> ${esc(phrase)}</p>
    <div class="googleLinks">${links.map(([label, url]) => externalLink(url, label, 'outline')).join('')}</div>
    ${compact ? '' : '<small>선택한 검색어만 새 탭에서 열립니다. 공식 글을 확인한 뒤 아래에 주소를 저장하세요.</small>'}
  </div>`;
}
function agentLinks(e) {
    const a = e.analysis;
    if (!e.directUrl && !e.lookup)
        return '';
    if (e.directUrl) {
        return `<div class="agentDestinations">${externalLink(e.directUrl, entryLabel(e.directUrl), 'outline agentDirect')}
      ${(e.relatedLinks || []).map(([label, url]) => externalLink(url, label, 'outline')).join('')}</div>`;
    }
    const panel = channelLink(e) + `<details class="agentFind"><summary>응모 주소 미확인 · 직접 검색</summary>${googlePanel(e, true)}</details>`;
    if (!a?.links.length)
        return panel + (a?.search === 'error' ? '<span class="agentMuted">네이버 검색 실패</span>' : '');
    return panel + agentCandidates(e);
}
function agentCandidates(e) {
    const a = e.analysis;
    if (!a?.links?.length || e.directUrl)
        return '';
    return `<div class="agentLinks"><b>검색 후보 · 원문을 먼저 확인하세요</b>
    ${a.links.map((c, i) => `<div>${externalLink(c.url, (a.selected === i + 1 ? 'AI 추천 · ' : '') + c.title)}
      <small>${esc(new URL(c.url).hostname)}</small>
      <button class="outline" data-agent="use" data-id="${e.id}" data-index="${i}">이 링크 사용</button></div>`).join('')}</div>`;
}
function agentRow(e) {
    const a = e.analysis;
    const state = needsAnalysis(e) ? 'pending' : needsCheck(e) ? 'review' : 'ready';
    const label = !e.end ? '수동 검색' : { pending: '대기 중', review: '검토 필요', ready: '분석 완료' }[state];
    return `<article class="agentRow">
    <div class="agentTitle">
      <span class="agentState ${state}">${label}</span>
      <button data-action="detail" data-id="${e.id}"><b class="organizer">${esc(e.host)}</b> <span>·</span> ${esc(e.title)}</button>
      <small>${!e.end ? '마감일 미정' : e.days === 0 ? '오늘 마감' : byDate(e.end) + ' 마감'} · ${esc(e.source)} ${estimateMini(e)}</small>
    </div>
    <div class="agentText">${esc(e.steps || e.details?.slice(0, 180) || '응모 절차는 원문에서 확인하세요.')}</div>
    ${a ? agentSummary(e) : e.cues?.length ? `<p class="agentCues">원문 단서 · ${esc(e.cues.join(' → '))}</p>` : ''}
    <div class="agentFoot">${webResult(e)}${agentLinks(e)}
      <div class="agentButtons"><button data-action="${e.lookup ? 'editLink' : 'detail'}" data-id="${e.id}">${e.lookup ? '응모 링크 저장' : '상세 보기'} ${icon('right', 14)}</button>
      ${e.lookup && e.end ? `<button class="outline" data-agent="web" data-id="${e.id}" ${data.agent.running ? 'disabled' : ''}>MCP 웹 탐색</button>` : ''}
      ${e.end ? `<button class="outline" data-agent="run" data-id="${e.id}" ${data.agent.running ? 'disabled' : ''}>
      ${icon('sparkles', 15)}${state === 'pending' ? '개별 분석' : '다시 분석'}</button>` : ''}</div>
    </div></article>`;
}
function agentDuration(seconds) {
    const hours = Math.floor(seconds / 3600), minutes = Math.floor(seconds / 60) % 60;
    return (hours ? hours + '시간 ' : '') + (hours || minutes ? minutes + '분 ' : '') + seconds % 60 + '초';
}
function agentAverage(seconds) {
    if (seconds === 0)
        return '0초';
    return seconds < 0.1 ? '0.1초 미만' : seconds.toFixed(1) + '초';
}
function linkBreakdown(a) {
    if (a.modelAverageSeconds == null || a.averageSeconds == null)
        return '';
    const model = a.modelAverageSeconds, other = Math.max(0, a.averageSeconds - model);
    const advice = model === 0 ? '이번 분석에서는 AI를 사용하지 않았습니다.' :
        model > other ? (data.ai.backend === 'local' ? 'Ollama 응답에 더 많은 시간이 걸렸습니다. GPU 사용 여부를 먼저 확인하세요.' : 'AI 응답에 더 많은 시간이 걸렸습니다. Cloudflare 연결 상태를 확인하세요.') :
            '원문 조회·검색 등이 전체 시간의 절반 이상입니다. 모델을 바꿔도 이 부분은 그대로 걸립니다.';
    return `<p>완료 ${a.done}건 기준 · <b>AI ${agentAverage(model)}</b> · <b>원문 조회·검색 등 ${agentAverage(other)}</b><br>${advice}</p>`;
}
function updateLinkTimes(a) {
    if (!document.getElementById('linkTimes'))
        return;
    const { averageSeconds: avg, remainingSeconds: left, elapsedSeconds: elapsed } = a;
    $('#linkAverage').textContent = avg == null ? (a.running && !a.stopping ? '측정 중' : '—') : agentAverage(avg);
    $('#linkElapsed').textContent = a.running && elapsed != null ? '경과 ' + agentDuration(Math.floor(elapsed)) : '';
    const estimate = $('#linkEstimate');
    if (!a.running) {
        estimate.textContent = elapsed == null ? '—' : agentDuration(Math.ceil(elapsed));
    }
    else if (a.stopping) {
        estimate.textContent = '중지 중';
    }
    else if (left == null) {
        estimate.textContent = '첫 건 완료 후';
    }
    else {
        estimate.textContent = left === 0 && a.done < a.total ? '예상 시간 초과' : agentDuration(Math.ceil(left));
    }
}
function renderAgent() {
    const a = data.agent;
    const items = data.events.filter(e => e.cues && e.state === 'open' && !e.closed);
    const queue = items.filter(needsAnalysis);
    const review = items.filter(needsCheck);
    const direct = items.filter((e) => !!e.directUrl);
    const forms = direct.filter(e => ['docs.google.com', 'form.naver.com', 'bizformplus.kakao.com'].includes(new URL(e.directUrl).hostname));
    const lookup = data.events.filter(e => e.lookup);
    const views = { all: items, waiting: queue, review, lookup, direct, forms };
    const filters = Object.keys(agentFilters);
    const checked = items.length - queue.length;
    const missing = lookup.filter(e => e.end).length;
    const links = isLinkBatch(a), timing = a.running ? links : agentView.tab === 'lookup';
    const recent = timing && links && !a.running;
    const total = a.running || recent ? a.total : timing ? missing : items.length;
    const done = a.running || recent ? a.done : timing ? 0 : checked;
    const batchName = a.mode === 'web' ? 'MCP 웹 탐색' : a.mode === 'links_full' ? '링크 + AI 상세 분석' : '빠른 링크 일괄 찾기';
    const heading = timing ? (recent ? '최근 ' + batchName : batchName) : a.running ? '이번 분석' : '전체 분석 현황';
    const note = a.running ? (a.stopping ? '현재 분석을 중지하고 있습니다.' : a.total ? esc(a.current || '준비 중') : '분석할 공지를 확인하고 있습니다.') :
        timing && !links ? '첫 건을 마치면 평균과 남은 시간이 표시됩니다.' :
            recent && !a.finished ? '작업이 중단되었습니다.' :
                a.finished ? `${byDate(a.finished.slice(0, 10))} ${a.finished.slice(11, 16)} · ${esc(a.message)} (${a.done}건)` : '아직 분석을 실행하지 않았습니다.';
    const tipsOpen = document.querySelector('#linkSpeedTips')?.open;
    const active = document.activeElement;
    const focus = active instanceof HTMLInputElement && active.id === 'agentSearch';
    const pos = focus ? active.selectionStart : 0;
    $('#agent').innerHTML = `<div class="agentIntro">
    <div><h1>AI 에이전트</h1><p>마감일이 있는 미응모 공지에서 참여 조건과 실제 응모 주소를 찾습니다.</p></div>
    <div class="agentBatch">
      ${a.running ? `<button class="outline" data-agent="stop" ${a.stopping ? 'disabled' : ''}>${icon('x', 18)}분석 중지</button>` : `
      <button class="primary" data-agent="run" data-mode="pending" ${!queue.length ? 'disabled' : ''}>${icon('sparkles', 16)}미분석 일괄 분석 · ${queue.length}건</button>
      <button class="outline" data-agent="run" data-mode="all" ${!items.length ? 'disabled' : ''}>전체 다시 분석 · ${items.length}건</button>`}
    </div></div>
    <div class="agentBoard">
      <div class="agentProgress">
        <div><b>${heading}</b><span><strong>${done}</strong> / ${total}건</span></div>
        <progress value="${done}" max="${total || 1}" aria-label="분석 진행 상황"></progress>
        <p class="agentStatus"><small role="status">${note}</small>${timing ? '<span id="linkElapsed"></span>' : ''}</p>
        ${timing ? `<dl id="linkTimes">
          <div><dt>1건당 평균 처리 시간</dt><dd id="linkAverage"></dd></div>
          <div><dt>${recent ? '총 소요 시간' : '예상 남은 시간'}</dt><dd id="linkEstimate"></dd></div>
        </dl>` : ''}
      </div>
      <div class="agentTools">
        <button class="aiSwitch" data-agent="auto" role="switch" aria-checked="${!!a.enabled}">예약 수집 후 분석<span></span></button>
        <small>예약 분석은 회당 최대 ${a.limit}건 · 직접 실행하면 목록 전체를 순서대로 처리합니다.</small>
        <div><button data-agent="model" title="AI 연결 다시 확인" class="agentService">
          <i class="${agentView.model?.ready ? 'on' : ''}"></i>AI ${agentView.model ? (agentView.model.ready ? esc(agentView.model.label || a.model) : '연결 대기') : '확인 중'} ${icon('refresh', 13)}</button>
          <button data-agent="naver" class="agentService"><i class="${a.naver === 'ready' ? 'on' : ''}"></i>네이버 검색 · ${a.naver === 'ready' ? '키 설정됨' : a.naver === 'invalid' ? '설정 오류' : '선택 사항'} ${icon('right', 14)}</button></div>
      </div>
    </div>
    <div class="agentBar"><div class="tabs">${filters.map(id => `<button data-agent="tab" data-filter="${id}" aria-pressed="${agentView.tab === id}">${agentFilters[id]} ${views[id].length}</button>`).join('')}</div>
      <label class="keyword">${icon('search', 16)}<input id="agentSearch" type="search" placeholder="주최사, 경품 검색" aria-label="분석 목록 검색" value="${esc(agentView.keyword)}" maxlength="100"></label>
    </div>
    ${agentView.tab === 'lookup' ? `<div class="agentLinkBatch">
      <span>빠른 찾기는 새 네이버 검색 후보가 있을 때만 AI로 비교합니다.<br>상세 분석은 모든 대상의 참여 조건과 검색어도 확인합니다.</span>
      <div class="agentBatch">
        <button class="primary" data-agent="run" data-mode="links" ${a.running || !missing ? 'disabled' : ''}>빠른 링크 일괄 찾기 · ${missing}건</button>
        <button class="outline" data-agent="run" data-mode="links_full" ${a.running || !missing ? 'disabled' : ''}>링크 + AI 상세 분석</button>
        <button class="outline" data-agent="web" ${a.running || !missing ? 'disabled' : ''}>MCP 웹 일괄 탐색 · ${missing}건</button>
      </div>
      <small class="webResult">MCP는 ${webProvider(a.webProvider)}에 공개 행사 정보를 검색하고 경유 링크를 확인합니다. 일괄 탐색은 검색 필터와 관계없이 진행하며 방문 기록이 남을 수 있습니다.</small>
      <details id="linkSpeedTips" ${tipsOpen ? 'open' : ''}><summary>처리 시간 줄이는 방법</summary>
        ${linkBreakdown(a)}
        <ul>
          <li>첫 건만 느리면 일괄 찾기 직전에 터미널에서 <code>ollama run ${esc(a.model)}</code>을 실행하세요. 모델이 준비되면 <code>/bye</code>로 나와 일괄 찾기를 시작하세요.</li>
          <li>매번 느리면 분석 중에 <code>ollama ps</code>를 실행하세요. GPU가 있는데도 PROCESSOR 열에 CPU 비중이 높게 나오면 다른 AI 작업이나 GPU 메모리를 많이 쓰는 앱을 잠시 종료해 보세요.</li>
          <li>몇 건만 급하면 해당 공지의 ‘개별 분석’을 이용하세요. 검색어를 입력해도 일괄 찾기 범위는 줄어들지 않습니다.</li>
        </ul>
      </details></div>` : ''}
    <section id="agentRows"></section>`;
    if (timing)
        updateLinkTimes(a);
    const input = $('#agentSearch');
    function showRows() {
        const q = agentView.keyword.trim().toLowerCase();
        const filtered = views[agentView.tab].filter(e => [e.host, e.title, e.prize, e.source].join(' ').toLowerCase().includes(q));
        const rows = [...filtered].sort((a, b) => (b.analysis?.checked || '').localeCompare(a.analysis?.checked || '') ||
            Number(b.saved) - Number(a.saved) || a.end.localeCompare(b.end) || a.host.localeCompare(b.host, 'ko'));
        $('#agentRows').innerHTML = rows.length ? rows.slice(0, agentView.limit).map(agentRow).join('') +
            (rows.length > agentView.limit ? `<button class="outline agentMore" data-agent="more">더 보기 · ${rows.length - agentView.limit}건 남음</button>` : '') :
            '<div class="empty">해당하는 공지가 없습니다.</div>';
    }
    input.oninput = () => { agentView.limit = 10; agentView.keyword = input.value; showRows(); };
    showRows();
    if (focus) {
        input.focus({ preventScroll: true });
        input.setSelectionRange(pos, pos);
    }
}
async function checkAgentModel() {
    agentView.model = await api('model').catch(() => ({ ready: false }));
    if (ui.view === 'agent')
        renderAgent();
}
async function pollAgent() {
    if (document.hidden || modal.open || ui.view !== 'agent' || agentView.polling)
        return;
    agentView.polling = true;
    try {
        const state = await api('agent');
        if (ui.view !== 'agent' || modal.open)
            return;
        if (state.revision !== data.agent.revision || state.running !== data.agent.running || state.naver !== data.agent.naver) {
            await load();
            if (!state.running)
                await checkAgentModel();
        }
        else if (state.running && isLinkBatch(state)) {
            data.agent = state;
            updateLinkTimes(state);
        }
    }
    finally {
        agentView.polling = false;
    }
}
async function agentAction(d, btn) {
    if (d.agent === 'web')
        d = { agent: 'run', mode: 'web', id: d.id };
    if (d.agent === 'tab') {
        if (!d.filter || !Object.hasOwn(agentFilters, d.filter))
            return;
        agentView.tab = d.filter;
        agentView.limit = 10;
        syncViewLink();
        renderAgent();
        return;
    }
    if (d.agent === 'more') {
        agentView.limit += 10;
        renderAgent();
        return;
    }
    if (d.agent === 'model') {
        await checkAgentModel();
        return;
    }
    if (d.agent === 'naver') {
        dialog('네이버 검색 설정', `<div class="settings">
      <h3>응모 링크가 없는 프리티켓·이벤트하우스 공지</h3>
      <p>검색용 키를 설정하면 주최사와 행사 제목, 채널로 네이버 웹문서와 블로그를 검색합니다. 메모와 계정 정보는 검색어에 포함하지 않습니다.</p>
      ${externalLink('https://www.ncloud.com/product/applicationService/naverApiHub', 'NAVER API HUB 열기', 'outline')}
      <h3>검색 API 신청</h3>
      <p>네이버 클라우드 콘솔에서 NAVER API HUB → Subscription → 서비스 이용 신청을 진행하세요. 이미 신청했다면 Application → Application 등록으로 이동하세요.</p>
      <p><b>NAVER 검색</b>에서 <b>블로그</b>와 <b>웹문서</b>를 선택하고, 앱 이름에 <b>Luck-Bunny</b>를 입력하세요. 네이버 로그인 권한은 필요 없습니다.</p>
      <p>Application → 인증 정보에서 발급된 Client ID와 Client Secret을 <b>runtime/naver.json</b>의 <b>client_id</b>와 <b>client_secret</b>에 입력하세요. 파일이 없을 때만 naver.example.json을 복사하세요.</p>
      <p>키는 로컬 파일에 평문으로 저장됩니다. 환경 변수 LUCKY_NAVER_ID와 LUCKY_NAVER_SECRET도 사용할 수 있습니다. 설정 파일은 다음 분석 때 다시 읽습니다.</p>
      <h3>검토 후 연결</h3><p>검색 후보는 직접 열어서 확인한 뒤 ‘이 링크 사용’을 누르세요. 설정에 명시한 주최사 공식 주소에서 행사 조건까지 일치할 때만 자동 연결합니다.</p>
      <button class="primary" data-action="close">확인</button></div>`, 'greenDialog');
        return;
    }
    if (d.agent === 'use') {
        const e = requireEvent(d.id), c = e.analysis?.links[Number(d.index)];
        if (!c)
            throw new Error('검색 후보가 변경되었습니다. 다시 선택하세요.');
        dialog('응모 링크 확인', `<div class="settings"><h3>${esc(e.host)} · ${esc(e.title)}</h3>
      <p>아래 게시물이 이 행사의 응모 페이지인지 확인해 주세요.</p>${externalLink(c.url, c.title, 'agentCandidate')}
      <p>${esc(new URL(c.url).hostname)} · 저장 후에도 기본 링크로 복원할 수 있습니다.</p>
      <div class="bottom"><button class="outline" data-action="close">취소</button>
        <button class="primary" data-agent="save" data-id="${e.id}" data-end="${esc(e.end)}" data-link="${esc(c.url)}">바로가기 저장</button></div></div>`, 'greenDialog');
        return;
    }
    btn.disabled = true;
    try {
        if (d.agent === 'save') {
            await api('destination', { id: d.id, end: d.end, url: d.link });
            modal.close();
            await load();
            toast('바로가기를 저장했습니다.');
            return;
        }
        await api('agent', { action: d.agent, mode: d.mode || '', id: d.id || '', enabled: !data.agent.enabled });
        await load();
        if (d.agent === 'run') {
            toast(d.mode === 'web' ? 'MCP 웹 탐색을 시작했습니다.' : d.mode ? '일괄 분석을 시작했습니다.' : '응모 주소와 참여 조건을 확인합니다.');
            if (modal.open && modal.contains(btn))
                await watchEntry(btn);
        }
    }
    finally {
        btn.disabled = false;
    }
}
// Follow only the dialog that started this lookup. Keep its record and link drafts intact.
async function watchEntry(btn) {
    const original = btn.closest('.entryLink');
    if (!original)
        return;
    const label = btn.innerHTML;
    btn.textContent = '분석 진행 중…';
    try {
        while (modal.open && original.isConnected) {
            const state = await api('agent');
            if (!state.running) {
                await load();
                if (!modal.open || !original.isConnected)
                    return;
                const e = eventById(btn.dataset.id);
                if (!e)
                    return;
                modal.querySelector('.analysisNote')?.remove();
                if (e.analysis)
                    original.insertAdjacentHTML('afterend', agentSummary(e));
                const editor = original.querySelector('.linkEditor');
                if (editor?.open || editor?.querySelector('input')?.value) {
                    toast('분석을 마쳤습니다. 상세 창을 다시 열면 링크를 확인할 수 있어요.');
                    return;
                }
                original.outerHTML = entryPanel(e);
                toast(e.directUrl ? '응모 주소를 찾았습니다.' : state.mode === 'web' ? state.message : '개별 응모 주소를 확인하지 못했습니다.');
                return;
            }
            await new Promise(resolve => setTimeout(resolve, 2000));
        }
    }
    finally {
        btn.innerHTML = label;
    }
}
