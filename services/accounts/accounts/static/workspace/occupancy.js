(function () {
  const count = document.querySelector('#occupancy-count');
  if (!count) return;
  let timer = null;

  async function refresh() {
    if (document.hidden) return;
    try {
      const response = await fetch(count.dataset.url, { credentials: 'same-origin' });
      if (response.status === 401) {
        window.clearInterval(timer);
        return;
      }
      if (response.ok) count.textContent = (await response.json()).occupancy;
    } catch {
      // Keep the last known count and try again on the next interval.
    }
  }

  timer = window.setInterval(refresh, 10000);
  document.addEventListener('visibilitychange', refresh);
}());
