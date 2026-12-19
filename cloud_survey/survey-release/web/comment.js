// Generated from src/cloud_survey/survey-release/web/comment.ts by npm run build.
'use strict';
// Stored drafts and personal preferences have independent revisions. The only
// outbound navigation is a user click on a validated public post permalink.
const CommentDraft = (() => {
    function byId(id) {
        const element = document.querySelector('#' + id);
        if (!element)
            throw new Error('Missing comment field ' + id);
        return element;
    }
    const panel = byId('commentDialog');
    const settings = byId('commentPrefs');
    const cm = (name) => byId('cm' + name);
    const cp = (name) => byId('cp' + name);
    const tones = ['자연스럽게', '다정하게', '간결하게', '유쾌하게'];
    const tasks = { follow: '팔로우', like: '좋아요', share: '공유', comment: '댓글 남기기', tag: '친구 태그',
        hashtag: '해시태그', proof: '참여 인증', form: '설문 제출' };
    const social = /인스타|페이스북|페북|instagram|facebook/i;
    const account = () => data.cloud ? (data.account || '@email') : '';
    const sensitive = /[@#]|https?:|www\.|[a-z0-9-]+\.(?:kr|co|com|org|net|io|me)\b|(?:\d[\s()+.-]*){8,}|전화번호|연락처|비밀번호|이메일|주민등록|주소지/i;
    const toneSelect = (id) => '<select id="' + id + '">' + tones.map(t => '<option>' + t + '</option>').join('') + '</select>';
    const handle = (value) => value.trim().replace(/^@/, '').toLowerCase();
    const validHandle = (value) => /^[a-z0-9_](?:[a-z0-9._]{0,28}[a-z0-9_])?$/.test(value) && !value.includes('..');
    let editor = null, preferences = null;
    function postLink(value) {
        if (!/^https:\/\/[\w.]+\//i.test(value) || value.length > 2048 || /[\s\\\x00-\x1f\x7f]/.test(value))
            return '';
        // Reject path traversal before URL normalizes dot segments to a different post.
        if (/\/\.{1,2}(?:\/|$)|%2e|%2f/i.test(value.split(/[?#]/)[0]))
            return '';
        let url;
        try {
            url = new URL(value);
        }
        catch {
            return '';
        }
        if (url.username || url.password || url.port)
            return '';
        const path = url.pathname.replace(/\/$/, '');
        if (/^(?:www\.|m\.)?instagram\.com$/.test(url.hostname)) {
            const match = path.match(/^\/(?:\w[\w.]{0,29}\/)?(p|reel|tv)\/([\w-]{1,100})$/);
            return match ? 'https://www.instagram.com/' + match[1] + '/' + match[2] : '';
        }
        if (!/^(?:www\.|m\.|web\.)?facebook\.com$/.test(url.hostname))
            return '';
        const base = 'https://www.facebook.com' + path;
        if (/^\/(?:\w[\w.-]{0,99}\/(?:posts|videos)|reel|groups\/\w[\w.-]{0,99}\/(?:posts|permalink)|share(?:\/[prv])?)\/[\w-]{1,200}$/.test(path))
            return base;
        const fields = /^\/(?:story|permalink)\.php$/.test(path) ? ['story_fbid', 'id'] :
            /^\/photo(?:\.php)?$/.test(path) ? ['fbid'] : path === '/watch' ? ['v'] : [];
        if (!fields.length || fields.some(k => url.searchParams.getAll(k).length !== 1 ||
            !(k === 'id' ? /^\d{1,30}$/ : /^[\w-]{1,200}$/).test(url.searchParams.get(k) || '')))
            return '';
        return base + '?' + fields.map(k => k + '=' + url.searchParams.get(k)).join('&');
    }
    function eventPost(e) {
        const parts = [e.directUrl, e.url, e.steps, e.details, e.title, ...(e.relatedLinks || []).flat()];
        for (const raw of SurveyDraft.extractLinks(parts)) {
            const valid = postLink(raw);
            if (valid)
                return valid;
        }
        return '';
    }
    function eligible(e) {
        const clues = [e.title, e.platform, e.method, e.steps, e.details, e.directUrl, e.url].join(' ');
        if (/댓글\s*(?:은|이|을|도)?\s*(?:불필요|금지|없는|없이|필요\s*없)|팔로우\s*만\s*(?:하면|으로|해도|참여|응모)/i.test(clues))
            return false;
        if (social.test(clues) || /\b(?:ig|fb)\b|인별그램|인별/i.test(clues) || eventPost(e))
            return true;
        if (/유튜브|youtube|youtu\.be|블로그|blog\.naver|틱톡|tiktok|트위터|twitter|카카오|스레드|threads/i.test(clues))
            return false;
        return /댓글|친구\s*태그|기대평|응원글|comment/i.test(clues);
    }
    // AI drafts are offered only for events in the user's saved list.
    function launch(e, detail = false) {
        if (!e.saved)
            return '';
        return '<button type="button" class="commentLaunch" data-comment-id="' + esc(e.id) + '" aria-haspopup="dialog" aria-label="' +
            esc(e.title) + ' 댓글 도우미">' + icon('sparkles', 16) + (detail ? '댓글 응모 · AI 초안' : '댓글 초안') + '</button>';
    }
    function active(s) {
        return !!s && s.actor === account() && s.dialog.open && !s.controller.signal.aborted;
    }
    function current(s) {
        if (!active(s))
            throw new Error();
    }
    function feedback(s, text, error = false) {
        s.note.textContent = text;
        s.note.toggleAttribute('data-error', error);
    }
    function dismiss(s, force = false) {
        if (!s)
            return true;
        if (!force && s.dirty && !confirm('저장하지 않은 변경 사항이 사라져요. 닫을까요?'))
            return false;
        s.controller.abort();
        s.dialog.oninput = s.dialog.onclose = s.dialog.oncancel = null;
        s.dialog.close();
        s.dialog.replaceChildren();
        s.dialog.removeAttribute('aria-busy');
        if (s === editor)
            editor = null;
        if (s === preferences)
            preferences = null;
        return true;
    }
    function reset() {
        dismiss(preferences, true);
        dismiss(editor, true);
    }
    function session(dialog, prefix, update, usePrefs) {
        const s = { actor: account(), dialog, controller: new AbortController(), dirty: false, busy: false,
            loaded: false, conflict: false, update, usePrefs, note: byId(prefix + 'Note'), reload: byId(prefix + 'Reload') };
        byId(prefix + 'Close').onclick = () => dismiss(s);
        dialog.oncancel = ev => { ev.preventDefault(); dismiss(s); };
        dialog.onclose = () => { if (!dialog.open)
            dismiss(s, true); };
        dialog.showModal();
        return s;
    }
    // Validate API data before it can replace a local draft or the settings being edited.
    const object = (v) => typeof v === 'object' && v !== null;
    const strings = (v) => Array.isArray(v) && v.every(t => typeof t === 'string');
    function validPreferences(p) {
        return object(p) && typeof p.instagram === 'string' && typeof p.facebook === 'string' && strings(p.friends) &&
            typeof p.interests === 'string' && typeof p.tone === 'string' && typeof p.emoji === 'boolean';
    }
    function validAnalysis(a) {
        return typeof a.platform === 'string' && typeof a.kind === 'string' && typeof a.url === 'string' &&
            typeof a.mentions === 'number' && strings(a.hashtags) && Array.isArray(a.tasks) &&
            a.tasks.every(t => object(t) && typeof t.key === 'string' && typeof t.label === 'string');
    }
    function validDocument(d) {
        return object(d) && typeof d.url === 'string' && typeof d.text === 'string' && strings(d.checked);
    }
    async function request(s, body) {
        current(s);
        const controller = new AbortController();
        const abort = () => controller.abort();
        s.controller.signal.addEventListener('abort', abort, { once: true });
        const timer = setTimeout(abort, body.action === 'draft' ? 75000 : 20000);
        try {
            const res = await fetch('/api/cloud?op=comment', {
                method: 'POST', credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
                headers: { 'Content-Type': 'application/json', 'X-Lucky-Account': s.actor }, body: JSON.stringify(body)
            });
            current(s);
            if (res.status === 401) {
                MemberProfile.close();
                location.replace('/');
                throw new Error();
            }
            if (res.status === 409) {
                s.conflict = true;
                s.reload.hidden = false;
            }
            if (!res.ok)
                throw res;
            const value = await res.json();
            current(s);
            if (!object(value) || value.error)
                throw res;
            if (body.action === 'draft' && strings(value.drafts))
                return { drafts: value.drafts };
            if (body.action === 'analyze' && validAnalysis(value))
                return value;
            const { rev, preferences, document } = value;
            if (typeof rev === 'number' && Number.isSafeInteger(rev) && rev >= 0) {
                if ((body.action === 'load' || body.action === 'save') && validDocument(document))
                    return { rev, document };
                if ((body.action === 'prefs' || body.action === 'savePrefs') && validPreferences(preferences))
                    return { rev, preferences };
            }
            throw new Error('Invalid comment response');
        }
        finally {
            clearTimeout(timer);
            s.controller.signal.removeEventListener('abort', abort);
        }
    }
    const messages = {
        409: '저장본이 변경됐어요. 현재 내용을 확인한 후 다시 불러오세요.',
        422: '입력한 내용과 링크를 확인해 주세요. 개인정보는 제외해 주세요.',
        429: '요청이 많아요. 잠시 후 다시 시도해 주세요.'
    };
    async function work(s, waiting, operation) {
        if (!active(s) || s.busy)
            return;
        s.busy = true;
        s.dialog.setAttribute('aria-busy', 'true');
        const controls = [...s.dialog.querySelectorAll('button:not(:disabled),input:not(:disabled),textarea:not(:disabled),select:not(:disabled)')]
            .filter(el => !el.id.endsWith('Close'));
        controls.forEach(el => el.disabled = true);
        feedback(s, waiting);
        try {
            const success = await operation();
            if (active(s))
                feedback(s, success || '');
        }
        catch (err) {
            if (!active(s))
                return;
            if (!s.loaded)
                s.reload.hidden = false;
            const message = err instanceof Response && messages[err.status];
            feedback(s, message || '처리하지 못했어요. 잠시 후 다시 시도해 주세요.', true);
        }
        finally {
            if (active(s)) {
                s.busy = false;
                s.dialog.removeAttribute('aria-busy');
                controls.forEach(el => el.disabled = false);
                s.update();
            }
        }
    }
    function openSettings() {
        if (preferences || editor?.busy)
            return;
        settings.innerHTML =
            '<div class="cmHead"><h2 id="cpHeading">댓글 설정</h2>' +
                '<button id="cpClose" class="icon" aria-label="댓글 설정 닫기">' + icon('x', 21) + '</button></div>' +
                '<div class="cpBody"><p>웹과 앱에서 함께 사용할 설정이에요. 모든 항목은 선택 사항입니다.</p>' +
                '<div id="cpSummary" hidden><div id="cpMask"></div><button class="outline" id="cpEdit">설정 수정</button></div>' +
                '<div id="cpFields" hidden>' +
                '<label>내 인스타그램 아이디<input id="cpIg" autocomplete="off" placeholder="@아이디" maxlength="31"></label>' +
                '<label>내 페이스북 프로필 주소<input id="cpFb" type="url" autocomplete="off" placeholder="https://www.facebook.com/…"></label>' +
                '<label>인스타그램 친구 · 최대 10명<textarea id="cpFriends" rows="2" autocomplete="off" placeholder="@아이디를 쉼표나 공백으로 구분해 주세요"></textarea></label>' +
                '<small>동의한 친구의 아이디만 저장해 주세요. 페이스북 친구는 게시물에서 직접 선택하세요.</small>' +
                '<label>관심사<input id="cpInterests" maxlength="150" autocomplete="off" placeholder="예) 산책, 동네 도서관"></label>' +
                '<div class="cmFlex"><label>말투 ' + toneSelect('cpTone') + '</label><label><input type="checkbox" id="cpEmoji"> 이모지 사용</label></div>' +
                '<div class="cmFlex"><button class="outline" id="cpCancel">취소</button><button class="primary" id="cpSave">설정 저장</button></div></div>' +
                '<small>아이디와 프로필 주소는 AI에 보내지 않아요. 관심사는 초안 작성 시 선택하면 함께 전송됩니다.</small>' +
                '<p id="cpNote" role="status"></p><button id="cpReload" hidden class="outline">저장본 불러오기</button></div>';
        let saved;
        const s = preferences = session(settings, 'cp', () => { cp('Save').disabled = s.conflict; });
        function render(value) {
            const p = value.preferences;
            const lines = [['인스타그램', p.instagram ? '@' + p.instagram[0] + '•••' : '미등록'],
                ['페이스북', p.facebook ? '프로필 등록됨' : '미등록'], ['인스타그램 친구', p.friends.length + '명'],
                ['관심사', p.interests ? '등록됨' : '미등록'], ['말투', p.tone + (p.emoji ? ' · 이모지 사용' : '')]];
            cp('Mask').innerHTML = lines.map(([k, v]) => '<div><span>' + k + '</span><strong>' + esc(v) + '</strong></div>').join('');
            cp('Summary').hidden = false;
            cp('Fields').hidden = true;
            for (const k of ['Ig', 'Fb', 'Friends', 'Interests'])
                cp(k).value = '';
            saved = value;
            s.loaded = true;
            s.dirty = s.conflict = false;
            s.reload.hidden = true;
        }
        cp('Edit').onclick = () => {
            if (!saved)
                return;
            const p = saved.preferences;
            cp('Ig').value = p.instagram;
            cp('Fb').value = p.facebook;
            cp('Friends').value = p.friends.map(id => '@' + id).join(', ');
            cp('Interests').value = p.interests;
            cp('Tone').value = p.tone;
            cp('Emoji').checked = p.emoji;
            cp('Summary').hidden = true;
            cp('Fields').hidden = false;
            cp('Ig').focus();
            feedback(s, '');
        };
        cp('Fields').oninput = () => { s.dirty = true; };
        cp('Cancel').onclick = () => { if (!saved)
            return; render(saved); feedback(s, ''); cp('Edit').focus(); };
        cp('Save').onclick = () => {
            if (!saved || s.conflict)
                return;
            const { rev } = saved;
            const instagram = handle(cp('Ig').value), facebook = cp('Fb').value.trim();
            const friends = [...new Set(cp('Friends').value.split(/[\s,]+/).filter(Boolean).map(handle))];
            const interests = cp('Interests').value.trim();
            if ((cp('Ig').value.trim() && !validHandle(instagram)) || friends.some(id => !validHandle(id)) || friends.length > 10)
                return feedback(s, '아이디는 영문, 숫자, 밑줄, 마침표로 입력하고 친구는 최대 10명까지 지정하세요.', true);
            if (facebook && !/^https:\/\/(?:(?:www|m)\.)?facebook\.com\/(?:profile\.php\?id=\d{1,30}|[a-z0-9][a-z0-9.]{0,99}\/?)$/i.test(facebook))
                return feedback(s, '페이스북 프로필 주소를 확인해 주세요.', true);
            if (sensitive.test(interests))
                return feedback(s, '관심사에는 개인정보, 링크, 태그를 넣지 마세요.', true);
            const preferences = { instagram, facebook, friends, tone: cp('Tone').value, interests, emoji: cp('Emoji').checked };
            work(s, '저장하고 있어요.', async () => {
                const result = await request(s, { action: 'savePrefs', rev, preferences });
                render(result);
                if (active(editor))
                    editor.usePrefs?.(result.preferences);
                return '댓글 설정을 저장했어요.';
            });
        };
        function reload() {
            if (s.dirty && !confirm('수정 중인 내용을 지우고 다시 불러올까요?'))
                return;
            work(s, '설정을 불러오고 있어요.', async () => render(await request(s, { action: 'prefs' })));
        }
        s.reload.onclick = reload;
        reload();
    }
    function markup() {
        return '<div class="cmHead">' +
            '<h2 id="cmHeading">' + icon('sparkles', 20) + '댓글 도우미</h2><span id="cmTitle"></span>' +
            '<button type="button" data-comment-prefs aria-haspopup="dialog">댓글 설정</button>' +
            '<button class="icon" id="cmClose" aria-label="댓글 도우미 닫기">' + icon('x', 22) + '</button></div>' +
            '<div id="cmTabs" class="cmFlex"><button aria-controls="cmEditor" aria-pressed="true">댓글 작성</button>' +
            '<button aria-controls="cmOriginal" aria-pressed="false">원문 · 참여 조건</button></div>' +
            '<div class="cmGrid"><section id="cmEditor" class="cmPane" aria-labelledby="cmLeft">' +
            '<div class="cmBar"><h3 id="cmLeft">AI 댓글 초안</h3><span id="cmKind"></span></div>' +
            '<div class="cmBody"><label>주제 또는 질문<input id="cmTopic" autocomplete="off" maxlength="300" placeholder="예) 봄 축제에서 기대되는 점"></label>' +
            '<label>내 의견 또는 퀴즈 정답<textarea id="cmNotes" rows="2" maxlength="300" placeholder="퀴즈는 확인한 정답을 적어 주세요. 댓글 맨 앞에 그대로 붙어요."></textarea></label>' +
            '<div class="cmFlex cmStyles"><label>말투 ' + toneSelect('cmTone') + '</label>' +
            '<label><input type="checkbox" id="cmEmoji"> 이모지</label>' +
            '<label id="cmUseLabel" hidden><input type="checkbox" id="cmUse"> 내 관심사 반영</label></div>' +
            '<label class="cmAgree"><input type="checkbox" id="cmConsent">주제, 내 의견, 말투와 선택한 설정을 Vercel AI Gateway를 통해 NVIDIA 모델에 보내는 데 동의합니다. 전송한 내용은 보관될 수 있어요. 개인정보는 제외해 주세요.</label>' +
            '<button class="primary" id="cmDraft" disabled>' + icon('sparkles', 17) + '초안 3개 만들기</button>' +
            '<div id="cmOptions" hidden></div>' +
            '<div class="cmBar"><label for="cmText">최종 댓글</label><span id="cmCount"></span></div>' +
            '<textarea id="cmText" maxlength="1000" rows="4" placeholder="직접 작성하거나 위에서 초안을 선택해 다듬어 보세요."></textarea>' +
            '<div id="cmExtras" hidden><div id="cmHashtags"></div><div id="cmFriends"></div>' +
            '<button id="cmAppend" class="outline">선택한 태그 넣기</button></div>' +
            '<small id="cmWarning"></small></div></section>' +
            '<section id="cmOriginal" class="cmPane" aria-labelledby="cmRight">' +
            '<div class="cmBar"><h3 id="cmRight">원문 · 참여 조건</h3><span id="cmPlatform"></span></div>' +
            '<div class="cmBody"><label>게시물 링크<input id="cmUrl" type="url" autocomplete="off" maxlength="2048" placeholder="인스타그램 또는 페이스북 게시물 주소"></label>' +
            '<label>게시물 내용<textarea id="cmSource" maxlength="4000" rows="5" placeholder="공개된 게시물의 응모 방법을 붙여 넣으세요."></textarea></label>' +
            '<small>수집한 안내 문구에서 조건을 찾아요. 누락된 내용은 직접 붙여 넣으세요. 원문은 저장하지 않아요.</small>' +
            '<button class="outline" id="cmAnalyze">' + icon('refresh', 16) + '참여 조건 다시 찾기</button>' +
            '<div class="cmBar"><h3>참여 체크리스트</h3><span id="cmProgress"></span></div>' +
            '<div id="cmTasks"></div><button type="button" id="cmProof">' + icon('camera', 16) + '구독 인증 캡처</button><small>실제로 마친 항목만 체크하세요. 댓글은 게시물에서 직접 등록해야 해요.</small></div></section></div>' +
            '<div class="cmFoot"><div class="cmFeedback"><p id="cmNote" role="status"></p>' +
            '<button id="cmReload" hidden>저장본 불러오기</button></div>' +
            '<div class="cmFlex"><button id="cmDetail">참여 기록</button><button id="cmClear">지우기</button>' +
            '<button class="outline" id="cmSave">저장</button><button class="outline" id="cmCopy">댓글 복사</button>' +
            '<a class="primary" id="cmOpen" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" aria-disabled="true">게시물 열기' + icon('right', 15) + '</a></div></div>';
    }
    function open(e) {
        if (editor)
            return;
        panel.innerHTML = markup();
        const s = editor = session(panel, 'cm', update, usePrefs);
        const id = e.id;
        let analysis = {}, prefs = { friends: [], interests: '' };
        let initial = '', rev = 0;
        cm('Title').textContent = e.title;
        cm('Source').value = [e.title, e.steps, e.details].filter(Boolean).join('\n').slice(0, 4000);
        const clean = String(e.title || '').replace(/https?:\/\/\S+|[@#]\S+/gi, '').trim();
        cm('Topic').value = sensitive.test(clean) ? '' : clean.slice(0, 300);
        const tabs = cm('Tabs').querySelectorAll('button');
        function page(index) {
            panel.dataset.side = String(index);
            tabs.forEach((b, i) => b.setAttribute('aria-pressed', String(index === i)));
        }
        page(0);
        tabs.forEach((b, i) => b.onclick = () => page(i));
        const checked = () => [...cm('Tasks').querySelectorAll(':checked')].map(el => el.value);
        const record = () => ({ url: cm('Url').value.trim(), text: cm('Text').value, checked: checked() });
        const url = () => postLink(cm('Url').value.trim());
        cm('Proof').onclick = () => ProofEvents.open({ ...e, steps: cm('Source').value,
            relatedLinks: [url(), e.steps || '', ...(e.relatedLinks || [])] });
        function network(link = url()) {
            return link ? (link.includes('instagram.com/') ? 'instagram' : 'facebook') : analysis.platform;
        }
        function tokenList() {
            return [...cm('Extras').querySelectorAll('input:checked')].map(el => el.dataset.friend !== undefined ? '@' + prefs.friends[Number(el.dataset.friend)] : el.value);
        }
        function tokensIn(text) {
            const matches = text.match(/[@#][\p{L}\p{M}\p{N}_.]+/gu) || [];
            return new Set(matches.map(t => t.toLowerCase().replace(/\.+$/, '')));
        }
        function missing(platform = network(), selected = tokenList()) {
            const result = [];
            const set = tokensIn(cm('Text').value);
            const count = [...set].filter(t => t.startsWith('@')).length;
            const keys = (analysis.tasks || []).map(t => t.key);
            if (keys.includes('hashtag') && ![...set].some(t => t.startsWith('#')))
                result.push('필수 해시태그를 확인하세요.');
            if (analysis.mentions || keys.includes('tag')) {
                const min = analysis.mentions || 0;
                if (platform === 'facebook')
                    result.push('페이스북에서 친구를 직접 선택하세요.');
                else if (!min && !count)
                    result.push('태그할 계정을 확인하세요.');
                else if (count < min)
                    result.push('친구 ' + min + '명 이상을 태그해 주세요.');
            }
            if (selected.some(t => !set.has(t.toLowerCase())))
                result.push('선택한 태그를 넣어 주세요.');
            return result.join(' ');
        }
        function update() {
            const recordNow = record(), link = postLink(recordNow.url);
            const platform = network(link), selected = tokenList();
            const invalid = !!recordNow.url && !link;
            const text = recordNow.text;
            s.dirty = s.loaded && JSON.stringify(recordNow) !== initial;
            cm('Count').textContent = (s.dirty ? '저장 전 · ' : '') + Array.from(text).length + ' / 1,000';
            cm('Progress').textContent = recordNow.checked.length + ' / ' + cm('Tasks').childElementCount;
            cm('Platform').textContent = platform === 'instagram' ? '인스타그램' : platform === 'facebook' ? '페이스북' : '';
            cm('Open').setAttribute('aria-disabled', String(!link));
            if (link)
                cm('Open').href = link;
            else
                cm('Open').removeAttribute('href');
            cm('Url').setAttribute('aria-invalid', String(invalid));
            cm('Warning').textContent = invalid ? '인스타그램 또는 페이스북의 개별 게시물 링크를 입력하세요.' : missing(platform, selected);
            cm('Save').disabled = !s.loaded || !!s.conflict || invalid || !s.dirty;
            cm('Clear').disabled = !s.loaded || !!s.conflict;
            cm('Draft').disabled = !cm('Consent').checked || !cm('Topic').value.trim();
            cm('Copy').disabled = !text.trim();
            cm('Append').disabled = !selected.length;
        }
        function extras() {
            const tags = analysis.hashtags || [];
            const friends = network() === 'instagram' ? prefs.friends : [];
            cm('Hashtags').innerHTML = tags.length ? '<strong>추천 해시태그</strong><div class="cmFlex">' +
                tags.map(t => '<label><input type="checkbox" value="' + esc(t) + '">' + esc(t) + '</label>').join('') + '</div>' : '';
            cm('Friends').innerHTML = friends.length ? '<strong>친구 선택</strong><div class="cmFlex">' +
                friends.map((id, i) => '<label><input type="checkbox" data-friend="' + i + '">' +
                    esc('@' + id.slice(0, 2) + '•••' + (id.length > 4 ? id.slice(-1) : '')) + '</label>').join('') + '</div>' : '';
            cm('Extras').hidden = !tags.length && !friends.length;
        }
        function usePrefs(p) {
            prefs = p;
            cm('Tone').value = p.tone;
            cm('Emoji').checked = p.emoji;
            cm('Use').checked = false;
            cm('UseLabel').hidden = !p.interests;
            cm('Consent').checked = false;
            extras();
            if (!s.busy)
                update();
        }
        function renderAnalysis(value, done) {
            analysis = value;
            cm('Kind').textContent = analysis.kind || '';
            const taskMap = new Map((analysis.tasks || []).map(t => [t.key, t.label]));
            if (!taskMap.has('comment'))
                taskMap.set('comment', tasks.comment);
            for (const key of done)
                if (!taskMap.has(key) && Object.hasOwn(tasks, key))
                    taskMap.set(key, tasks[key]);
            cm('Tasks').innerHTML = Array.from(taskMap, ([k, v]) => '<label><input type="checkbox" value="' + esc(k) + '" ' + (done.includes(k) ? 'checked' : '') + '>' + esc(v) + '</label>').join('');
            extras();
        }
        async function analyze() {
            const source = cm('Source').value.trim();
            if (cm('Url').value.trim() && !url()) {
                page(1);
                return '인스타그램 또는 페이스북의 개별 게시물 링크를 입력하세요.';
            }
            const value = await request(s, { action: 'analyze', id, source, url: url() });
            if (value.url)
                cm('Url').value = postLink(value.url);
            renderAnalysis(value, checked());
            return '참여 조건을 원문과 비교해 주세요.';
        }
        function display(value) {
            const doc = value.document;
            cm('Text').value = doc.text;
            cm('Url').value = doc.url;
            rev = value.rev;
            s.loaded = true;
            s.conflict = false;
            s.reload.hidden = true;
            renderAnalysis(analysis, doc.checked);
            initial = JSON.stringify(record());
        }
        function load() {
            if (s.dirty && !confirm('수정 중인 내용을 지우고 저장본을 불러올까요?'))
                return;
            work(s, '댓글과 참여 조건을 불러오고 있어요.', async () => {
                display(await request(s, { action: 'load', id }));
                if (rev === 0 && !cm('Url').value) {
                    cm('Url').value = eventPost(e);
                    initial = JSON.stringify(record());
                }
                try {
                    usePrefs((await request(s, { action: 'prefs' })).preferences);
                }
                catch {
                    current(s);
                    if (s.conflict)
                        throw new Error();
                }
                if (rev > 0 && !cm('Url').value)
                    return '저장한 댓글을 불러왔어요. 원문에서 참여 조건을 다시 확인할 수 있어요.';
                if (cm('Source').value.trim() || url()) {
                    const status = await analyze();
                    initial = JSON.stringify(record());
                    return status;
                }
                return;
            });
        }
        s.reload.onclick = load;
        cm('Analyze').onclick = () => work(s, '참여 조건을 찾고 있어요.', analyze);
        function save(clear) {
            if (!s.loaded || s.conflict)
                return;
            const doc = clear ? { url: '', text: '', checked: [] } : record();
            if (doc.url && !url())
                return;
            if (doc.url)
                doc.url = url();
            work(s, '저장하고 있어요.', async () => {
                const result = await request(s, { action: 'save', id, rev, document: doc });
                if (clear) {
                    analysis = {};
                    cm('Options').replaceChildren();
                    cm('Options').hidden = true;
                    cm('Consent').checked = false;
                    cm('Notes').value = '';
                }
                display(result);
                return clear ? '저장한 댓글, 링크와 체크 표시를 지웠어요.' : '댓글과 참여 조건을 저장했어요. 응모 완료는 직접 기록해 주세요.';
            });
        }
        cm('Save').onclick = () => save(false);
        cm('Clear').onclick = () => { if (confirm('이 이벤트에 저장한 댓글, 링크와 체크 표시를 지울까요?'))
            save(true); };
        cm('Detail').onclick = () => {
            if (!dismiss(s))
                return;
            if (!modal.open)
                details(eventById(id) || e);
            const state = modal.querySelector('#record select[name=state]');
            state?.scrollIntoView({ block: 'center' });
            state?.focus();
        };
        cm('Copy').onclick = async () => {
            if (!active(s))
                return;
            const alert = missing();
            if (alert && !confirm(alert + '\n지금 작성한 댓글을 그대로 복사할까요?'))
                return;
            try {
                await navigator.clipboard.writeText(cm('Text').value);
                if (active(s))
                    feedback(s, '복사했어요. 게시물에 직접 붙여 넣고 등록해 주세요.');
            }
            catch {
                if (!active(s))
                    return;
                page(0);
                cm('Text').select();
                feedback(s, '클립보드를 사용할 수 없어요. 선택한 내용을 직접 복사하세요.', true);
            }
        };
        cm('Append').onclick = () => {
            const text = cm('Text').value.trimEnd();
            const ids = tokensIn(text);
            const extra = tokenList().filter(t => !ids.has(t.toLowerCase()));
            if (!extra.length)
                return feedback(s, '선택한 태그가 이미 들어 있어요.');
            const updated = [text, extra.join(' ')].filter(Boolean).join('\n');
            if (Array.from(updated).length > 1000)
                return feedback(s, '태그를 포함해 1,000자 이내로 작성하세요.', true);
            cm('Text').value = updated;
            update();
            feedback(s, '태그를 추가했어요. 실제 아이디와 맞는지 확인하세요.');
        };
        cm('Draft').onclick = () => {
            const topic = cm('Topic').value.trim(), notes = cm('Notes').value.trim();
            const interests = cm('Use').checked ? prefs.interests : '';
            if (!topic || !cm('Consent').checked)
                return;
            if ([topic, notes, interests].some(v => sensitive.test(v)))
                return feedback(s, '주제, 의견, 관심사에서 개인정보와 링크, 태그를 빼 주세요.', true);
            if (/퀴즈|정답|초성\s*맞|빈칸\s*맞|\bquiz\b/i.test(topic) && !notes)
                return feedback(s, '퀴즈 정답을 내 의견 칸에 입력해 주세요.', true);
            const body = { action: 'draft', id, topic, notes, tone: cm('Tone').value, interests, emoji: cm('Emoji').checked, consent: true };
            cm('Consent').checked = false;
            work(s, '댓글 초안 세 개를 작성하고 있어요.', async () => {
                const value = await request(s, body);
                const box = cm('Options');
                box.replaceChildren();
                value.drafts.forEach((text, i) => {
                    const b = document.createElement('button');
                    b.innerHTML = '<b>' + (i + 1) + '</b><span>' + esc(text) + '</span>';
                    b.onclick = () => {
                        if (cm('Text').value && cm('Text').value !== text && !confirm('작성 중인 댓글을 이 초안으로 바꿀까요?'))
                            return;
                        cm('Text').value = text;
                        update();
                        cm('Text').focus();
                    };
                    box.append(b);
                });
                box.hidden = false;
                box.scrollIntoView({ block: 'nearest' });
                return '마음에 드는 문장을 골라 최종 댓글을 다듬어 주세요.';
            });
        };
        panel.oninput = ev => {
            if (!(ev.target instanceof Element))
                return;
            if (ev.target === cm('Url')) {
                analysis = {};
                cm('Kind').textContent = '';
                extras();
                cm('Platform').textContent = '';
            }
            if (['cmTopic', 'cmNotes', 'cmTone', 'cmEmoji', 'cmUse'].includes(ev.target.id))
                cm('Consent').checked = false;
            if (!s.busy)
                update();
        };
        update();
        load();
    }
    document.addEventListener('click', ev => {
        if (!account() || document.body.classList.contains('signedOut'))
            return;
        if (!(ev.target instanceof Element))
            return;
        const button = ev.target.closest('button');
        if (button?.hasAttribute('data-comment-prefs'))
            openSettings();
        else if (button?.dataset.commentId) {
            const event = eventById(button.dataset.commentId);
            if (event)
                open(event);
        }
    });
    window.addEventListener('beforeunload', ev => {
        if (editor?.dirty || preferences?.dirty) {
            ev.preventDefault();
            ev.returnValue = true;
        }
    });
    window.addEventListener('pagehide', reset);
    return { eligible, launch, reset, postLink };
})();
