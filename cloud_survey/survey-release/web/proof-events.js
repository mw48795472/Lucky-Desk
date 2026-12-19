// Generated from src/cloud_survey/survey-release/web/proof-events.ts by npm run build.
'use strict';
// Event text is only a discovery hint. The helper does not update entry state.
const ProofEvents = (() => {
    const pattern = /구독|팔로(?:우|잉|하기)|(?:이웃|친구|채널)\s*추가|캡[처쳐]|스크린\s*[샷숏]|인증\s*(?:샷|사진|이미지|화면|자료)|(?:참여|응모|댓글|시청|좋아요|공유|구매)\s*인증|(?:사진|이미지|화면)\s*(?:첨부|제출|업로드)|\b(?:subscrib(?:e|ed|ers?|ing)|subscription|follow(?:ing)?|screen[ -]?(?:shot|capture)s?|proof of \w+)\b/i;
    const exempt = /(?:구독|팔로우|캡[처쳐]|스크린\s*[샷숏]|인증\s*샷)\s*[은는이가을를]?\s*(?:불필요|필요\s*없|없이|선택|취소)|no (?:subscription|screenshot|follow) required/gi;
    const hints = (e) => [e.title, e.steps, e.details, e.description, e.platform, e.method];
    function eligible(e) {
        return (e.conditions || []).some(c => c.key === 'capture' && c.kind !== 'exempt') ||
            hints(e).some(v => typeof v === 'string' && pattern.test(v.replace(exempt, ' ')));
    }
    // Only public paths, never share parameters, redirect URLs, login links or
    // prefilled form answers. Avoid guessing channels from titles or usernames.
    const reserved = /^\/(?:accounts?|login|logout|signin|redirect|share|sharer|oauth|authorize|watch|profile\.php|l\.php|link|go|out|intent|search)(?:[./]|$)/i;
    function channel(raw) {
        if (raw.length > 2048 || !/^https:\/\/[\w.]+\//.test(raw) || /[\s\\\x00-\x1f\x7f]|\/\.{1,2}(?:\/|$)|%2e|%2f/i.test(raw.split(/[?#]/)[0]))
            return '';
        let u, path;
        try {
            u = new URL(raw);
            path = decodeURIComponent(u.pathname).replace(/\/$/, '');
        }
        catch {
            return '';
        }
        function param(key) {
            const values = u.searchParams.getAll(key);
            return values.length === 1 ? values[0] : '';
        }
        const host = u.hostname;
        if (/^(?:(?:www|m)\.)?youtube\.com$/.test(host) || host === 'youtu.be') {
            if (host === 'youtu.be' || path === '/watch') {
                const id = host === 'youtu.be' ? path.slice(1) : param('v');
                return /^[\w-]{11}$/.test(id) ? 'https://www.youtube.com/watch?v=' + id : '';
            }
            if (/^\/(?:@[\p{L}\p{N}_.-]{1,50}|(?:channel|user|c)\/[\w.-]{1,100}|post\/[\w-]{1,150}|(?:shorts|live)\/[\w-]{11})(?:\/(?:videos|shorts|community))?$/u.test(path))
                return 'https://www.youtube.com' + u.pathname.replace(/\/$/, '');
        }
        const post = CommentDraft.postLink(raw);
        if (post)
            return post;
        if (/^(?:(?:www|web|m)\.)?facebook\.com$/.test(host)) {
            if (path === '/profile.php') {
                const id = param('id');
                return /^\d{1,30}$/.test(id) ? 'https://www.facebook.com/profile.php?id=' + id : '';
            }
            if (!reserved.test(path) && /^\/\w[\w.-]{0,99}$/.test(path))
                return 'https://www.facebook.com' + path;
        }
        if (reserved.test(path))
            return '';
        if (/^(?:(?:www|m)\.)?instagram\.com$/.test(host) && /^\/\w[\w.]{0,29}$/.test(path))
            return 'https://www.instagram.com' + path;
        if (host === 'pf.kakao.com' && /^\/_[\w-]{1,60}(?:\/\d+)?$/.test(path))
            return u.origin + path;
        if (host === 'story.kakao.com' && /^\/ch\/[\w-]{1,60}(?:\/[\w-]+)?$/.test(path))
            return u.origin + path;
        if (/^(?:m\.)?blog\.naver\.com$/.test(host)) {
            const blog = path === '/PostView.naver' ? '/' + param('blogId') + '/' + param('logNo') : path;
            if (/^\/[\w-]{1,60}(?:\/\d{1,20})?$/.test(blog))
                return 'https://blog.naver.com' + blog;
        }
        return '';
    }
    const usableForm = (url) => url !== '' && !url.startsWith('https://naver.me/');
    function links(e) {
        const extra = [e.entryUrl, e.entryUrls, e.channelPage, e.relatedLinks].flat(2)
            .filter((part) => typeof part === 'string');
        const raw = SurveyDraft.extractLinks([e.directUrl, ...extra, e.url, ...hints(e)]);
        const channels = [...new Set(raw.map(channel).filter(Boolean))];
        const forms = new Set(SurveyDraft.links({ ...e, relatedLinks: extra }).filter(usableForm));
        for (const u of raw) {
            if (/^https:\/\/bizformplus\.kakao\.com\/?\?formId=MA-\d{1,12}$/.test(u))
                forms.add(u);
        }
        return { channels, forms: [...forms] };
    }
    function open(e, selectedForm = '') {
        if (!e || !data.cloud || document.body.classList.contains('signedOut'))
            return;
        const { channels, forms } = links(e);
        const chosen = SurveyDraft.cleanLink(selectedForm);
        // LuckyProof places an explicitly selected form first and removes duplicate URLs.
        window.LuckyProof.open({ title: e.title, form: usableForm(chosen) ? chosen : '', channels, forms });
    }
    // Capture is offered only for events in the user's saved list.
    function launch(e, full = false) {
        if (!e.saved)
            return '';
        return '<button type="button" data-action="proof" class="proofLaunch" data-id="' + esc(e.id) +
            '" aria-haspopup="dialog" aria-label="' + esc(e.title) + ' 구독 인증 캡처">' + icon('camera', full ? 18 : 15) +
            (full ? '구독 인증 캡처' : '인증 캡처') + '</button>';
    }
    return { eligible, links, open, launch };
})();
