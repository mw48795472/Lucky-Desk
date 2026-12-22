// Generated from src/static/survey.ts by npm run build.
'use strict';
const SurveyDraft = (() => {
    const linkPattern = /https:\/\/(?:docs\.google\.com\/forms\/(?:u\/\d+\/)?d\/(?:e\/)?[\w-]{12,180}\/viewform|form\.naver\.com\/response\/[\w-]+|(?:forms\.gle|naver\.me)\/[\w-]+)(?=$|[/?#\s.,)\]>"'])/gi;
    function sources(e) {
        const parts = [e.directUrl, e.url, e.steps, e.details];
        return [...new Set(parts.flatMap(x => String(x || '').match(linkPattern) || []))].slice(0, 6);
    }
    function panel(e) {
        if (e.closed || (!sources(e).length && !/설문|만족도|의견|설문조사|리서치|투표|앙케이트|구글폼|네이버폼/i.test([e.method, e.title, e.steps, e.platform].join(' '))))
            return '';
        return `<details class="surveyDraft"><summary>${icon('sparkles', 18)} 설문지 불러오기 · AI 초안</summary><div class="sd-body"></div></details>`;
    }
    // Rank short excerpts from this event only. Never use private memos or unrelated events.
    function excerpt(e, title, question) {
        const terms = new Set((question.match(/[가-힣a-zA-Z0-9]{2,}/g) || []).map(t => t.slice(0, 3)));
        const lines = [e.title, e.steps, e.details].flatMap(t => String(t || '').split(/[\n→]|(?<=[.!?])\s+/))
            .map(t => t.trim()).filter(t => t.length > 5 && !/https?:|@|\d{3}[ -]?\d{3,4}|개인\s*정보|연락처|이름|성명|동의|이메일|전화번호|경품|당첨|아이디|배송지/.test(t));
        const best = lines.map(t => [t, [...terms].filter(w => t.includes(w)).length]).sort((a, b) => b[1] - a[1])[0];
        return [...new Set([title || e.title, best?.[1] ? best[0] : ''].filter(Boolean))].join(' · ').slice(0, 350);
    }
    function bind(e) {
        const root = modal.querySelector('.surveyDraft');
        if (!root)
            return;
        root.addEventListener('toggle', () => { if (root.open)
            setup(root, e); }, { once: true });
    }
    function setup(root, e) {
        const links = sources(e);
        const find = (s) => $(s, root);
        find('.sd-body').innerHTML = `
      <label>설문 응답 링크<input class="sd-link" type="url" maxlength="2048" placeholder="구글폼 또는 네이버폼 주소"></label>
      ${links.length > 1 ? '<select aria-label="공지의 설문 링크" class="sd-source">' + links.map((u, i) => '<option value="' + esc(u) + '">' + (i + 1) + '. ' + esc(u) + '</option>').join('') + '</select>' : ''}
      <div class="sd-actions"><button type="button" class="outline sd-read">문항 불러오기</button><a class="sd-open" target="_blank" rel="noopener noreferrer" hidden>원본 설문 열기 ↗</a></div>
      <p class="sd-message" role="status"></p>
      <details class="sd-list" hidden><summary></summary><ol></ol></details>
      <label class="sd-choose" hidden>초안을 쓸 서술형 문항<select class="sd-picker"></select></label>
      <label>질문<textarea class="sd-question" rows="2" maxlength="600" placeholder="불러오지 못한 문항은 여기에 붙여 넣으세요."></textarea></label>
      <label>참고할 공지 내용<textarea class="sd-context" rows="2" maxlength="350"></textarea></label>
      <label>내 의견<textarea class="sd-notes" maxlength="500" rows="2" placeholder="예) 모바일에서 휴관일을 찾기 어려웠어요. 달력에 표시해 주세요."></textarea></label>
      <label class="sd-agree"><input type="checkbox"><span>질문, 참고 내용, 내 의견을 ${aiTarget()}에 보냅니다. 개인정보를 제외했으며 초안 작성에 동의합니다.</span></label>
      <button class="primary sd-write" type="button">AI 초안 작성</button>
      <p class="sd-status" role="status"></p>
      <label>답변 초안<textarea class="sd-answer" rows="4" placeholder="초안을 검토하고 내 경험에 맞게 수정하세요."></textarea></label>
      <div class="sd-actions"><span class="sd-length">0자</span><button type="button" class="outline sd-copy">답변 복사</button></div>
      <p>초안은 창을 닫으면 사라집니다. 최종 답변은 원본 설문에서 직접 제출하세요.</p>`;
        const link = find('.sd-link'), read = find('.sd-read'), open = find('.sd-open'), msg = find('.sd-message');
        const list = find('.sd-list'), picker = find('.sd-picker'), choose = find('.sd-choose');
        const question = find('.sd-question'), context = find('.sd-context'), notes = find('.sd-notes');
        const agree = find('.sd-agree input'), write = find('.sd-write'), status = find('.sd-status');
        const answer = find('.sd-answer'), copy = find('.sd-copy');
        const source = root.querySelector('.sd-source');
        const ol = find('.sd-list ol');
        const summary = find('.sd-list summary'), lengthLabel = find('.sd-length');
        const drafts = new Map();
        let active = '', title = '', busy = false, controller;
        const fields = [question, context, notes, answer];
        const remember = () => drafts.set(active, fields.map(f => f.value));
        function refresh() {
            write.disabled = busy || !agree.checked || !question.value.trim() || !notes.value.trim();
            copy.disabled = busy || !answer.value.trim();
            lengthLabel.textContent = Array.from(answer.value).length + '자';
            write.textContent = answer.value ? 'AI 초안 다시 작성' : 'AI 초안 작성';
        }
        function lock(on) {
            busy = on;
            for (const field of [...fields, link, read, picker, agree, source])
                if (field)
                    field.disabled = on;
            refresh();
        }
        function select() {
            active = picker.value;
            const text = picker.selectedOptions[0]?.dataset.question || '';
            const values = drafts.get(active) || [text, excerpt(e, title, text), '', ''];
            fields.forEach((f, i) => { f.value = values[i]; });
            agree.checked = false;
            status.textContent = '';
            refresh();
        }
        picker.onchange = () => { remember(); select(); };
        fields.forEach(f => f.oninput = () => { if (f !== answer)
            agree.checked = false; refresh(); });
        agree.onchange = refresh;
        function reset() {
            list.hidden = choose.hidden = open.hidden = true;
            open.removeAttribute('href');
            ol.replaceChildren();
            picker.replaceChildren();
            title = '';
            active = '';
            drafts.clear();
            select();
            msg.textContent = '공개 설문만 읽습니다. 로그인이나 분기 조건에 따라 실제 표시되는 문항이 달라질 수 있어요.';
        }
        function canDiscard() {
            return !(notes.value || answer.value || question.value && !active || [...drafts.values()].some(v => v[2] || v[3])) || confirm('다른 설문을 불러오면 작성 중인 내용이 사라집니다. 계속할까요?');
        }
        async function load() {
            if (busy)
                return;
            const url = link.value.trim();
            if (!(url.match(linkPattern) || []).some(x => url.startsWith(x))) {
                msg.textContent = '구글폼 또는 네이버폼의 응답 주소를 넣거나 아래에 문항을 직접 입력하세요.';
                return;
            }
            if (!canDiscard())
                return;
            lock(true);
            msg.textContent = '공개 설문에서 문항을 읽고 있습니다…';
            controller = new AbortController();
            try {
                const form = await api('survey', { action: 'read', url }, controller.signal);
                if (!root.isConnected)
                    return;
                reset();
                const values = form.questions;
                title = form.title;
                open.href = form.url;
                open.hidden = false;
                values.forEach((q, i) => {
                    const li = document.createElement('li');
                    const tag = q.kind === 'text' ? '서술형' : q.kind === 'choice' ? '선택형' : '직접 응답';
                    li.textContent = q.title;
                    const desc = document.createElement('small');
                    desc.textContent = [q.page + '쪽', tag, q.required ? '필수' : '', ...q.options].filter(Boolean).join(' · ');
                    li.append(desc);
                    ol.append(li);
                    if (q.kind === 'text') {
                        const opt = new Option((i + 1) + '. ' + q.title, String(i + 1));
                        opt.dataset.question = q.title;
                        picker.add(opt);
                    }
                });
                const count = picker.length;
                picker.add(new Option('문항 직접 입력', ''));
                choose.hidden = !count;
                list.hidden = false;
                summary.textContent = '전체 ' + values.length + '문항 보기 · 서술형 ' + count + '개';
                msg.textContent = title + (count ? '' : ' · 초안 작성 대상인 서술형 문항이 없어요.');
                select();
            }
            catch (err) {
                msg.textContent = errorMessage(err);
            }
            finally {
                lock(false);
            }
        }
        read.onclick = load;
        if (source)
            source.onchange = () => { link.value = source.value; open.hidden = true; load(); };
        link.oninput = () => { open.hidden = true; };
        write.onclick = async () => {
            if (write.disabled || answer.value && !confirm('현재 답변을 새 초안으로 바꿀까요?'))
                return;
            lock(true);
            status.textContent = '문항과 내 의견을 바탕으로 초안을 작성하고 있습니다…';
            controller = new AbortController();
            try {
                const result = await api('survey', { action: 'draft', question: question.value, notes: notes.value, context: context.value, consent: agree.checked }, controller.signal);
                if (!root.isConnected)
                    return;
                answer.value = result.draft;
                status.textContent = '초안이 준비됐습니다. 사실과 다른 내용은 수정하세요.';
            }
            catch (err) {
                status.textContent = errorMessage(err);
            }
            finally {
                lock(false);
            }
        };
        copy.onclick = async () => {
            try {
                await navigator.clipboard.writeText(answer.value);
                toast('답변을 복사했습니다.');
            }
            catch {
                answer.focus();
                answer.select();
                status.textContent = '선택한 답변을 직접 복사하세요.';
            }
        };
        modal.addEventListener('close', () => { controller?.abort(); drafts.clear(); root.replaceChildren(); }, { once: true });
        reset();
        link.value = links[0] || '';
        if (links.length)
            load();
    }
    return { panel, bind };
})();
