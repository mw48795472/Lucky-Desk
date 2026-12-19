// Generated from src/cloud_survey/survey-release/static/survey.ts by npm run build.
'use strict';
// Survey documents have a separate revision. They never change the entry state.
const SurveyDraft = (() => {
    const maxAnswers = 12;
    const fieldId = /^[1-9]\d{0,9}$/;
    const google = /^https:\/\/docs\.google\.com\/forms\/d\/(?:e\/)?[\w-]{12,180}\/viewform$/;
    const naver = /^https:\/\/form\.naver\.com\/response\/[\w-]{5,100}$/;
    const short = /^https:\/\/(?:forms\.gle|naver\.me)\/[\w-]{5,100}$/;
    const canonical = (url) => google.test(url) || naver.test(url);
    const sensitive = /개인정보|성명|이름|연락처|전화번호|휴대폰|핸드폰|생년월일|주민등록|이메일|배송지|동의|비밀번호|계좌번호|password|fullname|consent|e-?mail|@|https?:\/\/|(?:\d[()+.-]*){8,}/i;
    const privateText = (text) => sensitive.test(text.replace(/\s+/g, ''));
    const record = (value) => typeof value === 'object' && value !== null && !Array.isArray(value);
    const integer = (value) => typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
    function validAnswer(item) {
        return record(item) && typeof item.question === 'string' && typeof item.answer === 'string' &&
            typeof item.field === 'string' && (!item.field || fieldId.test(item.field));
    }
    function validQuestion(item) {
        return record(item) && typeof item.title === 'string' && typeof item.field === 'string' &&
            integer(item.page) && item.page > 0 && typeof item.required === 'boolean' &&
            (item.kind === 'text' || item.kind === 'choice' || item.kind === 'manual') &&
            Array.isArray(item.options) && item.options.every((option) => typeof option === 'string');
    }
    function errorMessage(error) {
        if (!(error instanceof Error))
            return '요청을 처리하지 못했어요. 다시 시도하세요.';
        return error.message === 'Failed to fetch' ? '연결을 확인하고 다시 시도하세요.' : error.message;
    }
    // Extract candidates once for surveys, subscription proofs and social posts.
    // Every consumer then verifies its own allowed host and path.
    function extractLinks(parts) {
        return parts.flatMap(part => String(part ?? '').match(/https:\/\/[^\s<>"'()[\]{}，。]+/gi) || [])
            .map(raw => raw.replace(/[.,;!？。、]+$/, ''));
    }
    // Keep only the provider and public form path. Never forward a prefilled query.
    function cleanLink(raw) {
        const path = raw.trim().split(/[?#]/)[0].replace(/\/$/, '').replace(/\/forms\/u\/\d+\//, '/forms/');
        return canonical(path) || short.test(path) ? path : '';
    }
    function links(e) {
        const parts = [e.directUrl, e.url, e.steps, e.details, e.description, e.title, ...(e.relatedLinks || []).flat()];
        return [...new Set(extractLinks(parts).map(cleanLink).filter(Boolean))];
    }
    function contextFor(e, title) {
        return [...new Set([title, e.title, e.host].filter(s => s && !privateText(s)))].join(' · ').slice(0, 350);
    }
    function panel() {
        return `<details class="surveyDraft"><summary>` + icon('sparkles', 18) + `설문 답변 · AI 초안</summary>
      <div class="sd-body"></div></details>`;
    }
    function pending() {
        return document.querySelector('#modal[open] .surveyDraft[data-unsaved]');
    }
    function mayLeave() {
        return !pending() || confirm('저장하지 않은 설문 답변이 사라집니다. 이 화면을 나갈까요?');
    }
    window.addEventListener('beforeunload', ev => {
        if (pending()) {
            ev.preventDefault();
            ev.returnValue = true;
        }
    });
    function bind(event) {
        const root = modal.querySelector('.surveyDraft');
        if (!root)
            return;
        if (!event.saved) {
            const note = document.createElement('p');
            note.className = 'sd-savedOnly';
            note.textContent = '보관함에 담은 이벤트에서 AI 초안과 인증 캡처를 사용할 수 있어요.';
            root.replaceWith(note);
            return;
        }
        const heading = modal.querySelector('#dialogTitle');
        const initial = heading?.textContent ?? '';
        const back = document.createElement('button');
        back.type = 'button';
        back.className = 'sd-back';
        back.innerHTML = icon('left', 17) + '이벤트 상세';
        back.onclick = () => { root.open = false; };
        let started = false;
        root.addEventListener('toggle', () => {
            if (!modal.open || !root.isConnected)
                return;
            if (!root.open) {
                back.remove();
                if (heading)
                    heading.textContent = initial;
                root.querySelector('summary')?.focus();
                return;
            }
            if (heading) {
                heading.textContent = event.title || '설문 답변';
                heading.before(back);
            }
            if (!started) {
                started = true;
                setup(root, event);
            }
            modal.scrollTop = 0;
            back.focus({ preventScroll: true });
        });
    }
    function setup(root, e) {
        const account = data.account;
        const current = () => root.isConnected && modal.open && account === data.account &&
            modal.querySelector('#record')?.dataset.id === String(e.id);
        function required(node) {
            if (!node)
                throw Error('설문 화면을 다시 열어 주세요.');
            return node;
        }
        const get = (name) => required(root.querySelector('.sd-' + name));
        const button = (name) => get(name);
        get('body').innerHTML = `
      <div class="sd-switch" role="group" aria-label="설문 화면 전환">
        <button type="button" class="sd-to-editor" aria-pressed="true">${icon('sparkles', 16)} AI 초안</button>
        <button type="button" class="sd-to-page" aria-pressed="false">설문 원본</button>
      </div>
      <section class="sd-editor" aria-label="설문 답변 작성">
        <div class="sd-bar">
          <h3>${icon('sparkles', 19)} AI 초안</h3>
          <div class="sd-actions">
            <span class="sd-count"></span>
            <button type="button" data-profile-open aria-haspopup="dialog" aria-controls="profileDialog">내 정보</button>
            <button type="button" class="sd-reload" aria-label="저장본 다시 불러오기" title="저장본 다시 불러오기">${icon('refresh', 16)}</button>
          </div>
        </div>
        <div class="sd-scroll">
          <fieldset aria-label="설문 응모 준비">
            <div class="sd-lookup">
              <select aria-label="공지에서 찾은 설문 링크" class="sd-source" hidden></select>
              <div class="sd-link-row">
                <input class="sd-link" aria-label="설문 링크" type="url" placeholder="구글폼 또는 네이버폼 링크" autocomplete="off" spellcheck="false">
                <button type="button" class="outline sd-read">문항 불러오기</button>
              </div>
              <button class="sd-proof" type="button">${icon('camera', 16)}구독 인증 캡처</button>
              <p class="sd-notice" role="status"></p>
            </div>
            <div class="sd-box">
              <div class="sd-actions">
                <label for="sd-picker">답변할 문항</label>
                <div class="sd-actions">
                  <button type="button" class="sd-add">${icon('plus', 15)}문항 추가</button>
                  <button type="button" class="sd-danger sd-remove">답변 삭제</button>
                </div>
              </div>
              <select id="sd-picker" class="sd-picker"></select>
              <textarea class="sd-question" aria-label="질문" rows="2" maxlength="600" placeholder="답변할 질문을 적어 주세요."></textarea>
              <label>참고 내용<textarea class="sd-context" rows="1" maxlength="350" placeholder="관련 공지나 참고할 내용을 적어 주세요."></textarea></label>
              <label>내 의견<textarea class="sd-notes" maxlength="500" rows="2" placeholder="예) 달력에 휴관일도 함께 표시해 주세요."></textarea></label>
              <label class="sd-agree"><input type="checkbox"><span>질문과 참고 내용, 내 의견을 Vercel AI Gateway를 통해 NVIDIA 모델에 보내는 데 동의합니다. 개인정보는 빼 주세요. 제공업체가 내용을 보관할 수 있어요.</span></label>
              <button class="sd-write" type="button">AI 초안 작성</button>
              <p class="sd-ai" role="status"></p>
              <div class="sd-actions sd-answer-tools">
                <label for="sd-answer">내 답변 <span class="sd-length"></span></label>
                <button type="button" class="sd-copy">답변 복사</button>
              </div>
              <textarea id="sd-answer" class="sd-answer" rows="4" maxlength="1000" placeholder="직접 답변을 쓰거나 AI가 작성한 초안을 다듬어 주세요."></textarea>
            </div>
            <div class="sd-actions sd-options">
              <small>설문 주소와 질문, 작성한 답변만 저장합니다.</small>
              <button type="button" class="sd-danger sd-clear">전체 삭제</button>
            </div>
          </fieldset>
          <section class="sd-review sd-box" hidden>
            <div class="sd-actions">
              <strong>제출 전 답변 확인</strong>
              <button type="button" class="sd-edit">편집으로 돌아가기</button>
            </div>
            <p class="sd-summary"></p><ol></ol>
            <p class="sd-warning">입력된 구글폼을 열면 URL을 통해 Google에 답변이 전달되고 브라우저 방문 기록에 남을 수 있어요. 원본만 열어 직접 입력할 수도 있습니다.</p>
            <div class="sd-naver" hidden>
              <p>자동 입력을 선택하면 새 탭에서 네이버폼이 열립니다. 일치하는 빈 서술형 칸에만 검토한 답변이 입력됩니다. 입력한 내용은 네이버폼에서 볼 수 있습니다.</p>
              <p>여러 쪽이면 직접 다음 쪽으로 이동해 주세요. 개인정보와 동의 항목은 직접 작성하고, 제출 전에 답변을 확인하세요.</p>
              <div class="sd-install" hidden>
                <strong>자동 입력 도우미 설치</strong>
                <p>Android에서는 Luck Bunny 앱 0.4.1 이상을 사용하세요. PC에서는 Chrome 또는 Edge에 도우미를 한 번 설치하면 됩니다.</p>
                <ol>
                  <li><a href="/luck-bunny-naver.zip" download>PC용 도우미 다운로드</a> 후 압축을 풉니다.</li>
                  <li>브라우저의 확장 프로그램 관리에서 개발자 모드를 켭니다.</li>
                  <li>‘압축해제된 확장 프로그램을 로드합니다’를 눌러 압축을 푼 폴더를 선택합니다.</li>
                  <li>이 페이지를 새로고침하고 저장한 답변을 다시 열어 주세요.</li>
                </ol>
              </div>
              <button type="button" class="primary sd-naver-fill" hidden>네이버폼 자동 입력으로 열기 ↗</button>
              <p class="sd-naver-status" role="status"></p>
            </div>
            <div class="sd-actions">
              <a class="primary sd-prefill" target="_blank" rel="noopener noreferrer" hidden>답변이 입력된 구글폼 열기 ↗</a>
              <a class="outline sd-original" target="_blank" rel="noopener noreferrer" hidden>원본만 열기 ↗</a>
            </div>
          </section>
          <small class="sd-guidance">원본에서 답변을 확인하고 직접 제출하세요. 응모 결과는 이벤트 상세에서 기록할 수 있어요.</small>
        </div>
        <div class="sd-footer">
          <p class="sd-status" role="status"></p>
          <div class="sd-actions sd-persist">
            <span class="sd-state"></span>
            <button type="button" class="outline sd-save">답변 저장</button>
            <button type="button" class="primary sd-prepare">응모 준비하기</button>
          </div>
        </div>
      </section>
      <section class="sd-page" aria-label="설문 원본">
        <div class="sd-bar">
          <h3>설문 원본<span class="sd-provider"></span></h3>
          <a class="sd-open" target="_blank" rel="noopener noreferrer" hidden>새 탭에서 열기 ${icon('external', 16)}</a>
        </div>
        <div class="sd-canvas">
          <div class="sd-overview" hidden>
            <div class="sd-views" role="group" aria-label="원본과 문항 목록 전환">
              <button type="button" class="sd-show-page" aria-pressed="true">원본 페이지</button>
              <button type="button" class="sd-show-list" aria-pressed="false">문항 목록</button>
            </div>
            <span class="sd-form-title"></span>
            <strong class="sd-total"></strong>
          </div>
          <div class="sd-empty">
            <span>${icon('external', 24)}</span>
            <strong>설문 원본을 함께 볼 수 있어요</strong>
            <p>설문 링크에서 문항을 불러오면 이곳에 원본 페이지가 표시됩니다.</p>
          </div>
          <div class="sd-frame" hidden></div>
          <section class="sd-list" hidden><h4></h4><ol></ol></section>
        </div>
        <div class="sd-alt" hidden>
          <span>페이지가 보이지 않으면 새 탭에서 열어 주세요.</span>
        </div>
      </section>`;
        const controls = required(root.querySelector('fieldset'));
        const agree = required(get('agree').querySelector('input'));
        const review = get('review'), list = get('list');
        const questions = required(list.querySelector('ol')), reviewItems = required(review.querySelector('ol'));
        const listHeading = required(list.querySelector('h4'));
        const link = get('link');
        const source = get('source'), picker = get('picker');
        const question = get('question'), context = get('context');
        const notes = get('notes'), answer = get('answer');
        const status = get('status'), notice = get('notice'), ai = get('ai'), write = button('write');
        const naverFill = button('naver-fill'), naverStatus = get('naver-status');
        const prefill = get('prefill');
        get('proof').onclick = () => ProofEvents.open(e, link.value);
        const urls = links(e);
        if (urls.length > 1) {
            source.hidden = false;
            source.add(new Option('공지에서 찾은 설문 주소 선택', ''));
            urls.forEach((u, i) => source.add(new Option((i + 1) + '. ' + u, u)));
        }
        let rev = null, url = '', title = '', busy = false;
        let rows = [], active;
        let naverPacket = null;
        let handoff = null;
        let saved = { url: '', answers: [] };
        const editorButton = get('to-editor'), pageButton = get('to-page');
        function pane(page) {
            root.classList.toggle('sd-on-page', page);
            editorButton.setAttribute('aria-pressed', String(!page));
            pageButton.setAttribute('aria-pressed', String(page));
        }
        editorButton.onclick = () => pane(false);
        pageButton.onclick = () => pane(true);
        get('switch').onkeydown = event => {
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key))
                return;
            event.preventDefault();
            const page = event.key === 'ArrowRight' || event.key === 'End';
            pane(page);
            (page ? pageButton : editorButton).focus();
        };
        const frame = get('frame'), overview = get('overview');
        const pageView = get('show-page'), listView = get('show-list');
        function showList(open) {
            list.hidden = !open;
            frame.hidden = open || !frame.dataset.url;
            pageView.setAttribute('aria-pressed', String(!open));
            listView.setAttribute('aria-pressed', String(open));
        }
        pageView.onclick = () => showList(false);
        listView.onclick = () => showList(true);
        // The right pane only receives the server-confirmed canonical URL.
        // Never pass a saved answer, draft or pre-filled link to the embedded page.
        function preview() {
            const destination = cleanLink(link.value);
            const previewUrl = url === destination && canonical(url) ? url : '';
            const pageLink = get('open');
            // Even a sign-in-only form can be opened explicitly in a new tab.
            pageLink.hidden = !canonical(destination);
            if (pageLink.hidden)
                pageLink.removeAttribute('href');
            else
                pageLink.href = destination;
            if (!url && frame.firstChild)
                frame.replaceChildren();
            if (frame.dataset.url === previewUrl)
                return;
            frame.dataset.url = previewUrl;
            get('alt').hidden = !previewUrl;
            get('empty').hidden = !!previewUrl;
            overview.hidden = !previewUrl || !list.querySelector('li');
            get('provider').textContent = !previewUrl ? '' : naver.test(url) ? '네이버폼' : '구글폼';
            if (!previewUrl) {
                showList(false);
                return;
            }
            const src = google.test(url) ? url + '?embedded=true' : url;
            if (frame.querySelector('iframe')?.src !== src) {
                const iframe = document.createElement('iframe');
                iframe.title = get('provider').textContent + ' 설문 원본';
                iframe.referrerPolicy = 'no-referrer';
                iframe.sandbox.value = 'allow-scripts allow-same-origin allow-forms';
                iframe.src = src;
                frame.replaceChildren(iframe);
            }
            showList(false);
        }
        function row(question = '', answer = '', field = '', imported = false) {
            return { question, answer, field, imported, notes: '', context: contextFor(e, title) };
        }
        function snapshot() {
            const answers = rows.filter(r => r.answer.trim()).map(r => ({
                question: r.question.trim(), answer: r.answer.trim(), field: r.field
            }));
            return { url: answers.length ? url : '', answers };
        }
        function dirty(doc = snapshot()) {
            return doc.url !== saved.url || doc.answers.length !== saved.answers.length ||
                doc.answers.some((answer, i) => {
                    const original = saved.answers[i];
                    return answer.field !== original.field || answer.question !== original.question || answer.answer !== original.answer;
                });
        }
        function notify(message = '') {
            status.textContent = message;
            status.classList.remove('sd-error');
        }
        function hideReview() {
            handoff?.abort();
            handoff = null;
            naverPacket = null;
            get('naver').hidden = true;
            naverFill.disabled = false;
            naverStatus.textContent = '';
            review.hidden = true;
            prefill.removeAttribute('href');
            reviewItems.replaceChildren();
        }
        function update() {
            const doc = snapshot();
            const count = doc.answers.length;
            const changed = dirty(doc);
            root.toggleAttribute('data-unsaved', changed || rows.some(r => !r.answer && (r.notes || (!r.imported && r.question))));
            const switched = !!url && url !== cleanLink(link.value);
            get('count').textContent = rev === null ? '저장본 확인 필요' : '저장한 답변 ' + saved.answers.length + '개';
            get('state').textContent = count + '/' + maxAnswers + '개 작성' + (changed ? ' · 저장 전' : '');
            button('save').disabled = busy || rev === null || !changed || switched;
            button('prepare').disabled = busy || rev === null || changed || !count || switched;
            button('clear').disabled = !count && !rows.some(r => r.notes || !r.imported && r.question);
            write.disabled = !agree.checked || !question.value.trim() || !notes.value.trim();
            write.textContent = busy && ai.textContent.includes('작성하고') ? '초안 작성 중…' : answer.value ? 'AI 초안 다시 작성' : 'AI 초안 작성';
            get('length').textContent = Array.from(answer.value).length + ' / 1,000자';
            button('copy').disabled = !answer.value.trim();
            button('remove').disabled = !answer.value && !notes.value && (active.imported || !question.value);
            button('add').disabled = rows.filter(r => !r.imported).length >= maxAnswers;
            button('reload').disabled = busy;
            preview();
        }
        function describe(r, i) {
            return (i + 1) + '. ' + (r.answer.trim() ? '✓ ' : '') + (r.question || '문항 직접 입력');
        }
        function select(r) {
            if (!rows.length)
                rows.push(row());
            active = r || rows[0];
            picker.replaceChildren(...rows.map((r, i) => new Option(describe(r, i), String(i))));
            picker.selectedIndex = rows.indexOf(active);
            question.readOnly = active.imported || !!active.field;
            question.value = active.question;
            question.classList.toggle('sd-brief', active.question.length <= 20);
            context.value = active.context;
            notes.value = active.notes;
            answer.value = active.answer;
            agree.checked = false;
            ai.textContent = '';
            update();
        }
        function edit() {
            hideReview();
            notify();
            Object.assign(active, { question: question.value, context: context.value, notes: notes.value, answer: answer.value });
            picker.selectedOptions[0].textContent = describe(active, picker.selectedIndex);
            update();
        }
        for (const field of [question, context, notes, answer]) {
            field.oninput = () => {
                if (field !== answer)
                    agree.checked = false;
                ai.textContent = '';
                edit();
            };
        }
        agree.onchange = update;
        picker.onchange = () => select(rows[picker.selectedIndex]);
        button('add').onclick = () => {
            const item = row();
            rows.push(item);
            select(item);
            question.focus();
        };
        button('remove').onclick = () => {
            if (!confirm('이 문항의 답변을 삭제할까요? 저장하면 다른 기기에도 반영됩니다.'))
                return;
            if (active.imported) {
                active.answer = '';
                active.notes = '';
                select(active);
            }
            else {
                rows = rows.filter(r => r !== active);
                select();
            }
            hideReview();
            notify('변경 내용을 반영하려면 답변 저장을 누르세요.');
        };
        button('clear').onclick = () => {
            if (!confirm('모든 질문과 답변을 지울까요? 답변 저장을 눌러야 저장본도 삭제됩니다.'))
                return;
            resetRows({ url: '', answers: [] });
            notice.textContent = '';
            hideReview();
            notify('저장본까지 지우려면 답변 저장을 누르세요.');
        };
        async function task(operation, indicator = status) {
            if (busy || !current())
                return;
            busy = controls.disabled = true;
            update();
            hideReview();
            notify();
            indicator.classList.remove('sd-error');
            try {
                await operation();
            }
            catch (err) {
                if (!current())
                    return;
                indicator.classList.add('sd-error');
                indicator.textContent = errorMessage(err);
                indicator.scrollIntoView({ block: 'nearest' });
            }
            finally {
                if (current()) {
                    busy = controls.disabled = false;
                    update();
                }
            }
        }
        async function request(operation) {
            if (!current())
                throw Error('계정과 이벤트를 다시 확인하세요.');
            const result = await cloudRequest('survey', { id: e.id, ...operation });
            if (!current())
                throw Error('다른 이벤트나 계정으로 이동했어요.');
            return result;
        }
        function resetRows(doc) {
            title = '';
            url = link.value = doc.url;
            source.value = '';
            rows = doc.answers.map(a => row(a.question, a.answer, a.field));
            questions.replaceChildren();
            overview.hidden = true;
            showList(false);
            select();
        }
        function accept(result) {
            const invalid = '저장본을 확인하지 못했어요. 다시 불러와 주세요.';
            if (!record(result) || !integer(result.rev) || !record(result.document))
                throw Error(invalid);
            const { url, answers } = result.document;
            if (typeof url !== 'string' || (url && !canonical(url)) || !Array.isArray(answers) ||
                answers.length > maxAnswers || !answers.every(validAnswer))
                throw Error(invalid);
            saved = { url, answers };
            rev = result.rev;
        }
        async function load() {
            if ((dirty() || rows.some(r => r.notes || !r.imported && !r.field && r.question && !r.answer)) &&
                !confirm('저장하지 않은 내용과 내 의견이 사라집니다. 저장본을 다시 불러올까요?'))
                return;
            notice.textContent = '저장한 답변을 확인하고 있어요…';
            accept(await request({ action: 'load' }));
            resetRows(saved);
            if (saved.answers.length) {
                notice.textContent = '저장한 답변을 불러왔어요. 다른 문항을 보려면 문항 불러오기를 누르세요.';
            }
            else if (urls.length) {
                link.value = urls[0];
                await readForm();
            }
            else
                notice.textContent = '공개 구글폼·네이버폼 링크를 입력하거나 아래에 직접 질문을 적으세요.';
        }
        async function readForm() {
            const input = cleanLink(link.value);
            if (!input)
                throw Error('공개 구글폼 또는 네이버폼 응답 주소를 입력하세요. 질문을 직접 입력해도 돼요.');
            link.value = input;
            notice.textContent = '공개 설문을 읽고 있어요…';
            const form = await request({ action: 'read', url: input });
            if (!record(form) || typeof form.url !== 'string' || !canonical(form.url) || typeof form.title !== 'string' ||
                !Array.isArray(form.questions) || !form.questions.every(validQuestion)) {
                throw Error('원본 설문에서 질문을 복사해 주세요.');
            }
            const replace = !!url && form.url !== url;
            const previous = rows.filter(r => r.answer || r.notes || !r.imported && r.question);
            if (replace && previous.length &&
                !confirm('다른 설문으로 바꾸면 현재 작성 내용이 사라집니다. 답변을 저장하면 기존 저장본도 교체됩니다. 계속할까요?')) {
                link.value = url;
                notice.textContent = '기존 설문을 유지했어요.';
                return;
            }
            // Merge only identical questions. Unmatched answers remain available for review.
            url = link.value = form.url;
            title = form.title;
            rows = replace ? [] : previous;
            questions.replaceChildren();
            let total = 0;
            for (const item of form.questions) {
                const li = document.createElement('li'), desc = document.createElement('small');
                const kind = item.kind === 'text' ? '서술형' : item.kind === 'choice' ? '선택형' : '직접 응답';
                li.textContent = item.title;
                desc.textContent = [item.page + '쪽', kind, item.required ? '필수' : '', ...item.options].filter(Boolean).join(' · ');
                li.append(desc);
                questions.append(li);
                if (item.kind !== 'text' || privateText(item.title))
                    continue;
                total++;
                const field = google.test(url) && fieldId.test(item.field) ? item.field : '';
                const found = rows.find(r => r.question === item.title && r.field === field);
                if (found)
                    found.imported = true;
                else
                    rows.push(row(item.title, '', field, true));
            }
            overview.hidden = !form.questions.length;
            const formTitle = get('form-title');
            formTitle.textContent = formTitle.title = title;
            get('total').textContent = '총 ' + form.questions.length + '문항';
            listHeading.textContent = '전체 ' + form.questions.length + '문항 · 서술형 ' + total + '개';
            showList(false);
            notice.textContent = title + (total ? '' : ' · 자동으로 불러올 서술형 문항이 없습니다.');
            select(rows.includes(active) ? active : undefined);
        }
        button('reload').onclick = () => task(load, notice);
        button('read').onclick = () => task(readForm, notice);
        source.onchange = () => {
            if (source.value) {
                link.value = source.value;
                button('read').click();
            }
        };
        link.oninput = () => {
            hideReview();
            source.value = '';
            notice.textContent = '문항 불러오기를 눌러야 새 주소가 적용됩니다.';
            update();
        };
        write.onclick = () => task(async () => {
            const input = { question: question.value.trim(), context: context.value.trim(), notes: notes.value.trim() };
            if (!agree.checked || !input.question || !input.notes)
                return;
            if (Object.values(input).some(privateText))
                throw Error('개인정보·동의 항목이나 링크를 제외하고 다시 작성해 주세요.');
            if (answer.value && !confirm('현재 답변을 새 초안으로 바꿀까요? 저장한 답변은 다시 저장할 때까지 유지됩니다.'))
                return;
            ai.textContent = '내 의견을 바탕으로 초안을 작성하고 있어요…';
            update();
            agree.checked = false;
            const result = await request({ action: 'draft', ...input, consent: true });
            if (!record(result) || typeof result.draft !== 'string' || !result.draft.trim() || result.draft.length > 1000)
                throw Error('초안을 완성하지 못했어요. 다시 시도하세요.');
            answer.value = result.draft;
            edit();
            ai.textContent = '초안을 검토하고 내 경험에 맞게 수정하세요.';
            answer.scrollIntoView({ block: 'nearest' });
        }, ai);
        button('copy').onclick = async () => {
            try {
                await navigator.clipboard.writeText(answer.value);
                if (current())
                    toast('답변을 복사했습니다.');
            }
            catch {
                if (current()) {
                    answer.focus();
                    answer.select();
                    notify('선택된 답변을 직접 복사하세요.');
                }
            }
        };
        button('save').onclick = () => task(async () => {
            const doc = snapshot();
            if (rev === null || !dirty(doc))
                return;
            const seen = new Set();
            for (const item of doc.answers) {
                if (!item.question)
                    throw Error('답변을 작성한 문항에 질문을 입력하세요.');
                if (privateText(item.question) || privateText(item.answer))
                    throw Error('저장할 질문과 답변에서 개인정보, 동의 항목과 링크를 제외하세요.');
                if (item.field && (!google.test(doc.url) || !fieldId.test(item.field)))
                    throw Error('설문 문항을 다시 불러와 주세요.');
                const key = item.field ? 'id:' + item.field : 'manual:' + item.question;
                if (seen.has(key))
                    throw Error('같은 문항이 중복됩니다. 질문을 확인하세요.');
                seen.add(key);
            }
            if (doc.answers.length > maxAnswers || new TextEncoder().encode(JSON.stringify(doc)).length > 12288) {
                throw Error('최대 12문항, 합계 12KB까지 저장할 수 있어요. 내용을 줄여 주세요.');
            }
            if (!doc.answers.length && !confirm('저장된 설문 답변을 모두 삭제할까요?'))
                return;
            notify('답변을 저장하고 있어요…');
            try {
                accept(await request({ action: 'save', rev, document: doc }));
            }
            catch (err) {
                throw Error(errorMessage(err) + '\n작성 내용은 유지됩니다. 필요한 답변을 복사한 뒤 저장본을 다시 불러오세요.');
            }
            notify(saved.answers.length ? '내 계정에 답변 ' + saved.answers.length + '개를 저장했어요.' : '저장된 답변을 삭제했어요.');
        });
        // Reject malformed metadata before exposing a link or forwarding reviewed answers.
        function verifiedPrefill(result) {
            if (!record(result) || result.mode !== 'prefill' || !google.test(saved.url) ||
                typeof result.url !== 'string' || !result.url.startsWith(saved.url + '?') ||
                !integer(result.filled) || !result.filled || result.filled > saved.answers.length)
                return null;
            const linkUrl = new URL(result.url);
            const params = linkUrl.searchParams;
            if (linkUrl.hash || params.get('usp') !== 'pp_url' || Array.from(params).length !== result.filled + 1)
                return null;
            const entries = new Set();
            for (const [key, value] of params) {
                if (key === 'usp')
                    continue;
                if (!/^entry\.\d+$/.test(key) || !saved.answers.some(a => 'entry.' + a.field === key && a.answer === value))
                    return null;
                entries.add(key);
            }
            if (entries.size !== result.filled)
                return null;
            return { url: result.url, filled: entries.size, unfilled: saved.answers.length - entries.size };
        }
        function naverMatches(result) {
            if (!record(result) || result.mode !== 'naver' || !naver.test(saved.url) || result.url !== saved.url ||
                !Array.isArray(result.matches) || !result.matches.length || result.matches.length > maxAnswers)
                return null;
            const rows = [], ids = new Set(), titles = new Set();
            for (const m of result.matches) {
                if (!record(m) || !integer(m.index) || !integer(m.page) || m.page < 1 ||
                    (m.type !== 'SHORT_TEXT' && m.type !== 'LONG_TEXT') || typeof m.qid !== 'string' || typeof m.question !== 'string' ||
                    !fieldId.test(m.qid) || ids.has(m.qid) || titles.has(m.question))
                    return null;
                const row = saved.answers[m.index];
                if (!row || row.field !== '' || row.question !== m.question || !row.answer.trim() ||
                    privateText(row.question) || privateText(row.answer))
                    return null;
                ids.add(m.qid);
                titles.add(m.question);
                rows.push({ question: row.question, answer: row.answer, page: m.page, type: m.type, qid: m.qid });
            }
            return { url: saved.url, rows };
        }
        naverFill.onclick = ev => {
            if (!ev.isTrusted || !current() || !naverPacket || review.hidden || dirty() || busy ||
                naverPacket.url !== saved.url || cleanLink(link.value) !== saved.url || handoff)
                return;
            const controller = handoff = new AbortController();
            naverFill.disabled = true;
            naverStatus.textContent = '네이버폼을 열고 있어요…';
            function done(opened) {
                controller.abort();
                if (handoff !== controller || !current())
                    return;
                handoff = null;
                naverFill.disabled = false;
                naverStatus.textContent = opened ? '열린 네이버폼에서 입력 결과를 확인하세요.' :
                    '자동 입력을 시작할 수 없습니다. 도우미 설치 상태를 확인하거나 답변을 복사해 주세요.';
            }
            const timer = setTimeout(() => done(false), 30000);
            controller.signal.addEventListener('abort', () => clearTimeout(timer), { once: true });
            document.addEventListener('luck-bunny-naver-result', event => done('detail' in event && event.detail === 'opened'), { once: true, signal: controller.signal });
            document.dispatchEvent(new CustomEvent('luck-bunny-naver-fill', { detail: JSON.stringify(naverPacket) }));
        };
        button('prepare').onclick = () => task(async () => {
            if (rev === null || dirty() || !saved.answers.length)
                return;
            notify('저장한 답변과 설문을 대조하고 있어요…');
            const result = await request({ action: 'prepare', rev });
            const ready = verifiedPrefill(result);
            naverPacket = naverMatches(result);
            const original = get('original');
            original.hidden = !saved.url;
            if (saved.url)
                original.href = saved.url;
            else
                original.removeAttribute('href');
            get('warning').hidden = prefill.hidden = !ready;
            if (ready)
                prefill.href = ready.url;
            const summary = get('summary');
            summary.textContent = ready ? '구글폼에 ' + ready.filled + '개를 미리 입력할 수 있어요.' +
                (ready.unfilled ? ' 나머지 ' + ready.unfilled + '개는 직접 입력하세요.' : '') :
                '원본 설문에 직접 입력해 주세요. 위에서 문항별로 답변을 복사할 수 있어요.';
            if (naverPacket) {
                const count = naverPacket.rows.length;
                summary.textContent = '네이버폼 자동 입력 가능 ' + count + '개 · 직접 입력 ' + (saved.answers.length - count) + '개';
                get('naver').hidden = false;
                const installed = document.documentElement.dataset.luckBunnyNaver === '1';
                get('install').hidden = installed;
                naverFill.hidden = !installed;
            }
            for (const item of saved.answers) {
                const li = document.createElement('li'), strong = document.createElement('strong');
                strong.textContent = item.question;
                if (naverPacket) {
                    const match = naverPacket.rows.find(r => r.question === item.question);
                    strong.textContent = (match ? match.page + '쪽 · 자동 입력 가능' : '직접 입력') + ' · ' + item.question;
                }
                li.append(strong, document.createTextNode(item.answer));
                reviewItems.append(li);
            }
            notify();
            review.hidden = false;
            review.scrollIntoView({ block: 'nearest' });
        });
        get('edit').onclick = () => { hideReview(); answer.focus(); };
        modal.addEventListener('close', () => { handoff?.abort(); naverPacket = null; rows = []; root.replaceChildren(); }, { once: true });
        select();
        task(load, notice);
    }
    // The list's AI draft button is offered only for events in the saved list.
    function showSavedOnly() {
        for (const button of document.querySelectorAll('.surveyLaunch[data-id]'))
            button.style.display = eventById(button.dataset.id || '')?.saved ? '' : 'none';
    }
    new MutationObserver(showSavedOnly).observe(document.documentElement, { childList: true, subtree: true });
    return { panel, bind, mayLeave, links, cleanLink, extractLinks };
})();
