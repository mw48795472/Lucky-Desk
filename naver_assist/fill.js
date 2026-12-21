// Generated from src/naver_assist/fill.ts by npm run build.
"use strict";
function sensitive(value) {
    const text = value.normalize('NFKC').replace(/[\s\u200B-\u200F\uFEFF]+/g, '');
    return /개인정보|동의|성명|성함|이름|연락처|전화|휴대폰|핸드폰|생년|생일|거주지|이메일|메일주소|계좌|아이디|인증번호|비밀번호|성별|연령|주민번호|주민등록|수령인|주소|나이|배송지|학번|닉네임|계정|본인인증|여권|카드번호|카카오톡|카톡|서명|소속|우편번호|e-?mail|password|phone|fullname|username|nickname|^name$|consent|address|birth|passport|@|:\/\/|www\.|(?:\d[().+-]*){8}/i.test(text);
}
// Shared by the extension worker, the isolated page and the Android WebView.
// Importing this file in a worker must not access browser DOM objects.
// The extension never accepts a personal payload. Only the Android app opts in.
function validNaverPayload(value, allowPersonal = false) {
    function shape(obj, keys) {
        return !!obj && typeof obj === 'object' && !Array.isArray(obj) && Object.keys(obj).sort().join(',') === keys;
    }
    function validText(text, limit) {
        return typeof text === 'string' && text.length <= limit * 2 && !!text.trim() &&
            Array.from(text).length <= limit && !/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F\uD800-\uDFFF]/u.test(text) &&
            (personal || !sensitive(text));
    }
    const personal = allowPersonal && shape(value, 'personal,rows,url') && value.personal === true;
    if (!(personal || shape(value, 'rows,url')) || typeof value.url !== 'string' ||
        !/^https:\/\/form\.naver\.com\/response\/[A-Za-z0-9_-]{5,100}$/.test(value.url) ||
        !Array.isArray(value.rows) || !value.rows.length || value.rows.length > 12)
        return false;
    const rows = value.rows;
    const ids = new Set();
    const questions = new Set();
    for (const row of rows) {
        if (!shape(row, 'answer,page,qid,question,type') ||
            !validText(row.question, 600) || !validText(row.answer, 1000) ||
            typeof row.page !== 'number' || !Number.isSafeInteger(row.page) || row.page < 1 ||
            (row.type !== 'SHORT_TEXT' && row.type !== 'LONG_TEXT') ||
            typeof row.qid !== 'string' || !/^[1-9][0-9]{0,9}$/.test(row.qid) ||
            ids.has(row.qid) || questions.has(row.question))
            return false;
        ids.add(row.qid);
        questions.add(row.question);
    }
    return true;
}
// The extension's isolated world and the Android WebView both call this once.
// Keep answers in memory only. There is no submit, navigation or network path.
function installLuckBunnyNaver(payload, allowPersonal) {
    'use strict';
    if (!validNaverPayload(payload, allowPersonal === true))
        return false;
    const personal = payload.personal === true;
    const origin = 'https://form.naver.com';
    const { url } = payload;
    const validLocation = () => window.top === window && location.origin === origin &&
        origin + location.pathname === url && location.href === url;
    if (!validLocation())
        return false;
    const pending = new Map(payload.rows.map(row => [row.question, row]));
    payload = null;
    const groupSelector = '.nsv_survey_item.nsv_survey_question[role="group"]';
    const inner = ':scope > .nsv_survey_item_inner > ';
    const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')?.set;
    if (!setter)
        return false;
    const navigation = 'navigation' in window && window.navigation instanceof EventTarget ? window.navigation : undefined;
    const lifetime = 15 * 60 * 1000;
    const deadline = Date.now() + lifetime;
    const observer = new MutationObserver(schedule);
    const expiry = setTimeout(stop, lifetime);
    let queued = 0;
    let stopped = false;
    function titleOf(group) {
        const labels = group.querySelectorAll(inner + 'strong.nsv_survey_reply_question_title[role="heading"]');
        if (labels.length !== 1)
            return '';
        const copy = labels[0].cloneNode(true);
        if (!(copy instanceof Element))
            return '';
        // The visible ordinal is not the Naver question ID.
        copy.querySelectorAll('.nsv_survey_question_required_text,.nsv_survey_reply_question_title_highlight')
            .forEach(item => item.remove());
        return copy.textContent.trim();
    }
    function currentPage() {
        const markers = document.querySelectorAll('.nsv_survey_reply_progress_bar_text');
        if (!markers.length)
            return 1;
        if (markers.length !== 1)
            return 0;
        const match = /^([1-9]\d*)\s*\/\s*([1-9]\d*)$/.exec(markers[0].textContent.trim());
        return match && Number(match[1]) <= Number(match[2]) ? Number(match[1]) : 0;
    }
    function visible(field) {
        if (!field.isConnected || !field.getClientRects().length ||
            field.closest('[hidden],[inert],[aria-hidden=true],[aria-disabled=true],[aria-readonly=true]'))
            return false;
        const rect = field.getBoundingClientRect();
        if (!rect.width || !rect.height)
            return false;
        for (let node = field; node; node = node.parentElement) {
            const style = getComputedStyle(node);
            if (style.visibility !== 'visible' || style.opacity === '0' || style.display === 'none')
                return false;
        }
        return true;
    }
    function allowed() {
        return !stopped && validLocation() && Date.now() < deadline;
    }
    // Do not restore a user's edits, including an intentional clear before a scan.
    function edited(event) {
        const group = event.target instanceof HTMLTextAreaElement && event.target.closest(groupSelector);
        if (group)
            pending.delete(titleOf(group));
    }
    function stop() {
        stopped = true;
        pending.clear();
        observer.disconnect();
        clearTimeout(expiry);
        clearTimeout(queued);
        window.removeEventListener('pagehide', stop);
        window.removeEventListener('popstate', schedule);
        window.removeEventListener('hashchange', schedule);
        navigation?.removeEventListener('currententrychange', schedule);
        document.removeEventListener('input', edited, true);
        document.removeEventListener('change', edited, true);
    }
    function schedule() {
        if (!allowed() || !pending.size)
            return stop();
        if (!queued)
            queued = setTimeout(scan, 80);
    }
    function scan() {
        queued = 0;
        if (!allowed())
            return stop();
        const forms = document.querySelectorAll('form.nsv_survey_reply');
        if (forms.length !== 1)
            return;
        const form = forms[0];
        const groups = new Map();
        // Naver renders future pages with display:none. Count those duplicates too.
        for (const group of form.querySelectorAll(':scope > ' + groupSelector)) {
            const title = titleOf(group);
            if (pending.has(title))
                groups.set(title, groups.has(title) ? null : group);
        }
        for (const [title, group] of groups) {
            if (!allowed())
                return stop();
            const row = pending.get(title);
            if (!row || !group)
                continue;
            const fields = group.querySelectorAll(inner + '.nsv_survey_question_text > textarea.nsv_survey_question_input_text');
            if (fields.length !== 1)
                continue;
            const field = fields[0];
            const short = row.type === 'SHORT_TEXT';
            if (field.form !== form || field.classList.contains('nsv_survey_question_short_answer') !== short ||
                field.classList.contains('nsv_survey_question_essay') === short)
                continue;
            if (field.id && field.id !== 'nsv-survey-question-' + row.qid + (short ? '-short-text-input' : '-long-text-input'))
                continue;
            if (field.value || field.defaultValue || field === document.activeElement) {
                pending.delete(title);
                continue;
            }
            const description = group.querySelector(inner + '.nsv_survey_reply_question_description');
            if (row.page !== currentPage() || titleOf(group) !== title || (!personal && sensitive(description?.textContent || '')) ||
                field.matches(':disabled,[readonly]') || !visible(field) ||
                (field.maxLength >= 0 && row.answer.length > field.maxLength))
                continue;
            pending.delete(title);
            setter?.call(field, row.answer);
            field.dispatchEvent(new Event('input', { bubbles: true, composed: true }));
            if (!allowed())
                return stop();
            if (!field.isConnected || field.value !== row.answer)
                continue;
            field.dispatchEvent(new Event('change', { bubbles: true }));
            if (!allowed())
                return stop();
            if (!field.isConnected || field.value !== row.answer)
                continue;
            const note = document.createElement('small');
            note.textContent = 'Luck Bunny 초안 · 제출 전에 답변을 확인하세요.';
            note.setAttribute('role', 'status');
            field.parentElement?.after(note);
            field.addEventListener('input', () => note.remove(), { once: true });
        }
        if (!pending.size)
            stop();
    }
    window.addEventListener('pagehide', stop);
    window.addEventListener('popstate', schedule);
    window.addEventListener('hashchange', schedule);
    navigation?.addEventListener('currententrychange', schedule);
    document.addEventListener('input', edited, true);
    document.addEventListener('change', edited, true);
    observer.observe(document.documentElement, {
        childList: true, subtree: true, characterData: true, attributes: true,
        attributeFilter: ['class', 'style', 'hidden', 'aria-hidden', 'inert', 'disabled', 'readonly']
    });
    schedule();
    return true;
}
