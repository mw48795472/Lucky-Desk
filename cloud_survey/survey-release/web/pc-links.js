// Generated from src/cloud_survey/survey-release/web/pc-links.ts by npm run build.
'use strict';
// Personal PC jobs are scoped to this account. The shared owner agent is separate.
const PcLinks = (() => {
    const messages = {
        queued: '연결한 PC에서 순서대로 탐색합니다.',
        running: '공식 참여 경로를 확인하고 있습니다.',
        verified: 'PC에서 최종 응모 링크를 확인했습니다.',
        review: '공식 경로를 확인하지 못했습니다. 행사 원문과 대조해 주세요.',
        missing: '응모 주소를 찾지 못했습니다. PC 검색 설정과 행사 원문을 확인하세요.',
        offline: 'PC의 Ollama 실행 상태를 확인한 뒤 다시 시도하세요.',
        error: '탐색에 실패했습니다. PC 연결을 확인한 뒤 다시 시도하세요.',
        expired: '대기 시간이 지났습니다. PC를 연결하고 다시 요청하세요.'
    };
    const failures = new Map([
        ['model_timeout', 'Ollama 응답 시간이 초과됐습니다. 잠시 후 다시 요청하세요.'],
        ['search_blocked', '검색 서비스가 접근을 제한했습니다. 행사 원문을 확인하세요.'],
        ['model_error', 'Ollama 응답을 처리하지 못했습니다. PC의 모델 설정을 확인하세요.']
    ]);
    // The configured search provider may have returned a source route directly.
    // Hops is the maximum across inspected routes, not a count of search results.
    const evidence = new Map([
        ['source', '행사 원문에서 연결된 경로'],
        ['directory', '공개 행사 목록과 대조'],
        ['duck', 'Ollama 참여 경로 대조 · 검색 설정 DuckDuckGo'],
        ['naver', 'Ollama 참여 경로 대조 · 검색 설정 네이버'],
        ['ollama', 'Ollama 참여 경로 대조 · 검색 설정 Ollama 웹 검색']
    ]);
    function jobMessage(job) {
        const state = job?.state;
        if (typeof state !== 'string' || !Object.hasOwn(messages, state))
            return '';
        const key = state;
        if (state === 'error')
            return failures.get(job?.provider ?? '') || messages.error;
        if (state !== 'verified' || !job || !evidence.has(job.provider ?? ''))
            return messages[key];
        const hops = Number.isInteger(job.hops) && job.hops > 0 && job.hops <= 10
            ? ' · 탐색 중 최대 ' + job.hops + '회 이동' : '';
        return messages.verified + ' 확인 근거 · ' + evidence.get(job.provider ?? '') + hops;
    }
    const active = (job) => job?.state === 'queued' || job?.state === 'running';
    const applicable = (e) => !!e && !e.closed && e.state === 'open' && e.directKind !== 'saved'
        && ['프리티켓', '이벤트하우스'].includes(e.source ?? '')
        && !!e.end && /^\d{4}-\d\d-\d\d$/.test(e.end) && e.end >= localDate()
        && (!e.until || Date.parse(e.until) > Date.now());
    const lastSeen = (value) => {
        if (!value)
            return '';
        const d = new Date(value);
        return Number.isFinite(d.getTime()) ? ' · 마지막 연결 ' + d.toLocaleString('ko-KR', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '';
    };
    let timer;
    function bind(event) {
        clearTimeout(timer);
        modal.querySelector('.pcLinks')?.remove();
        const links = modal.querySelector('.entryLink');
        if (!links || !data.pcLinks || !applicable(event))
            return;
        const entry = links;
        const id = event.id, account = data.account;
        const panel = document.createElement('section');
        panel.className = 'pcLinks';
        panel.setAttribute('aria-label', '연결한 PC에서 응모 링크 찾기');
        panel.innerHTML = `<strong></strong><p role="status"></p>
      <div><button type="button" class="outline">최종 링크 탐색 요청</button>
      <button type="button" class="outline">결과 새로고침</button></div>`;
        links.after(panel);
        const heading = panel.querySelector('strong'), note = panel.querySelector('p');
        const [request, refresh] = [...panel.querySelectorAll('button')];
        const current = () => panel.isConnected && modal.open && account === data.account
            && modal.querySelector('#record')?.dataset.id === String(id);
        const jobFor = (pc) => Array.isArray(pc?.jobs) ? pc.jobs.find(j => j.id === id) : null;
        let job = jobFor(data.pcLinks), busy = false, attempt = 0;
        const delays = [4000, 8000, 16000, 32000, 60000];
        function show(message = '') {
            if (!current())
                return;
            const pc = data.pcLinks;
            if (!pc || !applicable(eventById(id))) {
                panel.remove();
                return;
            }
            const paired = pc.connected === true;
            heading.textContent = pc.cloud === true ? '클라우드 AI 연결됨' : (paired ? '내 PC 연결됨' : '내 PC 연결 대기') + lastSeen(pc.lastSeen);
            note.textContent = message || jobMessage(job) ||
                (pc.cloud === true ? 'PC가 꺼져 있어도 클라우드 AI가 응모 주소를 찾습니다. 몇 분 걸릴 수 있습니다.' :
                    paired ? '공식 참여 버튼과 공개 웹에서 응모 주소를 찾습니다.' : 'PC에서 링크 탐색 프로그램을 실행하세요.');
            request.hidden = !paired || active(job);
            request.disabled = busy;
            refresh.disabled = busy;
            if (!message && !busy && active(job) && attempt < delays.length) {
                timer = setTimeout(() => { if (!document.hidden && current())
                    run(false); }, delays[attempt++]);
            }
        }
        async function run(enqueue) {
            if (!current() || busy)
                return;
            const item = eventById(id);
            if (enqueue && (!applicable(item) || data.pcLinks?.connected !== true || active(job)))
                return;
            clearTimeout(timer);
            busy = true;
            show(enqueue ? 'PC에 요청을 보내고 있습니다.' : '탐색 결과를 확인하고 있습니다.');
            let message = '';
            try {
                if (enqueue) {
                    const reply = await cloudRequest('pc', { action: 'queue', id });
                    if (!current())
                        return;
                    if (reply?.ok !== true || !reply.jobId)
                        throw new Error();
                    attempt = 0;
                    job = { id, jobId: reply.jobId, state: reply.state || 'queued' };
                    data.pcLinks.jobs = [job, ...(data.pcLinks.jobs || []).filter(j => j.id !== id)];
                }
                else {
                    const next = await cloudRequest('data', {});
                    if (!current())
                        return;
                    if (next.account !== account || eventById(id) !== item)
                        throw new Error();
                    const fresh = next.events.find(e => e.id === id);
                    if (!fresh || fresh.end !== event.end || fresh.directKind === 'saved' || fresh.closed) {
                        message = '행사 정보가 변경됐습니다. 작성 중인 내용을 저장하고 목록을 새로고침하세요.';
                        request.disabled = true;
                        panel.querySelector('div').hidden = true;
                        return;
                    }
                    // Keep the optimistic revision and all open forms. Only verified event links
                    // may reach the entry panel, never a raw worker URL or suggested candidate.
                    data.pcLinks = next.pcLinks;
                    job = jobFor(next.pcLinks);
                    if (item.directKind === 'pc' || fresh.directKind === 'pc') {
                        if (fresh.directUrl) {
                            const url = new URL(fresh.directUrl);
                            if (url.protocol !== 'https:' || url.username || url.password)
                                throw new Error();
                        }
                        const editor = entry.querySelector('.linkEditor');
                        const temp = document.createElement('template');
                        temp.innerHTML = entryPanel({ ...item, directUrl: fresh.directUrl, directKind: fresh.directKind });
                        if (editor)
                            temp.content.querySelector('.linkEditor')?.replaceWith(editor);
                        entry.replaceChildren(...temp.content.firstElementChild.childNodes);
                        for (const original of [item, event]) {
                            original.directUrl = fresh.directUrl;
                            original.directKind = fresh.directKind;
                        }
                        render();
                    }
                }
            }
            catch {
                message = enqueue ? '요청을 확인하지 못했습니다. 결과를 새로고침하세요.' :
                    '결과를 불러오지 못했습니다. 잠시 후 새로고침하세요.';
            }
            finally {
                busy = false;
                show(message);
            }
        }
        request.onclick = () => run(true);
        refresh.onclick = () => run(false);
        show();
    }
    return { bind };
})();
