(async function () {
  if (!window.BarcodeDetector || !navigator.mediaDevices?.getUserMedia) return;
  const formats = await BarcodeDetector.getSupportedFormats().catch(() => []);
  if (!formats.includes('qr_code')) return;

  const toggle = document.querySelector('#camera-toggle');
  const video = document.querySelector('#check-in-camera');
  const status = document.querySelector('#camera-status');
  const code = document.querySelector('#id_membership_code');
  const detector = new BarcodeDetector({ formats: ['qr_code'] });
  let stream = null;

  function stopCamera() {
    stream?.getTracks().forEach(track => track.stop());
    stream = null;
    video.srcObject = null;
    video.hidden = true;
    toggle.textContent = 'Use camera';
  }

  async function readFrame() {
    if (!stream) return;
    try {
      if (video.readyState >= 2) {
        const codes = await detector.detect(video);
        const match = codes.find(item => /^[0-9a-f-]{36}$/i.test(item.rawValue));
        if (match && stream) {
          code.value = match.rawValue;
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
    if (stream) window.setTimeout(readFrame, 180);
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
      toggle.textContent = 'Stop camera';
      readFrame();
    } catch {
      stopCamera();
      status.textContent = 'Camera access failed. Use a connected scanner or paste the code.';
    } finally {
      toggle.disabled = false;
    }
  });
  window.addEventListener('pagehide', stopCamera);
}());
