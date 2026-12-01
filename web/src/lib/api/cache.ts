// GET responses are cached in memory for a few minutes so moving between screens is instant;
// every write (category, sync, consent) clears the cache.

import { raw } from './http';

const TTL_MS = 5 * 60 * 1000;
const cache = new Map<string, { at: number; data: unknown }>();
export const inflight = new Map<string, Promise<unknown>>();

/** Forget everything cached; called after writes and on manual refresh. */
export function invalidate(prefix = '') {
	for (const path of [...cache.keys()]) if (path.startsWith(prefix)) cache.delete(path);
}

/** A response put into the cache as if it had been fetched (bootstrap and month bundles). */
export function seed(path: string, data: unknown) {
	cache.set(path, { at: Date.now(), data });
}
export function cached<T>(path: string): T | undefined {
	const hit = cache.get(path);
	return hit && Date.now() - hit.at < TTL_MS ? (hit.data as T) : undefined;
}

/** While the bootstrap is in flight every read waits for it instead of firing its own request. */
let warming: Promise<unknown> | null = null;
/** Hold every read until the app knows who is signed in and has restored the device store;
 *  returns the release. Without it the first screen fires its own requests before /api/me. */
export function holdReads(): () => void {
	let release: () => void = () => {};
	const gate = new Promise<void>((resolve) => (release = resolve));
	warming = gate;
	return () => {
		release();
		if (warming === gate) warming = null;
	};
}
/** Every read waits for `request` (the bootstrap) until it settles. */
export async function warmWith<T>(request: Promise<T>): Promise<T> {
	// the gate only waits for the settle; the error itself reaches the caller through `await request`
	warming = request.catch(() => undefined);
	try {
		return await request;
	} finally {
		warming = null;
	}
}

/** Cached GET: fresh hit returns immediately, concurrent callers share one request. */
export function get<T>(path: string): Promise<T> {
	const hit = cache.get(path);
	if (hit && Date.now() - hit.at < TTL_MS) return Promise.resolve(hit.data as T);
	if (warming) return warming.then(() => get<T>(path));
	const pending = inflight.get(path);
	if (pending) return pending as Promise<T>;
	const request = raw<T>(path)
		.then((data) => {
			cache.set(path, { at: Date.now(), data });
			return data;
		})
		.finally(() => inflight.delete(path));
	inflight.set(path, request);
	return request;
}

export async function post<T>(path: string, body?: unknown): Promise<T> {
	const out = await raw<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) });
	invalidate();
	return out;
}

export async function remove<T>(path: string): Promise<T> {
	const out = await raw<T>(path, { method: 'DELETE' });
	invalidate();
	return out;
}
