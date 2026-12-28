(function () {
  const toggle = document.querySelector('#camera-toggle');
  const video = document.querySelector('#check-in-camera');
  const status = document.querySelector('#camera-status');
  const code = document.querySelector('#id_membership_code');
  let stream = null;
  let detectorReady = null;

  if (!navigator.mediaDevices?.getUserMedia) {
    status.textContent = window.isSecureContext
      ? 'This browser cannot use the camera. Use a connected scanner or paste the code.'
      : 'Camera scanning needs HTTPS or localhost. Use a connected scanner or paste the code.';
    return;
  }

  // Each detector resolves to the text of the QR codes in the current video frame.
  async function nativeDetector() {
    if (!window.BarcodeDetector) return null;
    const formats = await BarcodeDetector.getSupportedFormats().catch(() => []);
    if (!formats.includes('qr_code')) return null;
    const detector = new BarcodeDetector({ formats: ['qr_code'] });
    return async () => (await detector.detect(video)).map(item => item.rawValue);
  }

  // Many desktop browsers have no built-in QR detection, so load jsQR only for those.
  async function bundledDetector() {
    await new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = video.dataset.decoder;
      script.onload = resolve;
      script.onerror = reject;
      document.head.append(script);
    });
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d', { willReadFrequently: true });
    return async () => {
      const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      const frame = context.getImageData(0, 0, canvas.width, canvas.height);
      const result = jsQR(frame.data, frame.width, frame.height);
      return result ? [result.data] : [];
    };
  }

  async function loadDetector() {
    return (await nativeDetector()) || bundledDetector();
  }

  function stopCamera() {
    stream?.getTracks().forEach(track => track.stop());
    stream = null;
    video.srcObject = null;
    video.hidden = true;
    toggle.textContent = 'Use camera';
  }

  async function readFrame(detect) {
    if (!stream) return;
    try {
      if (video.readyState >= 2) {
        const match = (await detect()).find(value => /^[0-9a-f-]{36}$/i.test(value));
        if (match && stream) {
          code.value = match;
          stopCamera();
          code.form.requestSubmit();
          return;
        }
      }
    } catch {
      stopCamera();
      status.textContent = 'Camera scanning stopped. Use a connected scanner or paste the code.';
      return;
    }
    if (stream) window.setTimeout(readFrame, 180, detect);
  }

  toggle.hidden = false;
  toggle.addEventListener('click', async () => {
    status.textContent = '';
    if (stream) {
      stopCamera();
      return;
    }
    toggle.disabled = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } } });
      video.srcObject = stream;
      video.hidden = false;
      await video.play();
      detectorReady ??= loadDetector();
      const detect = await detectorReady;
      toggle.textContent = 'Stop camera';
      status.textContent = 'Point the camera at the member’s QR code.';
      readFrame(detect);
    } catch {
      detectorReady = null;
      stopCamera();
      status.textContent = 'Camera scanning failed to start. Check the camera permission, or use a connected scanner or paste the code.';
    } finally {
      toggle.disabled = false;
    }
  });
  window.addEventListener('pagehide', stopCamera);
}());
