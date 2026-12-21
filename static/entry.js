// Generated from src/static/entry.ts by npm run build.
'use strict';
const AutoEntry = (() => {
    const FIELDS = [
        ['name', '이름', '홍길동'], ['phone', '연락처', '010-1234-5678'], ['email', '이메일', 'me@example.com'],
        ['birth', '생년월일', '1990-01-31'], ['address', '주소', '배송받을 주소'],
        ['instagram', '인스타그램 아이디', 'luckbunny'], ['nickname', '닉네임', '']
    ];
    const RESULTS = { submitted: '제출 완료', opened: '폼 열기 (확인 대기)', held: '보류' };
    async function call(body) {
        const res = await fetch('/api/entry', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), cache: 'no-store' });
        const info = await res.json().catch(() => null);
        if (info && typeof info === 'object') {
            if ('error' in info && typeof info.error === 'string' && info.error)
                throw new Error(info.error);
            if (res.ok)
                return info;
        }
        throw new Error('요청을 처리할 수 없습니다.');
    }
    function panel(e) {
        if (e.closed || e.state !== 'open')
            return '';
        return `<details class="autoEntry"><summary>${icon('sparkles', 18)} 자동 응모 (구글폼·네이버폼)</summary><div class="ae-body"><p>폼을 읽는 중…</p></div></details>`;
    }
    function bind(e) {
        const root = modal.querySelector('.autoEntry');
        if (!root)
            return;
        root.addEventListener('toggle', () => { if (root.open)
            void prepare(root, e); }, { once: true });
    }
    function field(q) {
        const name = `ae-${esc(q.id)}`, star = q.required ? ' <b class="ae-req">*</b>' : '';
        const title = `<span>${esc(q.title || '(제목 없음)')}${star}</span>`;
        if (q.kind === 'consent')
            return `<p class="ae-auto">${esc(q.title)} → 아래 동의 체크 시 ‘동의’ 선택</p>`;
        if (q.kind === 'unsupported')
            return `<p class="ae-skip">${esc(q.title || '문항')}${star} · 폼에서 직접 입력</p>`;
        if (q.kind === 'text' && q.profile)
            return `<label>${title}<input name="${name}" maxlength="1000" value="${esc(q.value)}" placeholder="${esc(q.label)} (설정 → 내 정보)"></label>`;
        if (q.kind === 'text')
            return `<label>${title}<textarea name="${name}" rows="2" maxlength="1000"></textarea></label>`;
        if (q.kind === 'choice')
            return `<label>${title}<select name="${name}"><option value="">선택 안 함</option>${q.options.map(o => `<option>${esc(o)}</option>`).join('')}</select></label>`;
        return `<fieldset><legend>${title}</legend>${q.options.map(o => `<label class="ae-check"><input type="checkbox" name="${name}" value="${esc(o)}"><span>${esc(o)}</span></label>`).join('')}</fieldset>`;
    }
    async function prepare(root, e) {
        const body = $('.ae-body', root);
        let plan;
        try {
            plan = await call({ action: 'plan', id: e.id });
        }
        catch (err) {
            body.innerHTML = `<p class="ae-hold">${esc(errorMessage(err))}</p>`;
            return;
        }
        const consent = plan.questions.some(q => q.kind === 'consent');
        // The naver_assist extension marks the page when it is installed.
        const helper = document.documentElement.dataset.luckBunnyNaver === '1';
        const action = plan.naver ? (helper ? '<button type="button" class="primary ae-naver-fill" data-ae="naver">네이버폼에 채우기 · 제출 전 확인</button>' :
            '<p class="ae-hold">네이버폼은 Chrome·Edge에 <b>naver_assist</b> 폴더를 확장 프로그램으로 설치하면 채울 수 있어요(README 참고). 설치 후 새로고침하세요.</p>') :
            '<button type="button" class="primary" data-ae="open">채워서 열기 · 제출 전 확인</button>';
        body.innerHTML = `<p>제출할 곳 · <a href="${esc(plan.url)}" target="_blank" rel="noopener noreferrer">${esc(plan.form)} (${esc(new URL(plan.url).hostname)}) ↗</a></p>
      ${plan.naver ? '<p class="ae-auto">빈 글자 칸만 채워요. 선택 문항·동의·제출은 열린 네이버폼에서 직접 해 주세요.</p>' : ''}
      <form class="ae-form">${plan.questions.map(field).join('')}
      ${consent ? `<label class="ae-check"><input type="checkbox" name="ae-consent"><span>이 폼의 개인정보 수집·이용 안내를 읽었고 동의합니다.</span></label>` : ''}
      ${plan.emailField ? '<p class="ae-auto">이메일 수집 폼 · 내 정보의 이메일을 사용합니다.</p>' : ''}
      ${plan.captcha ? '<p class="ae-hold">사람 확인(CAPTCHA)이 있어 직접 제출만 가능해요.</p>' : ''}
      <div class="ae-actions">${action}
      ${plan.autoSubmit && !plan.captcha ? '<button type="button" class="outline" data-ae="submit">바로 제출</button>' : ''}</div>
      <p class="ae-status" role="status"></p></form>
      <small>로그인·사람 확인·여러 폼 선택이 필요하면 자동으로 하지 않아요. 결과는 설정 → 자동 응모 기록에 남습니다.</small>`;
        const form = $('.ae-form', body), status = $('.ae-status', body);
        const answers = () => {
            const out = {};
            for (const q of plan.questions) {
                const inputs = [...form.querySelectorAll(`[name="ae-${CSS.escape(q.id)}"]`)];
                if (q.kind === 'multi')
                    out[q.id] = inputs.filter(i => i.checked).map(i => i.value);
                else if (inputs[0])
                    out[q.id] = inputs[0].value;
            }
            return out;
        };
        const agreed = () => !!form.querySelector('[name="ae-consent"]')?.checked;
        form.addEventListener('click', async (ev) => {
            const btn = ev.target.closest('[data-ae]');
            if (!btn)
                return;
            ev.preventDefault();
            ev.stopPropagation();
            const kind = btn.dataset.ae;
            if (kind === 'done') {
                await call({ action: 'done', id: e.id, url: plan.url }).then(() => { status.textContent = '응모 완료로 기록했어요.'; btn.remove(); void load(); }, err => status.textContent = errorMessage(err));
                return;
            }
            if (kind === 'naver') {
                // The extension accepts the hand-off only while this click is still being
                // dispatched, so build it synchronously from the plan and the inputs.
                const given = answers(), seen = new Set();
                const rows = plan.questions.flatMap(q => {
                    const value = String(given[q.id] || '').trim();
                    if (q.kind !== 'text' || !value || !q.title || seen.has(q.title) || value.length > 1000 ||
                        (q.type === 'SHORT_TEXT' && /[\r\n]/.test(value)))
                        return [];
                    seen.add(q.title);
                    return [{ question: q.title, answer: value, page: q.page, type: q.type, qid: q.id }];
                }).slice(0, 12);
                if (!rows.length) {
                    status.textContent = '채울 답변이 없어요. 폼에서 직접 입력해 주세요.';
                    return;
                }
                btn.disabled = true;
                status.textContent = '네이버폼을 열고 있어요…';
                const result = new Promise(resolve => {
                    const timer = setTimeout(() => resolve(false), 30000);
                    document.addEventListener('luck-bunny-naver-result', ev => { clearTimeout(timer); resolve('detail' in ev && ev.detail === 'opened'); }, { once: true });
                });
                document.dispatchEvent(new CustomEvent('luck-bunny-naver-fill', { detail: JSON.stringify({ url: plan.url, rows, personal: true }) }));
                try {
                    const opened = await result;
                    // Record the outcome on this PC. The server checks the same rows again.
                    if (opened)
                        await call({ action: 'naver', id: e.id, answers: given }).catch(() => null);
                    status.innerHTML = opened ? '열린 네이버폼에서 채운 내용을 확인하고 직접 제출하세요. <button type="button" class="outline" data-ae="done">제출했어요</button>' :
                        '네이버폼을 열지 못했어요. 확장 프로그램 설치를 확인하거나 원본을 열어 직접 입력하세요.';
                }
                catch (err) {
                    status.textContent = errorMessage(err);
                }
                finally {
                    btn.disabled = false;
                }
                return;
            }
            if (kind === 'submit' && !confirm(`‘${plan.form}’ 폼에 지금 바로 제출할까요?`))
                return;
            btn.disabled = true;
            status.textContent = kind === 'submit' ? '제출 중… (요청 간격을 두고 보냅니다)' : '준비 중…';
            try {
                if (kind === 'open') {
                    // Open synchronously from the click so the popup is not blocked.
                    const tab = window.open('about:blank', '_blank');
                    const r = await call({ action: 'prefill', id: e.id, answers: answers(), consent: agreed() });
                    if (tab) {
                        tab.opener = null;
                        tab.location.href = r.url;
                    }
                    else
                        location.assign(r.url);
                    status.innerHTML = (r.missing.length ? `필수 문항 ${r.missing.length}개는 폼에서 채워 주세요. ` : '') +
                        '폼에서 내용을 확인하고 제출하세요. <button type="button" class="outline" data-ae="done">제출했어요</button>';
                }
                else {
                    await call({ action: 'submit', id: e.id, answers: answers(), consent: agreed() });
                    status.textContent = '제출했어요. 응모 완료로 기록했습니다.';
                    void load();
                }
            }
            catch (err) {
                status.textContent = errorMessage(err);
            }
            finally {
                btn.disabled = false;
            }
        });
    }
    async function settings() {
        let p, log;
        try {
            [p, log] = await Promise.all([call({ action: 'profile' }), call({ action: 'history' }).then(r => r.rows)]);
        }
        catch (err) {
            toast(errorMessage(err));
            return;
        }
        dialog('자동 응모', `<form class="form" id="entryProfile">
      <p>이 PC의 runtime 폴더에만 저장되고 다른 곳으로 보내지 않아요. 폼의 이름·연락처 같은 칸에 사용합니다.</p>
      ${FIELDS.map(([k, label, ph]) => `<label>${label}<input name="${k}" maxlength="200" value="${esc(String(p[k]))}" placeholder="${esc(ph)}" autocomplete="off"></label>`).join('')}
      <label class="ae-check"><input type="checkbox" name="autoSubmit" ${p.autoSubmit ? 'checked' : ''}><span>바로 제출 허용 (기본은 제출 전 확인). 켜도 매번 확인 창이 뜹니다.</span></label>
      <div class="bottom"><button class="primary">저장</button></div></form>
      <h3>자동 응모 기록</h3>${log.length ? `<ul class="ae-log">${log.map(r => `<li><b>${esc(RESULTS[r.result] || r.result)}</b> ${esc(r.title)}<small>${esc(r.at.replace('T', ' ').slice(0, 16))}${r.reason ? ' · ' + esc(r.reason) : ''}</small></li>`).join('')}</ul>` : '<p>아직 기록이 없어요.</p>'}`, 'greenDialog');
        $('#entryProfile').addEventListener('submit', async (ev) => {
            ev.preventDefault();
            ev.stopPropagation();
            const f = new FormData(ev.target);
            const profile = Object.fromEntries(FIELDS.map(([k]) => [k, String(f.get(k) || '')]));
            profile.autoSubmit = f.get('autoSubmit') === 'on';
            try {
                await call({ action: 'saveProfile', profile });
                toast('내 정보를 저장했어요.');
            }
            catch (err) {
                toast(errorMessage(err));
            }
        }, true);
    }
    return { panel, bind, settings };
})();
