// The last bootstrap per user and the last recaps, kept on this device so a cold start shows numbers at once.

import type { Recap } from './recaps';
import type { Bootstrap } from './session';

const STORE = 'financier.bootstrap';
const RECAPS = 'financier.recaps';

export function persist(userId: string, bootstrap: Bootstrap) {
	try {
		localStorage.setItem(STORE, JSON.stringify({ userId, at: Date.now(), b: bootstrap }));
	} catch (error) {
		// quota full or storage blocked (private mode): the next cold start waits for the server
		if (!(error instanceof DOMException)) throw error;
	}
}
export function restore(userId: string): Bootstrap | null {
	try {
		const storedJson = localStorage.getItem(STORE);
		if (!storedJson) return null;
		const entry = JSON.parse(storedJson) as { userId: string; at: number; b: Bootstrap };
		if (entry.userId !== userId) {
			localStorage.removeItem(STORE);
			return null;
		}
		return entry.b;
	} catch (error) {
		// storage blocked (private mode) or a corrupt entry: start as if nothing was stored
		if (!(error instanceof DOMException || error instanceof SyntaxError)) throw error;
		return null;
	}
}
export function forgetStored() {
	try {
		localStorage.removeItem(STORE);
		localStorage.removeItem(RECAPS);
	} catch (error) {
		// storage blocked (private mode): nothing was stored to forget
		if (!(error instanceof DOMException)) throw error;
	}
}
/** The recaps last read on this device (~1 kB each): shown before the server answers. */
export function storedRecaps(): Recap[] | null {
	try {
		const storedJson = localStorage.getItem(RECAPS);
		return storedJson ? (JSON.parse(storedJson) as Recap[]) : null;
	} catch (error) {
		// storage blocked (private mode) or a corrupt entry: the server's answer fills the screen
		if (!(error instanceof DOMException || error instanceof SyntaxError)) throw error;
		return null;
	}
}
export function persistRecaps(recaps: Recap[]) {
	try {
		localStorage.setItem(RECAPS, JSON.stringify(recaps.slice(0, 24)));
	} catch (error) {
		// quota full or storage blocked (private mode): the recaps are read from the server next time
		if (!(error instanceof DOMException)) throw error;
	}
}
