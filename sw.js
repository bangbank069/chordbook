// ให้เปิดได้ตอนไม่มีเน็ต: ไฟล์ของเว็บใช้ของใหม่จากเน็ตก่อน รูปคอร์ดใช้ที่เก็บไว้ก่อน
const APP = "app-v1";
const SHEETS = "sheets";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icon-192.png"];

self.addEventListener("install", e => {
  self.skipWaiting();
  e.waitUntil(caches.open(APP).then(c => c.addAll(SHELL)));
});
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  if (url.hostname === "chordtabs.in.th" && url.pathname.startsWith("/img/")) {
    e.respondWith(caches.open(SHEETS).then(async cache => {
      const hit = await cache.match(req.url);
      if (hit) return hit;
      const res = await fetch(req);
      if (res.ok || res.type === "opaque") await cache.put(req.url, res.clone()).catch(() => {});
      return res;
    }));
  } else if (url.origin === location.origin) {
    e.respondWith(fetch(req).then(async res => {
      if (res.ok) await (await caches.open(APP)).put(req, res.clone());
      return res;
    }).catch(async () => (await caches.match(req, { ignoreSearch: true })) || Response.error()));
  }
});
