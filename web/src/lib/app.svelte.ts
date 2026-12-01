// Shared app state: accounts (for "Podaci od" and consent), the needs-a-look and open-signal counts
// for the nav badges, and the list of months that have data. At start the last bootstrap stored on this
// device is shown at once, then one bootstrap call refreshes everything; the neighbouring months
// follow on idle so a month switch is instant. Sync with the bank lives here too, so any screen
// can offer it.
import { api, type Account, type Anomaly, type Summary } from './api';
import { categoryNames, currentMonthKey } from './format';
import { month } from './month.svelte';

/** the signals that light the Više badge: open ones of the running month on this device's calendar
 *  (Zagreb); older open ones stay listed in Neobično, a finished trip no longer counts (owner,
 *  2026-09-24, UX review 7 top 4) */
export const badgeSignals = (anomalies: Anomaly[]) =>
	anomalies.filter((anomaly) => !anomaly.dismissed && anomaly.month.slice(0, 7) === currentMonthKey()).length;

export type SyncFailure = { at: string; reason: string };

/** the most recent failed bank pull of any account; a successful pull clears an account's */
export const latestSyncFailure = (accounts: Account[]): SyncFailure | null => {
	const failed = accounts.filter((account) => account.last_sync_error_at);
	if (!failed.length) return null;
	const latest = failed.reduce((a, b) => (a.last_sync_error_at! >= b.last_sync_error_at! ? a : b));
	return { at: latest.last_sync_error_at!, reason: latest.last_sync_error_reason ?? 'unexpected' };
};

class AppState {
	accounts = $state<Account[] | null>(null);
	summary = $state<Summary[] | null>(null);
	needsLook = $state<number>(0);
	/** the running month's Neobično signals not yet marked "U redu" (badgeSignals), for the badge on
	 *  Više; the Neobično screen keeps it current */
	openSignals = $state<number>(0);
	error = $state('');
	/** the server has not answered yet; what is on screen came from this device's store */
	warming = $state(false);
	/** before /api/me answers (a cold instance takes seconds): say so on screen */
	connecting = $state(true);
	/** bumped when fresh server data replaced the restored store; screens re-read on it */
	epoch = $state(0);
	/** bank sync in progress ("Osvježi"), with the message to show */
	syncing = $state(false);
	syncNote = $state('');
	private userId = '';

	get lastSynced(): string | null {
		const syncTimes = (this.accounts ?? []).map((account) => account.last_synced_at).filter(Boolean) as string[];
		return syncTimes.length ? syncTimes.sort().at(-1)! : null;
	}
	/** the most recent failed bank pull, for the line under "Podaci od" */
	get syncFailure(): SyncFailure | null {
		return latestSyncFailure(this.accounts ?? []);
	}
	get months(): string[] {
		return (this.summary ?? []).map((row) => row.month);
	}
	get hasAccounts(): boolean | null {
		return this.accounts === null ? null : this.accounts.length > 0;
	}

	private apply(bootstrap: { accounts: Account[]; summary: Summary[]; categories: { category_id: string; name: string; custom?: boolean }[]; anomalies?: Anomaly[] }) {
		for (const category of bootstrap.categories) if (category.custom) categoryNames[category.category_id] = category.name;
		this.accounts = bootstrap.accounts;
		this.summary = bootstrap.summary;
		this.needsLook = bootstrap.summary[0]?.uncategorized_count ?? 0;
		this.openSignals = badgeSignals(bootstrap.anomalies ?? []);
	}

	async load(userId: string, release: () => void = () => {}) {
		this.userId = userId;
		this.connecting = false;
		const stored = api.restore(userId);
		if (stored) {
			this.apply(stored);
			this.warming = true;
			release(); // screens read the restored numbers now; the bootstrap replaces them
		}
		try {
			const bootstrap = api.bootstrap(month.key, userId);
			if (!stored) release(); // nothing stored: reads wait for the bootstrap itself
			this.apply(await bootstrap);
			this.error = '';
			if (stored) this.epoch++;
			this.prefetchAround(month.key);
		} catch (error) {
			if (!stored) this.error = (error as Error).message;
			else console.error('bootstrap refresh failed; the numbers stored on this device stay on screen', error);
		} finally {
			this.warming = false;
		}
	}
	async refresh() {
		api.invalidate();
		await this.load(this.userId);
	}
	/** The previous and next month with data, fetched when the browser is idle. */
	prefetchAround(key: string) {
		const keys = this.months.map((monthIso) => monthIso.slice(0, 7)).sort();
		const index = keys.indexOf(key);
		if (index < 0) return;
		const around = [keys[index - 1], keys[index + 1]].filter(Boolean);
		const run = () => around.forEach((monthKey) => api.prefetchMonth(monthKey));
		if ('requestIdleCallback' in window) (window as Window).requestIdleCallback(run, { timeout: 1500 });
		else setTimeout(run, 300);
	}
	/** Pull new transactions from the bank now and wait for the numbers (a minute or two). */
	async sync(): Promise<void> {
		if (this.syncing) return;
		this.syncing = true;
		this.syncNote = 'Povlačim iz banke…';
		const before = this.lastSynced;
		const failedBefore = this.syncFailure?.at;
		try {
			await api.sync();
			for (let i = 0; i < 30; i++) {
				await new Promise((resolve) => setTimeout(resolve, 5000));
				const accounts = await api.accounts(true);
				const latest = accounts.map((account) => account.last_synced_at).filter(Boolean).sort().at(-1) ?? null;
				if (latest && latest !== before) {
					this.syncNote = 'Osvježavam brojke…';
					// the transform job needs a minute after the ingest before the marts are new
					await new Promise((resolve) => setTimeout(resolve, 60000));
					await this.refresh();
					this.syncNote = '';
					return;
				}
				// every account failed: the line under "Podaci od" says why, no need to wait longer
				const failed = latestSyncFailure(accounts);
				if (failed && failed.at !== failedBefore) {
					this.accounts = accounts;
					this.syncNote = '';
					return;
				}
			}
			this.syncNote = 'Još traje. Osvježi za minutu.';
		} catch (error) {
			this.syncNote = (error as Error).message;
		} finally {
			this.syncing = false;
		}
	}
}

export const app = new AppState();
