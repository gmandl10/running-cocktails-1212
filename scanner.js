// Guest pass scanner for Team Red. The invitation page loads this file only when the API says
// the invitation belongs to a Red player (canScan), so Blue players never get it.
// Scans made here are sent with the scanner's own invitation code; only those count.
(function () {
    const API_SCAN_URL = "https://running-cocktails-1212.vercel.app/api/scan";
    const JSQR_URL = "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.js";
    const JSQR_SRI = "sha384-b5Ya4Bq3qCyz39m2ISh+4DxjAIljdeFwK/BsXLuj9gugaNwAcj/ia15fxNZL9Nlx";

    const de = document.documentElement.lang === 'de';
    const T = de ? {
        button: 'Gästepass scannen',
        again: 'Nächsten scannen',
        close: 'Schließen',
        loading: 'Kamera startet…',
        aim: 'Halte die Kamera auf den QR-Code.',
        checking: 'Wird geprüft…',
        done: (n) => `✓ Gästepass von ${n} ist gescannt`,
        late: 'Es ist nach Mitternacht: Scans zählen nicht mehr.',
        notPass: 'Das ist kein Gästepass von heute Abend.',
        noCamera: 'Kein Kamerazugriff. Erlaube die Kamera für diese Seite in den Browser-Einstellungen und versuch es nochmal.',
        failed: 'Scan konnte nicht gespeichert werden. Versuch es nochmal.'
    } : {
        button: 'Scan a guest pass',
        again: 'Scan another',
        close: 'Close',
        loading: 'Starting camera…',
        aim: 'Point the camera at the QR code.',
        checking: 'Checking…',
        done: (n) => `✓ ${n}'s guest pass is scanned`,
        late: "It's past midnight: scans don't count any more.",
        notPass: "That's not a guest pass from tonight.",
        noCamera: 'No camera access. Allow the camera for this page in your browser settings and try again.',
        failed: "The scan couldn't be saved. Please try again."
    };

    let jsqrPromise = null;
    function loadJsQR() {
        if (window.jsQR) return Promise.resolve();
        if (!jsqrPromise) {
            jsqrPromise = new Promise((resolve, reject) => {
                const s = document.createElement('script');
                s.src = JSQR_URL;
                s.integrity = JSQR_SRI;
                s.crossOrigin = 'anonymous';
                s.onload = resolve;
                s.onerror = () => { jsqrPromise = null; reject(new Error('jsQR')); };
                document.head.appendChild(s);
            });
        }
        return jsqrPromise;
    }

    // Accepts the pass.html?t=... URL the guest pass QR holds (or a bare 8-character id)
    function passId(text) {
        try {
            const url = new URL(text);
            if (/pass\.html$/.test(url.pathname)) return url.searchParams.get('t') || '';
        } catch (e) { /* not a URL */ }
        return /^[A-Za-z0-9]{8}$/.test(text.trim()) ? text.trim() : '';
    }

    const btnClass = 'text-[10px] sm:text-xs tracking-wider uppercase border rounded-full px-4 py-2 transition-colors';

    window.setupScanner = function (container, myCode) {
        container.innerHTML = '';
        const button = document.createElement('button');
        button.type = 'button';
        button.className = `${btnClass} text-accent border-accent/50 hover:text-creamText hover:border-creamText`;
        button.innerHTML = '<i class="fa-solid fa-qrcode mr-1.5"></i>';
        button.append(T.button);

        const panel = document.createElement('div');
        panel.className = 'hidden space-y-3 pt-2';
        const video = document.createElement('video');
        video.setAttribute('playsinline', '');
        video.muted = true;
        video.className = 'mx-auto w-full max-w-xs aspect-square object-cover rounded-xl bg-black';
        const status = document.createElement('p');
        status.className = 'text-sm text-creamText';
        const actions = document.createElement('div');
        actions.className = 'flex justify-center gap-2';
        const again = document.createElement('button');
        again.type = 'button';
        again.className = `hidden ${btnClass} text-accent border-accent/50`;
        again.textContent = T.again;
        const close = document.createElement('button');
        close.type = 'button';
        close.className = `${btnClass} text-subtleText border-subtleText/40`;
        close.textContent = T.close;
        actions.append(again, close);
        panel.append(video, status, actions);
        container.append(button, panel);

        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d', { willReadFrequently: true });
        let stream = null;
        let frame = null;

        function stopCamera() {
            if (frame) cancelAnimationFrame(frame);
            frame = null;
            if (stream) stream.getTracks().forEach((t) => t.stop());
            stream = null;
            video.srcObject = null;
            video.classList.add('hidden');
        }

        async function record(id) {
            status.textContent = T.checking;
            try {
                const response = await fetch(API_SCAN_URL, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ t: id, by: myCode })
                });
                const data = await response.json();
                if (response.status === 404 || response.status === 400) status.textContent = T.notPass;
                else if (!response.ok) status.textContent = T.failed;
                else if (data.expired) status.textContent = T.late;
                else status.textContent = T.done(data.firstName || '?');
            } catch (e) {
                status.textContent = T.failed;
            }
            again.classList.remove('hidden');
        }

        function tick() {
            if (!stream) return;
            if (video.readyState === video.HAVE_ENOUGH_DATA && video.videoWidth) {
                canvas.width = video.videoWidth;
                canvas.height = video.videoHeight;
                ctx.drawImage(video, 0, 0);
                const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
                const found = window.jsQR(img.data, img.width, img.height, { inversionAttempts: 'dontInvert' });
                if (found && found.data) {
                    const id = passId(found.data);
                    if (id) {
                        stopCamera();
                        record(id);
                        return;
                    }
                    status.textContent = T.notPass;
                }
            }
            frame = requestAnimationFrame(tick);
        }

        async function start() {
            panel.classList.remove('hidden');
            button.classList.add('hidden');
            again.classList.add('hidden');
            video.classList.remove('hidden');
            status.textContent = T.loading;
            try {
                await loadJsQR();
                stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false });
                video.srcObject = stream;
                await video.play();
                status.textContent = T.aim;
                frame = requestAnimationFrame(tick);
            } catch (e) {
                stopCamera();
                status.textContent = T.noCamera;
                again.classList.remove('hidden');
            }
        }

        button.addEventListener('click', start);
        again.addEventListener('click', start);
        close.addEventListener('click', () => {
            stopCamera();
            panel.classList.add('hidden');
            button.classList.remove('hidden');
        });
    };
})();
