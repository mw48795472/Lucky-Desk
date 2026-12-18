// Generated from src/cloud_survey/survey-release/static/survey-platforms.ts by npm run build.
'use strict';
// Form providers can appear inside a post from a different event platform.
const SurveyPlatforms = (() => {
    const fixed = ['', '네이버폼', '구글폼', '댓글형', '구독 인증'];
    let selection = '';
    function names(event) {
        const platforms = new Set();
        const name = String(event.platform || '').trim();
        if (name)
            platforms.add(name);
        const links = SurveyDraft.links(event);
        if (links.some(u => u.startsWith('https://form.naver.com/')) || /네이버\s*폼|naver\s*form/i.test(name)) {
            platforms.add('네이버폼');
        }
        if (links.some(u => /^https:\/\/(?:docs\.google\.com|forms\.gle)\//.test(u)) || /구글\s*(?:폼|설문)|google\s*form/i.test(name)) {
            platforms.add('구글폼');
        }
        if (CommentDraft.eligible(event))
            platforms.add('댓글형');
        if (ProofEvents.eligible(event))
            platforms.add('구독 인증');
        return platforms;
    }
    function filter(rows, refresh) {
        const bar = document.getElementById('surveyPlatforms');
        if (!bar)
            return rows;
        const counts = new Map();
        const count = (name) => counts.get(name) ?? 0;
        const filtered = rows.filter(row => {
            const providers = names(row);
            for (const name of providers)
                counts.set(name, count(name) + 1);
            return !selection || providers.has(selection);
        });
        const select = bar.querySelector('select') ?? document.createElement('select');
        if (!select.parentElement) {
            const choose = (value) => {
                selection = value;
                refresh();
            };
            for (const value of fixed) {
                const button = document.createElement('button');
                button.type = 'button';
                button.value = value;
                button.textContent = value || '전체 플랫폼';
                button.append(document.createElement('span'));
                button.onclick = () => choose(value);
                bar.append(button);
            }
            select.setAttribute('aria-label', '다른 응모 플랫폼');
            select.onchange = () => choose(select.value);
            bar.append(select);
        }
        for (const button of bar.querySelectorAll('button')) {
            button.setAttribute('aria-pressed', String(selection === button.value));
            const badge = button.querySelector('span');
            if (badge)
                badge.textContent = String(button.value ? count(button.value) : rows.length);
        }
        const rest = [...counts.keys()].filter(name => !fixed.includes(name)).sort((a, b) => a.localeCompare(b, 'ko'));
        if (!fixed.includes(selection) && !counts.has(selection))
            rest.unshift(selection);
        select.hidden = !rest.length;
        select.replaceChildren(new Option('다른 플랫폼', ''), ...rest.map(name => new Option(name + ' (' + count(name) + ')', name, false, name === selection)));
        return filtered;
    }
    return { filter, clear() { selection = ''; } };
})();
