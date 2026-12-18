// Generated from src/cloud_survey/survey-release/web/proof.ts by npm run build.
'use strict';
window.LuckyProof = (() => {
    let active = null;
    const maxBytes = 15 * 1024 * 1024;
    const maxPixels = 20000000;
    const wrongType = 'PNG, JPG 또는 WebP 형식의 스크린샷을 선택하세요.';
    const tooLarge = '가로와 세로가 각각 8,192픽셀 이하이고 2,000만 화소 이내인 이미지를 사용하세요.';
    const failure = '이미지를 열지 못했어요. 다른 스크린샷을 선택해 주세요.';
    const tooHeavy = '15MB 이하의 이미지 파일을 선택하세요.';
    function fail(message) { throw new Error(message); }
    const badImage = () => fail(wrongType);
    const aborted = () => new DOMException('Cancelled', 'AbortError');
    const clamp = (n, max) => Math.min(max, Math.max(0, n));
    function link(raw) {
        if (typeof raw !== 'string')
            return '';
        if (!/^https:\/\/[^\/\\@\s]+(?:[/?#]|$)/i.test(raw) || /[\x00-\x20\\\x7f]/.test(raw))
            return '';
        try {
            const url = new URL(raw);
            return url.protocol === 'https:' && !url.username && !url.password ? url.href : '';
        }
        catch {
            return '';
        }
    }
    function checkSize(width, height) {
        if (!width || !height)
            fail(failure);
        if (width > 8192 || height > 8192 || width * height > maxPixels)
            fail(tooLarge);
    }
    // Inspect dimensions before decoding large raster files. In particular, never decode
    // arbitrary clipboard HTML, SVG or a pasted URL as a picture.
    function inspect(bytes, type) {
        const data = new DataView(bytes);
        const length = data.byteLength;
        if (length < 24)
            badImage();
        const at = (pos) => data.getUint32(pos);
        const u16 = (pos) => data.getUint16(pos);
        const u8 = (pos) => data.getUint8(pos);
        const validate = (mime) => { if (type && type !== mime && !(type === 'image/jpg' && mime === 'image/jpeg'))
            badImage(); };
        if (at(0) === 0x89504e47 && at(4) === 0x0d0a1a0a && at(12) === 0x49484452) {
            validate('image/png');
            return checkSize(at(16), at(20));
        }
        if (at(0) === 0x52494646 && at(8) === 0x57454250 && length >= 30) {
            validate('image/webp');
            if (at(12) === 0x56503858) {
                const u24 = (pos) => data.getUint16(pos, true) + u8(pos + 2) * 65536;
                return checkSize(1 + u24(24), 1 + u24(27));
            }
            if (at(12) === 0x5650384c && u8(20) === 0x2f) {
                const sizes = data.getUint32(21, true);
                return checkSize((sizes & 0x3fff) + 1, ((sizes >>> 14) & 0x3fff) + 1);
            }
            if (at(12) === 0x56503820)
                return checkSize(data.getUint16(26, true) & 0x3fff, data.getUint16(28, true) & 0x3fff);
        }
        if (u16(0) === 0xffd8) {
            validate('image/jpeg');
            let i = 2;
            while (i + 9 <= length && u8(i) === 255) {
                while (i < length && u8(i) === 255)
                    i++;
                if (i + 8 > length)
                    break;
                const marker = u8(i++);
                if (marker === 0xda || marker === 0xd9)
                    break;
                if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker))
                    return checkSize(u16(i + 5), u16(i + 3));
                const size = u16(i);
                if (size < 2)
                    break;
                i += size;
            }
        }
        badImage();
    }
    function dispose(image) {
        if (!image)
            return;
        if ('close' in image)
            image.close();
        else
            image.width = image.height = 0;
    }
    async function decode(file, signal) {
        if (!file || !file.size)
            badImage();
        if (file.size > maxBytes)
            fail(tooHeavy);
        const bytes = await file.arrayBuffer();
        if (signal.aborted)
            throw aborted();
        inspect(bytes, file.type);
        const image = await createImageBitmap(file);
        try {
            if (signal.aborted)
                throw aborted();
            checkSize(image.width, image.height);
            return image;
        }
        catch (err) {
            dispose(image);
            throw err;
        }
    }
    function context(canvas) {
        const ctx = canvas.getContext('2d', { alpha: false });
        if (!ctx)
            fail(failure);
        return ctx;
    }
    // Capture exactly one full-resolution video frame. A closed dialog may still
    // receive the result of an OS picker: stop those tracks without using them.
    async function capture(signal) {
        const video = document.createElement('video');
        const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
        try {
            if (signal.aborted)
                throw aborted();
            const track = stream.getVideoTracks()[0];
            if (!track || track.readyState === 'ended')
                throw aborted();
            video.muted = true;
            video.playsInline = true;
            return await new Promise((resolve, reject) => {
                let done = false, frame;
                const timeout = setTimeout(() => finish(new Error(failure)), 10000);
                const cancel = () => finish(aborted());
                function finish(err, image) {
                    if (done)
                        return;
                    done = true;
                    clearTimeout(timeout);
                    if (frame != null)
                        video.cancelVideoFrameCallback?.(frame);
                    signal.removeEventListener('abort', cancel);
                    track.removeEventListener('ended', cancel);
                    track.removeEventListener('unmute', ready);
                    video.onloadeddata = video.onplaying = video.oncanplay = video.onerror = null;
                    if (image)
                        resolve(image);
                    else
                        reject(err);
                }
                function ready() {
                    if (done || track.muted || video.readyState < 2 || !video.videoWidth || !video.videoHeight)
                        return;
                    if (signal.aborted || track.readyState === 'ended')
                        return cancel();
                    try {
                        checkSize(video.videoWidth, video.videoHeight);
                        const still = document.createElement('canvas');
                        still.width = video.videoWidth;
                        still.height = video.videoHeight;
                        context(still).drawImage(video, 0, 0);
                        finish(null, still);
                    }
                    catch (err) {
                        finish(err);
                    }
                }
                signal.addEventListener('abort', cancel, { once: true });
                track.addEventListener('ended', cancel, { once: true });
                track.addEventListener('unmute', ready);
                video.onerror = () => finish(new Error(failure));
                video.onloadeddata = video.onplaying = video.oncanplay = ready;
                try {
                    video.srcObject = stream;
                    frame = video.requestVideoFrameCallback?.(ready);
                    video.play().then(ready, err => finish(err));
                }
                catch (err) {
                    finish(err);
                }
            });
        }
        finally {
            for (const track of stream.getTracks())
                track.stop();
            video.pause();
            video.srcObject = null;
        }
    }
    const paths = {
        close: 'M6 6l12 12M6 18 18 6',
        visit: 'M14 4h6v6M20 4 9 15M10 5H6a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-4',
        crop: 'M6 3v14a1 1 0 0 0 1 1h14M3 6h14a1 1 0 0 1 1 1v14',
        mask: 'M3 4h18v16H3zM3 12l8-8m-8 16L19 4m-7 16 9-9',
        undo: 'M9 5 4 10l5 5M4 10h11a5 5 0 0 1 0 10h-3',
        save: 'M12 3v12M7 10l5 5 5-5M4 15v5h16v-5',
        screen: 'M3 4h18v13H3zM8 21h8M12 17v4M8 10l3 3 5-5',
        file: 'M4 4h16v16H4zM4 16l5-5 4 4 3-3 4 4M14 8h1',
        lock: 'M6 10h12v10H6zM8 10V7a4 4 0 0 1 8 0v3M12 14v2'
    };
    const icon = (name, size = 17) => '<svg width="' + size + '" height="' + size + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' + paths[name] + '"/></svg>';
    const external = (id, label) => '<a id="proof' + id + '" target="_blank" rel="noopener noreferrer" referrerpolicy="no-referrer" hidden>' + label + icon('visit', 15) + '</a>';
    const markup = '<div class="pfTop"><h2 id="proofHeading">' + icon('screen', 23) + '구독 인증 캡처</h2><span id="proofTitle"></span>' +
        '<button class="icon" id="proofClose" aria-label="구독 인증 캡처 닫기">' + icon('close', 22) + '</button></div>' +
        '<div class="pfBody"><div class="pfGuide">' +
        '<section><h3><b>1</b>구독 상태 확인</h3><p>채널 이름과 구독 중 표시가 함께 보이도록 준비하세요.</p>' +
        external('Channel', '채널 열기') + '</section>' +
        '<section><h3><b>2</b>화면 가져오기</h3><p id="proofTip">구독 중인 채널이 보이는 탭이나 창 하나를 선택하세요. 한 장을 캡처하면 공유가 바로 끝나요.</p>' +
        '<div class="pfActions"><button id="proofCapture" class="primary">' + icon('screen') + '화면 캡처</button>' +
        '<button id="proofChoose" class="outline">' + icon('file') + '이미지 선택</button></div>' +
        '<input id="proofFile" type="file" accept="image/png,image/jpeg,image/webp" hidden>' +
        '<small>PNG · JPG · WebP, 최대 15MB</small></section></div>' +
        '<section id="proofEditor" aria-label="인증 사진 편집">' +
        '<div id="proofTools" role="group" aria-label="편집 도구" hidden>' +
        '<button id="proofCrop" aria-pressed="true">' + icon('crop') + '자르기</button>' +
        '<button id="proofMask" aria-pressed="false">' + icon('mask') + '가리기</button>' +
        '<button id="proofUndo">' + icon('undo') + '실행 취소</button><button id="proofReset">초기화</button></div>' +
        '<div class="pfStage"><div id="proofEmpty">' +
        '<div class="pfIllustration" aria-hidden="true"><i></i><i></i><i></i><span>' + icon('screen', 38) + '</span></div>' +
        '<strong>구독 화면을 가져오세요</strong><p>복사한 스크린샷은 <kbd>Ctrl + V</kbd> 또는<br><kbd>⌘ + V</kbd>로 붙여 넣을 수 있어요.</p></div>' +
        '<div id="proofImage" hidden><canvas id="proofCanvas" width="0" height="0" tabindex="0" aria-label="인증 이미지 편집 영역" aria-describedby="proofHint proofKeys"></canvas>' +
        '<div id="proofSelection" hidden></div><div id="proofCursor" hidden></div></div></div>' +
        '<div class="pfCaption"><p id="proofHint">계정 이름과 알림 등 개인 정보를 가린 후 저장하세요.</p><span id="proofSize"></span></div>' +
        '<span class="pfHidden" id="proofKeys">방향키로 이동하고 Enter를 두 번 눌러 시작점과 끝점을 선택하세요. Shift와 방향키를 함께 누르면 한 픽셀씩 이동합니다.</span></section>' +
        '<section class="pfSubmit"><h3><b>3</b>인증 사진 첨부</h3><p>PNG로 저장한 뒤 응모 양식의 파일 첨부 항목에서 직접 선택하세요.</p>' +
        external('Form', '응모 양식 열기') + '</section></div>' +
        '<div class="pfBottom"><p id="proofNote" role="status"></p>' +
        '<button id="proofCancel" class="outline" hidden>취소</button>' +
        '<button id="proofDownload" class="primary" disabled>' + icon('save') + 'PNG 저장</button></div>';
    function close() { active?.(); }
    function open({ title = '', channel = '', channels = [], form = '', forms = [] } = {}) {
        close();
        const dialog = document.createElement('dialog');
        dialog.id = 'proofDialog';
        dialog.setAttribute('aria-labelledby', 'proofHeading');
        dialog.innerHTML = markup;
        document.body.append(dialog);
        function get(name) {
            const element = dialog.querySelector('#proof' + name);
            if (!element)
                throw new Error('Missing proof control ' + name);
            return element;
        }
        const canvas = get('Canvas'), file = get('File'), image = get('Image');
        const canCapture = typeof navigator.mediaDevices?.getDisplayMedia === 'function';
        const privacy = '이미지는 이 기기에서만 편집하며 서버에 보내지 않아요.';
        let source = null;
        let history = [];
        let job = null;
        let mode = 'crop';
        let drag = null;
        let cursor = null;
        const urls = new Map();
        const alive = () => active === destroy && dialog.open;
        function revoke(url) {
            clearTimeout(urls.get(url));
            urls.delete(url);
            URL.revokeObjectURL(url);
        }
        function stop() {
            job?.abort();
            job = null;
        }
        function destroy() {
            if (active !== destroy)
                return;
            active = null;
            stop();
            document.removeEventListener('paste', paste, true);
            dialog.close();
            dialog.remove();
            for (const url of urls.keys())
                revoke(url);
            file.value = '';
            dispose(source);
            source = null;
            history = [];
            dispose(canvas);
            dialog.replaceChildren();
        }
        active = destroy;
        get('Title').textContent = String(title || '');
        function links(id, one, many, label) {
            const first = get(id);
            const found = new Map();
            const candidates = [one, ...(Array.isArray(many) ? many : [])];
            for (const item of candidates) {
                const url = link(typeof item === 'string' ? item : item?.url);
                if (!url || found.has(url))
                    continue;
                const caption = typeof item === 'object' ? item?.label : undefined;
                found.set(url, typeof caption === 'string' ? caption : '');
            }
            let i = 0;
            for (const [url, custom] of found) {
                const node = i ? first.cloneNode(true) : first;
                if (!(node instanceof HTMLAnchorElement) || !node.firstChild)
                    continue;
                if (i) {
                    node.id = first.id + (i + 1);
                    first.parentElement?.append(node);
                }
                node.firstChild.textContent = custom || (found.size > 1 ? label + ' ' + (i + 1) : label);
                node.href = url;
                node.hidden = false;
                i++;
            }
        }
        links('Channel', channel, channels, '채널 열기');
        links('Form', form, forms, '응모 양식 열기');
        if (!canCapture)
            get('Tip').textContent = '이 브라우저에서는 기기의 스크린샷 기능으로 화면을 찍은 뒤 아래에서 이미지를 선택하세요.';
        get('Capture').hidden = !canCapture;
        function message(text, error = false) {
            const note = get('Note');
            note.textContent = text;
            note.toggleAttribute('data-error', error);
        }
        function update() {
            const changed = history.length > 0;
            get('Capture').disabled = !!job || !canCapture;
            get('Download').disabled = !source || !!job || !!drag;
            get('Cancel').hidden = !job;
            get('Undo').disabled = get('Reset').disabled = !changed || !!job;
            get('Crop').disabled = get('Mask').disabled = !!job;
            get('Tools').hidden = image.hidden = !source;
            get('Empty').hidden = !!source;
            dialog.toggleAttribute('data-ready', !!source);
            get('Crop').setAttribute('aria-pressed', String(mode === 'crop'));
            get('Mask').setAttribute('aria-pressed', String(mode === 'mask'));
            if (source)
                get('Hint').textContent = mode === 'crop' ? '남길 부분을 드래그해 자르세요.' : '숨길 부분을 드래그하면 검게 가려져요.';
        }
        function shape(frame) {
            for (let i = history.length - 1; i >= 0; i--) {
                if (history[i].mode === 'crop')
                    return history[i];
            }
            return { x: 0, y: 0, w: frame.width, h: frame.height };
        }
        function draw() {
            if (!source)
                return;
            const rect = shape(source);
            canvas.width = rect.w;
            canvas.height = rect.h;
            image.style.setProperty('--pf-ratio', String(rect.w / rect.h));
            const ctx = context(canvas);
            ctx.fillStyle = '#ffffff';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            ctx.drawImage(source, -rect.x, -rect.y);
            ctx.fillStyle = '#141b19';
            for (const box of history) {
                if (box.mode === 'mask')
                    ctx.fillRect(box.x - rect.x, box.y - rect.y, box.w, box.h);
            }
            get('Size').textContent = rect.w + ' × ' + rect.h;
            update();
        }
        function release() {
            const pointer = drag?.pointer;
            drag = cursor = null;
            if (pointer != null && canvas.hasPointerCapture(pointer))
                canvas.releasePointerCapture(pointer);
            get('Selection').hidden = get('Cursor').hidden = true;
        }
        function begin() {
            release();
            stop();
            job = new AbortController();
            update();
            return job.signal;
        }
        function complete(signal) {
            if (!alive() || signal !== job?.signal)
                return;
            job = null;
            update();
        }
        function cancel() {
            stop();
            update();
            message('가져오기를 취소했어요.');
        }
        async function acquire(read, status) {
            const signal = begin();
            message(status);
            try {
                const frame = await read(signal);
                if (signal.aborted || !alive()) {
                    dispose(frame);
                    return;
                }
                const previous = source, edits = history, previousMode = mode;
                source = frame;
                history = [];
                mode = 'crop';
                try {
                    draw();
                }
                catch (err) {
                    dispose(frame);
                    source = previous;
                    history = edits;
                    mode = previousMode;
                    if (previous)
                        draw();
                    else
                        dispose(canvas);
                    throw err;
                }
                dispose(previous);
                message('개인 정보가 보이면 가리기를 선택하세요. 닫으면 편집 내용이 사라져요.');
                get('Editor').scrollIntoView({ block: 'nearest' });
            }
            catch (err) {
                if (signal.aborted || !alive())
                    return;
                if (err instanceof Error && ['NotAllowedError', 'AbortError'].includes(err.name)) {
                    message('화면 공유가 취소되었거나 허용되지 않았어요. 이미지 선택으로도 가져올 수 있어요.', true);
                }
                else {
                    message(err instanceof Error && [tooLarge, wrongType, tooHeavy].includes(err.message) ? err.message : failure, true);
                }
            }
            finally {
                complete(signal);
            }
        }
        function importFile(blob) {
            if (blob && alive())
                acquire(signal => decode(blob, signal), '스크린샷을 불러오고 있어요.');
        }
        function paste(event) {
            if (!alive())
                return;
            const blob = Array.from(event.clipboardData?.files || []).find(item => item.type.startsWith('image/'));
            if (!blob) {
                message('이미지를 복사한 다음 다시 붙여 넣어 주세요.', true);
                return;
            }
            event.preventDefault();
            event.stopPropagation();
            importFile(blob);
        }
        get('Capture').onclick = () => acquire(capture, '캡처할 탭이나 창을 선택하세요.');
        get('Choose').onclick = () => file.click();
        file.onchange = () => {
            const blob = file.files?.[0];
            file.value = '';
            importFile(blob);
        };
        get('Cancel').onclick = cancel;
        get('Close').onclick = destroy;
        dialog.onclose = destroy;
        dialog.oncancel = ev => { ev.preventDefault(); destroy(); };
        document.addEventListener('paste', paste, true);
        // History contains coordinates in the original image, never copied pixel buffers.
        // Redactions are redrawn as opaque blocks after every crop, including nested crops.
        function preview(start, point) {
            const preview = get('Selection');
            const x = Math.min(start.x, point.x), y = Math.min(start.y, point.y);
            const w = Math.abs(start.x - point.x), h = Math.abs(start.y - point.y);
            preview.dataset.mode = mode;
            preview.hidden = false;
            Object.assign(preview.style, {
                left: 100 * x / canvas.width + '%', top: 100 * y / canvas.height + '%',
                width: 100 * w / canvas.width + '%', height: 100 * h / canvas.height + '%'
            });
            return { x, y, w, h };
        }
        function commit(point) {
            if (!drag || !source)
                return;
            const rect = preview(drag, point);
            release();
            if (!rect.w || !rect.h) {
                update();
                message('이미지에서 사각형을 그리듯 드래그하세요.');
                return;
            }
            const base = shape(source);
            history.push({ mode, x: base.x + rect.x, y: base.y + rect.y, w: rect.w, h: rect.h });
            draw();
            message(mode === 'crop' ? '선택한 부분만 남겼어요.' : '선택한 부분을 가렸어요.');
        }
        function position(event) {
            const rect = canvas.getBoundingClientRect();
            return {
                x: clamp(Math.round((event.clientX - rect.left) * canvas.width / rect.width), canvas.width),
                y: clamp(Math.round((event.clientY - rect.top) * canvas.height / rect.height), canvas.height)
            };
        }
        canvas.onpointerdown = event => {
            if (!source || job || drag || event.button !== 0 || !event.isPrimary)
                return;
            event.preventDefault();
            release();
            canvas.setPointerCapture(event.pointerId);
            drag = { ...position(event), pointer: event.pointerId };
            update();
        };
        canvas.onpointermove = event => {
            if (drag?.pointer === event.pointerId)
                preview(drag, position(event));
        };
        canvas.onpointerup = event => {
            if (drag?.pointer === event.pointerId)
                commit(position(event));
        };
        canvas.onpointercancel = canvas.onlostpointercapture = event => {
            if (drag?.pointer === event.pointerId) {
                release();
                update();
            }
        };
        canvas.onkeydown = event => {
            if (!source || job || drag?.pointer != null)
                return;
            const moves = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
            if (event.key === 'Escape' && drag) {
                event.preventDefault();
                release();
                update();
                return;
            }
            if (event.key !== 'Enter' && !Object.hasOwn(moves, event.key))
                return;
            event.preventDefault();
            cursor ??= { x: 0, y: 0 };
            if (event.key === 'Enter') {
                if (drag) {
                    commit(cursor);
                    return;
                }
                drag = { ...cursor };
                update();
            }
            else {
                const [dx, dy] = moves[event.key];
                const step = event.shiftKey ? 1 : Math.max(1, Math.round(Math.max(canvas.width, canvas.height) / 50));
                cursor.x = clamp(cursor.x + dx * step, canvas.width);
                cursor.y = clamp(cursor.y + dy * step, canvas.height);
            }
            const dot = get('Cursor');
            dot.style.left = cursor.x / canvas.width * 100 + '%';
            dot.style.top = cursor.y / canvas.height * 100 + '%';
            dot.hidden = false;
            if (drag)
                preview(drag, cursor);
            message('선택 위치 ' + cursor.x + ', ' + cursor.y + ' · Enter로 ' + (drag ? '끝점' : '시작점') + ' 지정');
        };
        canvas.onblur = () => { if (cursor) {
            release();
            update();
        } };
        function selectTool(tool) {
            release();
            mode = tool;
            update();
            message(get('Hint').textContent || '');
        }
        get('Mask').onclick = () => selectTool('mask');
        get('Crop').onclick = () => selectTool('crop');
        get('Undo').onclick = () => {
            release();
            history.pop();
            draw();
            message('마지막 편집을 취소했어요.');
        };
        get('Reset').onclick = () => {
            release();
            history = [];
            draw();
            message('가리기와 자르기를 모두 취소했어요. 원본을 확인하세요.');
        };
        get('Download').onclick = async () => {
            if (!alive() || !source || job || drag)
                return;
            const signal = begin();
            message('편집한 이미지를 PNG로 만들고 있어요.');
            try {
                // Encode only the opaque output canvas. Do not use the input file or its metadata.
                const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
                if (!alive() || signal.aborted)
                    return;
                if (!blob)
                    fail(failure);
                const a = document.createElement('a');
                a.download = 'subscription-proof.png';
                const url = a.href = URL.createObjectURL(blob);
                urls.set(url, setTimeout(() => revoke(url), 10000));
                a.click();
                message('저장한 PNG를 확인하고 응모 양식에 직접 첨부해 주세요.');
            }
            catch {
                if (alive() && !signal.aborted)
                    message('PNG 파일을 만들지 못했어요. 이미지를 더 작게 잘라 다시 시도하세요.', true);
            }
            finally {
                complete(signal);
            }
        };
        message(privacy);
        update();
        dialog.showModal();
    }
    window.addEventListener('pagehide', close);
    return Object.freeze({ open, close });
})();
