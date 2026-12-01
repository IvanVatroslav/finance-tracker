/// <reference types="@sveltejs/kit" />
/// <reference no-default-lib="true"/>
/// <reference lib="esnext" />
/// <reference lib="webworker" />

// App shell cache only. API responses are never cached: money numbers must be fresh, and the
// IAP session cookie must go to the network.
import { build, files, version } from '$service-worker';

const worker = self as unknown as ServiceWorkerGlobalScope;
const CACHE = `financier-${version}`;
const ASSETS = [...build, ...files];

worker.addEventListener('install', (event) => {
	event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(ASSETS)).then(() => worker.skipWaiting()));
});

worker.addEventListener('activate', (event) => {
	event.waitUntil(
		caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key))))
	);
});

worker.addEventListener('fetch', (event) => {
	const url = new URL(event.request.url);
	if (event.request.method !== 'GET' || url.origin !== location.origin) return;
	if (url.pathname.startsWith('/api/') || url.pathname === '/callback') return;
	if (ASSETS.includes(url.pathname)) {
		event.respondWith(caches.open(CACHE).then((cache) => cache.match(url.pathname).then((cached) => cached ?? fetch(event.request))));
		return;
	}
	// navigation: network first, fall back to the cached shell
	if (event.request.mode === 'navigate') {
		event.respondWith(
			fetch(event.request).catch((failure) => {
				// fetch rejects with a TypeError only when the network is unreachable: offline, the shell serves
				if (!(failure instanceof TypeError)) throw failure;
				return caches.open(CACHE).then((cache) => cache.match('/index.html').then((cached) => cached ?? Response.error()));
			})
		);
	}
});
