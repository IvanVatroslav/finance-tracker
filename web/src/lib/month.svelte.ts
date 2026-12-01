// Selected month, shared by every screen. Persists per device, but the morning screen must open
// on the current month: a stored older month is dropped after a few hours (UX review 2, top 2).
import { currentMonthKey, localIsoDate, previousMonthIso } from './format';

const KEY = 'financier.month';
const AT = 'financier.month.at';
const STALE_MS = 3 * 60 * 60 * 1000;

function initial(): string {
	const now = currentMonthKey();
	try {
		const stored = localStorage.getItem(KEY);
		const at = Number(localStorage.getItem(AT) || 0);
		if (!stored) return now;
		if (stored < now && Date.now() - at > STALE_MS) return now;
		return stored;
	} catch (error) {
		// storage blocked (private mode): open on the current month
		if (!(error instanceof DOMException)) throw error;
		return now;
	}
}

class MonthState {
	/** the month picked on the strip, kept per device */
	chosen = $state(initial());
	/** a month one screen shows for a recap link: never stored, dropped by leave() once the layout
	 *  navigates to another screen, so the other tabs stay on the chosen month (owner, 2026-09-24,
	 *  UX review 7 top 9). The link says so with ?visit=1 next to ?month=. */
	visiting = $state<{ key: string; path: string } | null>(null);
	get key(): string {
		return this.visiting?.key ?? this.chosen;
	}
	visit(key: string, path: string) {
		this.visiting = { key, path };
	}
	/** navigation to another screen ends a visit */
	leave(path: string) {
		if (this.visiting && this.visiting.path !== path) this.visiting = null;
	}
	set(key: string) {
		this.visiting = null;
		this.chosen = key;
		try {
			localStorage.setItem(KEY, key);
			localStorage.setItem(AT, String(Date.now()));
		} catch (error) {
			// storage blocked (private mode): the month holds for this visit only
			if (!(error instanceof DOMException)) throw error;
		}
	}
	/** ISO first-of-month for API rows that carry "YYYY-MM-01" */
	get iso() {
		return `${this.key}-01`;
	}
}

export const month = new MonthState();

/** Analiza's merchant table for one month, where Trgovci lives since 2026-09-24. Analiza keeps its
 *  period in the address and never reads the shared month, so this link moves nothing, as ?visit=1. */
export function merchantsHref(key: string): string {
	const current = currentMonthKey();
	const [year, monthNumber] = key.split('-').map(Number);
	const period =
		key === current ? 'preset=month'
		: key === previousMonthIso(current).slice(0, 7) ? 'preset=prev'
		: `preset=custom&from=${key}-01&to=${localIsoDate(new Date(year, monthNumber, 0))}`;
	return `/analysis?${period}&by=merchant#trgovci`;
}

/** Mjesečni's own month, the only tab that leaves the shared one (owner, 2026-09-24): it opens on
 *  the latest month with a recap, so not on a running month that has none; a month picked on its
 *  strip holds for the visit. */
class RecapMonthState {
	picked = $state<string | null>(null);
	latest = $state<string | null>(null);
	get key(): string {
		return this.picked ?? this.latest ?? currentMonthKey();
	}
	get iso() {
		return `${this.key}-01`;
	}
	/** the "YYYY-MM" keys of the months that have a recap */
	settle(recapMonths: string[]) {
		this.latest = [...recapMonths].sort().at(-1) ?? null;
	}
	set(key: string) {
		this.picked = key;
	}
}

export const recapMonth = new RecapMonthState();
