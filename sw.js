// 알림 표시 전용. fetch 를 가로채지 않는다(이 주소 아래의 다른 대시보드에 영향을 주지 않기 위해).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
// 받은 푸시는 반드시 표시한다. 표시하지 않으면 아이폰이 알림 권한을 거둔다
self.addEventListener('push', (e) => {
  let d = {};
  try { d = e.data.json(); } catch {}
  e.waitUntil(self.registration.showNotification(d.title || 'DashHome', { body: d.body || '새 알림이 있어요', icon: '/icon-192.png', tag: d.tag }));
});
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(
    self.clients.matchAll({ type: 'window' }).then((list) => {
      const home = list.find((c) => new URL(c.url).pathname === '/');
      if (!home) return self.clients.openWindow('/');
      home.postMessage('refresh');
      return home.focus();
    })
  );
});
