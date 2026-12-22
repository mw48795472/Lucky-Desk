// Generated from src/cloud_survey/survey-release/static/survey-platforms.ts by npm run build.
'use strict';
const PlatformIcons = (() => {
    // Badge color, glyph color, path, and 1 when the path fills the whole badge.
    const marks = {
        '인스타그램': ['transparent', '#fff', 'M7.0301.084c-1.2768.0602-2.1487.264-2.911.5634-.7888.3075-1.4575.72-2.1228 1.3877-.6652.6677-1.075 1.3368-1.3802 2.127-.2954.7638-.4956 1.6365-.552 2.914-.0564 1.2775-.0689 1.6882-.0626 4.947.0062 3.2586.0206 3.6671.0825 4.9473.061 1.2765.264 2.1482.5635 2.9107.308.7889.72 1.4573 1.388 2.1228.6679.6655 1.3365 1.0743 2.1285 1.38.7632.295 1.6361.4961 2.9134.552 1.2773.056 1.6884.069 4.9462.0627 3.2578-.0062 3.668-.0207 4.9478-.0814 1.28-.0607 2.147-.2652 2.9098-.5633.7889-.3086 1.4578-.72 2.1228-1.3881.665-.6682 1.0745-1.3378 1.3795-2.1284.2957-.7632.4966-1.636.552-2.9124.056-1.2809.0692-1.6898.063-4.948-.0063-3.2583-.021-3.6668-.0817-4.9465-.0607-1.2797-.264-2.1487-.5633-2.9117-.3084-.7889-.72-1.4568-1.3876-2.1228C21.2982 1.33 20.628.9208 19.8378.6165 19.074.321 18.2017.1197 16.9244.0645 15.6471.0093 15.236-.005 11.977.0014 8.718.0076 8.31.0215 7.0301.0839m.1402 21.6932c-1.17-.0509-1.8053-.2453-2.2287-.408-.5606-.216-.96-.4771-1.3819-.895-.422-.4178-.6811-.8186-.9-1.378-.1644-.4234-.3624-1.058-.4171-2.228-.0595-1.2645-.072-1.6442-.079-4.848-.007-3.2037.0053-3.583.0607-4.848.05-1.169.2456-1.805.408-2.2282.216-.5613.4762-.96.895-1.3816.4188-.4217.8184-.6814 1.3783-.9003.423-.1651 1.0575-.3614 2.227-.4171 1.2655-.06 1.6447-.072 4.848-.079 3.2033-.007 3.5835.005 4.8495.0608 1.169.0508 1.8053.2445 2.228.408.5608.216.96.4754 1.3816.895.4217.4194.6816.8176.9005 1.3787.1653.4217.3617 1.056.4169 2.2263.0602 1.2655.0739 1.645.0796 4.848.0058 3.203-.0055 3.5834-.061 4.848-.051 1.17-.245 1.8055-.408 2.2294-.216.5604-.4763.96-.8954 1.3814-.419.4215-.8181.6811-1.3783.9-.4224.1649-1.0577.3617-2.2262.4174-1.2656.0595-1.6448.072-4.8493.079-3.2045.007-3.5825-.006-4.848-.0608M16.953 5.5864A1.44 1.44 0 1 0 18.39 4.144a1.44 1.44 0 0 0-1.437 1.4424M5.8385 12.012c.0067 3.4032 2.7706 6.1557 6.173 6.1493 3.4026-.0065 6.157-2.7701 6.1506-6.1733-.0065-3.4032-2.771-6.1565-6.174-6.1498-3.403.0067-6.156 2.771-6.1496 6.1738M8 12.0077a4 4 0 1 1 4.008 3.9921A3.9996 3.9996 0 0 1 8 12.0077'],
        '페이스북': ['#0866ff', '#fff', 'M13.6 24v-9.1h3.1l.6-3.8h-3.7V8.7c0-1 .5-2 2.1-2h1.7V3.4s-1.5-.3-3-.3c-3.1 0-5.1 1.9-5.1 5.3v2.7H5.8v3.8h3.5V24z'],
        '유튜브': ['#f00', '#fff', 'M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z'],
        '블로그': ['#03a94d', '#fff', 'M3 17.2V21h3.8L17.9 9.9l-3.8-3.8L3 17.2zM20.7 7a1 1 0 0 0 0-1.4l-2.3-2.3a1 1 0 0 0-1.4 0l-1.8 1.8 3.8 3.8L20.7 7z'],
        '카카오': ['#391b1b', '#fee500', 'M22.125 0H1.875C.8394 0 0 .8394 0 1.875v20.25C0 23.1606.8394 24 1.875 24h20.25C23.1606 24 24 23.1606 24 22.125V1.875C24 .8394 23.1606 0 22.125 0zM12 18.75c-.591 0-1.1697-.0413-1.7317-.1209-.5626.3965-3.813 2.6797-4.1198 2.7225 0 0-.1258.0489-.2328-.0141s-.0876-.2282-.0876-.2282c.0322-.2198.8426-3.0183.992-3.5333-2.7452-1.36-4.5701-3.7686-4.5701-6.5135C2.25 6.8168 6.6152 3.375 12 3.375s9.75 3.4418 9.75 7.6875c0 4.2457-4.3652 7.6875-9.75 7.6875zM8.0496 9.8672h-.8777v3.3417c0 .2963-.2523.5372-.5625.5372s-.5625-.2409-.5625-.5372V9.8672h-.8777c-.3044 0-.552-.2471-.552-.5508s.2477-.5508.552-.5508h2.8804c.3044 0 .552.2471.552.5508s-.2477.5508-.552.5508zm10.9879 2.9566a.558.558 0 0 1 .108.4167.5588.5588 0 0 1-.2183.371.5572.5572 0 0 1-.3383.1135.558.558 0 0 1-.4493-.2236l-1.3192-1.7479-.1952.1952v1.2273a.5635.5635 0 0 1-.5627.5628.563.563 0 0 1-.5625-.5625V9.3281c0-.3102.2523-.5625.5625-.5625s.5625.2523.5625.5625v1.209l1.5694-1.5694c.0807-.0807.1916-.1252.312-.1252.1404 0 .2814.0606.3871.1661.0985.0984.1573.2251.1654.3566.0082.1327-.036.2542-.1241.3425l-1.2818 1.2817 1.3845 1.8344zm-8.3502-3.5023c-.095-.2699-.3829-.5475-.7503-.5557-.3663.0083-.6542.2858-.749.5551l-1.3455 3.5415c-.1708.5305-.0217.7272.1333.7988a.8568.8568 0 0 0 .3576.0776c.2346 0 .4139-.0952.4678-.2481l.2787-.7297 1.7152.0001.2785.7292c.0541.1532.2335.2484.4681.2484a.8601.8601 0 0 0 .3576-.0775c.1551-.0713.3041-.2681.1329-.7999l-1.3449-3.5398zm-1.3116 2.4433l.5618-1.5961.5618 1.5961H9.3757zm5.9056 1.3836c0 .2843-.2418.5156-.5391.5156h-1.8047c-.2973 0-.5391-.2314-.5391-.5156V9.3281c0-.3102.2576-.5625.5742-.5625s.5742.2523.5742.5625v3.3047h1.1953c.2974 0 .5392.2314.5392.5156z', 1],
        '스레드': ['#000', '#fff', 'M12.186 24h-.007c-3.581-.024-6.334-1.205-8.184-3.509C2.35 18.44 1.5 15.586 1.472 12.01v-.017c.03-3.579.879-6.43 2.525-8.482C5.845 1.205 8.6.024 12.18 0h.014c2.746.02 5.043.725 6.826 2.098 1.677 1.29 2.858 3.13 3.509 5.467l-2.04.569c-1.104-3.96-3.898-5.984-8.304-6.015-2.91.022-5.11.936-6.54 2.717C4.307 6.504 3.616 8.914 3.589 12c.027 3.086.718 5.496 2.057 7.164 1.43 1.783 3.631 2.698 6.54 2.717 2.623-.02 4.358-.631 5.8-2.045 1.647-1.613 1.618-3.593 1.09-4.798-.31-.71-.873-1.3-1.634-1.75-.192 1.352-.622 2.446-1.284 3.272-.886 1.102-2.14 1.704-3.73 1.79-1.202.065-2.361-.218-3.259-.801-1.063-.689-1.685-1.74-1.752-2.964-.065-1.19.408-2.285 1.33-3.082.88-.76 2.119-1.207 3.583-1.291a13.853 13.853 0 0 1 3.02.142c-.126-.742-.375-1.332-.75-1.757-.513-.586-1.308-.883-2.359-.89h-.029c-.844 0-1.992.232-2.721 1.32L7.734 7.847c.98-1.454 2.568-2.256 4.478-2.256h.044c3.194.02 5.097 1.975 5.287 5.388.108.046.216.094.321.142 1.49.7 2.58 1.761 3.154 3.07.797 1.82.871 4.79-1.548 7.158-1.85 1.81-4.094 2.628-7.277 2.65Zm1.003-11.69c-.242 0-.487.007-.739.021-1.836.103-2.98.946-2.916 2.143.067 1.256 1.452 1.839 2.784 1.767 1.224-.065 2.818-.543 3.086-3.71a10.5 10.5 0 0 0-2.215-.221z'],
        'X(트위터)': ['#000', '#fff', 'M14.234 10.162 22.977 0h-2.072l-7.591 8.824L7.251 0H.258l9.168 13.343L.258 24H2.33l8.016-9.318L16.749 24h6.993zm-2.837 3.299-.929-1.329L3.076 1.56h3.182l5.965 8.532.929 1.329 7.754 11.09h-3.182z'],
        '틱톡': ['#000', '#fff', 'M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z'],
        '네이버폼': ['#03c75a', '#fff', 'M16.273 12.845 7.376 0H0v24h7.726V11.156L16.624 24H24V0h-7.727v12.845Z'],
        '구글폼': ['#7248b9', '#fff', 'M14.727 6h6l-6-6v6zm0 .727H14V0H4.91c-.905 0-1.637.732-1.637 1.636v20.728c0 .904.732 1.636 1.636 1.636h14.182c.904 0 1.636-.732 1.636-1.636V6.727h-6zM7.91 17.318a.819.819 0 1 1 .001-1.638.819.819 0 0 1 0 1.638zm0-3.273a.819.819 0 1 1 .001-1.637.819.819 0 0 1 0 1.637zm0-3.272a.819.819 0 1 1 .001-1.638.819.819 0 0 1 0 1.638zm9 6.409h-6.818v-1.364h6.818v1.364zm0-3.273h-6.818v-1.364h6.818v1.364zm0-3.273h-6.818V9.273h6.818v1.363z'],
        '기타 SNS': ['#5b6b63', '#fff', 'M18 16.1c-.8 0-1.5.3-2 .8l-7.1-4.2a3 3 0 0 0 0-1.4L16 7.1a3 3 0 1 0-1-2.2c0 .2 0 .5.1.7L8 9.8a3 3 0 1 0 0 4.4l7.1 4.2-.1.6a3 3 0 1 0 3-2.9z']
    };
    const text = (value) => typeof value === 'string' ? value : value ? JSON.stringify(value) : '';
    const linkPattern = /https?:\/\/[^\s<>"'\[\]{}()]+/gi;
    // The same rules as mobile/lib/sns.dart: links first, then words that say where to enter.
    const hosts = [
        ['인스타그램', /(^|\.)(instagram\.com|instagr\.am)$/], ['페이스북', /(^|\.)(facebook\.com|fb\.com|fb\.me)$/],
        ['유튜브', /(^|\.)(youtube\.com|youtu\.be)$/], ['블로그', /(^|\.)(blog\.naver\.com|tistory\.com|brunch\.co\.kr)$/],
        ['카카오', /^(pf|story|open)\.kakao\.com$/], ['스레드', /(^|\.)threads\.(net|com)$/],
        ['X(트위터)', /(^|\.)(x|twitter)\.com$/], ['틱톡', /(^|\.)tiktok\.com$/],
        ['네이버폼', /^form\.naver\.com$/], ['구글폼', /^(forms\.gle|docs\.google\.com)$/]
    ];
    const words = [
        ['인스타그램', /인스타|인별|릴스|instagram|\binsta\b/i], ['페이스북', /페이스북|페북|facebook/i],
        ['유튜브', /(?:유튜브|youtube)(?!\s*(?:프리미엄|뮤직|premium|music))/i], ['블로그', /블로그|티스토리|blog/i],
        ['카카오', /(?:카카오톡?|카톡)\s*(?:채널|스토리|플러스\s*친구)|플친|카카오스토리/], ['스레드', /스레드|threads/i],
        ['X(트위터)', /트위터|twitter|리트윗/i], ['틱톡', /틱톡|tiktok/i],
        ['네이버폼', /네이버\s*(?:폼|설문)|naver\s*form/i], ['구글폼', /구글\s*(?:폼|설문)|google\s*form/i]
    ];
    const exact = [['카카오', /^(카카오|카카오톡|카톡|kakao|kakaotalk)$/i], ['X(트위터)', /^(x|엑스)$/i], ['기타 SNS', /^sns$/i]];
    const actions = /댓글|팔로우|팔로잉|좋아요|공유|구독|업로드|게시|태그|리그램|리포스트|스토리|DM|친구\s*추가|채널\s*추가|방문|참여|응모|인증/i;
    function names(e) {
        const found = new Set();
        const add = (rules, value) => {
            for (const [name, rule] of rules)
                if (rule.test(value))
                    found.add(name);
        };
        add([...words, ...exact], text(e.platform).trim());
        for (const link of [e.url, e.directUrl, e.steps, e.details, e.relatedLinks].map(text).join(' ').match(linkPattern) || []) {
            try {
                add(hosts, new URL(link).hostname.toLowerCase());
            }
            catch { /* not an address */ }
        }
        add(words, [e.title, e.method, e.steps].map(text).join('\n').replace(linkPattern, ' '));
        for (const line of text(e.details).replace(linkPattern, ' ').split(/[\n\r]+|(?<=[.!?。])\s+/)) {
            if (actions.test(line))
                add(words, line);
        }
        if (found.size > 1)
            found.delete('기타 SNS');
        return Object.keys(marks).filter(name => found.has(name));
    }
    /** One brand badge. Give it a label only where the name is not written beside it. */
    function badge(name, size = 20, labelled = false) {
        const mark = marks[name];
        if (!mark)
            return '';
        const [back, front, path, full] = mark;
        const alt = labelled ? `role="img" aria-label="${name}"` : 'aria-hidden="true"';
        return `<svg class="pfIcon${name === '인스타그램' ? ' pfInstagram' : ''}" ${alt} width="${size}" height="${size}" viewBox="0 0 24 24">` +
            `${labelled ? `<title>${name}</title>` : ''}<rect width="24" height="24" fill="${back}"/>` +
            `<path fill="${front}" ${full ? '' : 'transform="translate(4.8 4.8) scale(.6)" '}d="${path}"/></svg>`;
    }
    /** Icons only, for list rows. */
    function list(e, size = 22) {
        const all = names(e);
        return all.length ? `<span class="pfList">${all.slice(0, 4).map(name => badge(name, size, true)).join('')}` +
            `${all.length > 4 ? `<small title="${all.slice(4).join(', ')}">+${all.length - 4}</small>` : ''}</span>` : '';
    }
    /** Icons with their names, for details. */
    function tags(e) {
        return names(e).map(name => `<span class="pfTag">${badge(name, 18)}${name}</span>`).join('');
    }
    return { names, badge, list, tags };
})();
// </platform-icons>
// The Android app's layout on the web: the win-rate card, results that are due,
// and compact event cards. It works on the list the page has just drawn, so the
// private page itself stays unchanged. Styles are in survey-platforms.css.
const AppLook = (() => {
    const GRACE = 14; // As in the app: days after the deadline when no result date is known.
    const count = (value) => value.toLocaleString();
    function shift(day, days) {
        const at = new Date(day + 'T00:00:00Z');
        at.setUTCDate(at.getUTCDate() + days);
        return at.toISOString().slice(0, 10);
    }
    /** Entered events whose result should be out by now, oldest first. */
    function due(events, today) {
        const cutoff = shift(today, -GRACE);
        const at = (e) => e.announcement || e.end || '';
        return events.filter(e => e.state === 'entered' && (e.announcement ? e.announcement <= today : !!e.end && e.end <= cutoff))
            .sort((a, b) => at(a).localeCompare(at(b)));
    }
    function section(id, before) {
        let box = document.getElementById(id);
        const next = document.querySelector(before);
        if (!box && next) {
            box = document.createElement('section');
            box.id = id;
            next.before(box);
        }
        return box;
    }
    function card() {
        const s = WinInsights.summary(WinInsights.records(data.events, data.today, 0));
        const turn = Math.round((s.rate ?? 0) * 1000) / 10;
        const caption = s.decided ? `결과 확정 ${count(s.decided)}건 중 ${count(s.won)}건 당첨` : '결과가 확정되면 집계돼요';
        const cells = [['총 응모', s.total], ['당첨', s.won], ['미당첨', s.lost], ['결과 대기', s.pending]];
        return `<button type="button" class="winCard" data-look="insights" aria-label="내 당첨률 ${esc(WinInsights.percent(s.rate))}, ${caption}, 당첨 분석 보기">
      <span class="winRate"><small>내 당첨률</small><b>${esc(WinInsights.percent(s.rate))}</b><small>${caption}</small></span>
      <svg class="winRing" viewBox="0 0 66 66" aria-hidden="true"><circle cx="33" cy="33" r="28" pathLength="100"/><circle cx="33" cy="33" r="28" pathLength="100" stroke-dasharray="${turn} 100"${turn ? '' : ' visibility="hidden"'}/>
        <g transform="translate(22 22)">${icon('trophy', 22)}</g></svg>
      <span class="winCells">${cells.map(([label, n]) => `<span><small>${label}</small><b>${count(n)}건</b></span>`).join('')}</span></button>`;
    }
    function summary() {
        const home = ui.view === 'home' && !ui.query;
        const box = section('winCard', '#stats');
        const banner = section('resultDue', '#response');
        if (!box || !banner)
            return;
        box.hidden = !home;
        const waiting = home ? due(data.events, data.today).length : 0;
        banner.hidden = !waiting;
        if (home)
            box.innerHTML = card();
        banner.innerHTML = waiting ? `<button type="button" data-look="results">${icon('trophy', 20)}<span><b>발표가 지난 응모 ${count(waiting)}건</b>
      <small>당첨 여부 기록하기</small></span>${icon('right', 16)}</button>` : '';
    }
    function resultLinks(e) {
        const out = [];
        const result = (e.result || '').match(/https:\/\/[^\s<>"']+/)?.[0];
        if (result)
            out.push(['발표 안내', result]);
        if (/^https?:\/\//.test(e.url || ''))
            out.push(['원문 공지', e.url || '']);
        // Only public event details go to the search page, and only on click.
        out.push(['당첨자 발표 검색', 'https://search.naver.com/search.naver?query=' + encodeURIComponent([e.host, e.title, '당첨자 발표'].join(' '))]);
        return out.map(([label, url]) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}${icon('external', 13)}</a>`).join('');
    }
    function results() {
        const rows = due(data.events, data.today);
        dialog('당첨 확인', rows.length ? `<div class="resultCheck"><p>발표일이 지났거나, 발표일이 없고 마감 후 ${GRACE}일이 지난 응모예요. 발표를 확인한 뒤 기록하세요.</p>
      <label class="rcAll"><input type="checkbox"> 전체 선택 (${rows.length}건)</label>
      <ul>${rows.map(e => `<li><label><input type="checkbox" value="${esc(e.id)}"><span><b>${esc(e.title)}</b><small>${esc(e.host)} · ${e.announcement ? '발표 ' + esc(e.announcement) : '마감 ' + esc(e.end) + ' · 발표일 미정'}</small></span></label>
        <div class="rcLinks">${resultLinks(e)}</div></li>`).join('')}</ul>
      <p class="rcStatus" role="status"></p>
      <div class="rcBar"><button type="button" class="outline" data-result="won">선택 당첨</button><button type="button" class="primary" data-result="lost">선택 미당첨</button></div></div>` :
            '<div class="resultCheck"><p>확인할 발표가 없어요.</p></div>', 'greenDialog');
        const root = modal.querySelector('.resultCheck');
        const all = root?.querySelector('.rcAll input');
        const status = root?.querySelector('.rcStatus');
        if (!root || !all || !status)
            return;
        const boxes = [...root.querySelectorAll('li input')];
        all.onchange = () => boxes.forEach(box => { box.checked = all.checked; });
        for (const button of root.querySelectorAll('[data-result]')) {
            button.onclick = async () => {
                const ids = boxes.filter(box => box.checked).map(box => box.value);
                const label = button.dataset.result === 'won' ? '당첨' : '미당첨';
                if (!ids.length) {
                    status.textContent = '기록할 이벤트를 선택하세요.';
                    return;
                }
                if (ids.length > 1 && !confirm(`${ids.length}건을 ${label}으로 기록할까요?`))
                    return;
                const buttons = root.querySelectorAll('button');
                buttons.forEach(b => { b.disabled = true; });
                let done = 0;
                try {
                    for (const id of ids) {
                        await mark(id, { state: button.dataset.result });
                        done++;
                    }
                    results();
                    toast(`${done}건을 ${label}으로 기록했어요.`);
                }
                catch (error) {
                    status.textContent = `${done}건을 기록한 뒤 멈췄어요. ${error instanceof Error ? error.message : ''}`;
                    buttons.forEach(b => { b.disabled = false; });
                }
            };
        }
    }
    /** Icons, the expected chance, and AI tools on their own line. */
    function row(line, e) {
        const type = line.querySelector('.type');
        if (!type || line.classList.contains('appRow'))
            return;
        line.classList.add('appRow');
        type.insertAdjacentHTML('afterbegin', PlatformIcons.list(e));
        const tools = type.querySelectorAll('.proofLaunch,.commentLaunch,.surveyLaunch');
        if (e.saved && tools.length) {
            const bar = document.createElement('div');
            bar.className = 'rowTools';
            bar.append(...tools);
            line.append(bar);
        }
        else
            tools.forEach(tool => tool.remove());
        const people = line.querySelector('.people');
        const winners = e.winners ? count(e.winners) + '명' : '';
        const estimate = e.closed ? null : predictDraw(e);
        const chance = estimate?.probability ?? null;
        if (people && estimate && chance !== null) {
            const width = Math.max(4, Math.sqrt(chance) * 100).toFixed(0);
            people.innerHTML = `<small>${estimate.kind === '추첨 기준' ? '추첨 확률' : '예상 확률'}</small><b class="chance">${esc(WinInsights.percent(chance))}</b>
        <svg class="chanceBar" viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="6"/><rect width="${width}" height="6"/></svg>${winners ? `<small>${winners} 당첨</small>` : ''}`;
            line.querySelector('.estimateMini')?.remove();
        }
        else if (people)
            people.innerHTML = winners ? `<small>당첨</small><b>${winners}</b>` : '<small>인원 미정</small>';
    }
    function detail() {
        const meta = modal.querySelector('.entryMeta');
        const id = modal.querySelector('#record')?.dataset.id;
        const event = id ? eventById(id) : undefined;
        if (meta && event && !meta.querySelector('.pfTag'))
            meta.insertAdjacentHTML('beforeend', PlatformIcons.tags(event));
    }
    let ready = false;
    function draw() {
        if (!ready) {
            ready = true;
            document.addEventListener('click', event => {
                const target = event.target instanceof Element ? event.target.closest('[data-look]') : null;
                if (target?.dataset.look === 'insights')
                    go('insights');
                if (target?.dataset.look === 'results')
                    results();
            });
            new MutationObserver(detail).observe(modal, { childList: true });
        }
        summary();
        const heading = document.querySelector('#results .columns span:nth-child(4)');
        if (heading)
            heading.textContent = '당첨';
        for (const line of document.querySelectorAll('#results .row[data-row]')) {
            const event = eventById(line.dataset.row || '');
            if (event)
                row(line, event);
        }
    }
    return { draw, due };
})();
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
        // The page draws the list right after this returns.
        queueMicrotask(() => AppLook.draw());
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
                button.insertAdjacentHTML('afterbegin', PlatformIcons.badge(value, 18));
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
