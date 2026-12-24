// 알림 표시 전용. fetch 를 가로채지 않는다(이 주소 아래의 다른 대시보드에 영향을 주지 않기 위해).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(
    self.clients.matchAll({ type: 'window' }).then((list) => {
      const home = list.find((c) => new URL(c.url).pathname === '/');
      return home ? home.focus() : self.clients.openWindow('/');
    })
  );
});
