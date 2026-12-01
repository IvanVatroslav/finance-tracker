// Sign-in and the bootstrap: everything the five tabs need for one month in one round trip,
// seeded into the cache under the same keys the single endpoints use.

import type { Account, UserSettings } from './account';
import { cached, get, inflight, post, seed, warmWith } from './cache';
import { persist, restore } from './device';
import { ApiError, queryString, raw } from './http';
import type { Analysis, BalanceHistory, MonthCategory, MonthMerchant, Pace, Summary } from './months';
import { monthTransactionFilter, paths, SUMMARY_MONTHS } from './paths';
import type { Goals } from './planning';
import type { Anomaly, Category, Recurring, Transaction } from './transactions';

type Bundle = { month: string; pace: Pace; categories: MonthCategory[]; merchants: MonthMerchant[]; transactions: Transaction[]; analysis: Analysis };
export type Bootstrap = { accounts: Account[]; summary: Summary[]; categories: Category[]; recurring: Recurring[]; anomalies: Anomaly[]; balances: BalanceHistory; settings?: UserSettings; goals?: Goals; month: Bundle };

function seedBootstrap(bootstrap: Bootstrap) {
	seed(paths.accounts, bootstrap.accounts);
	seed(paths.summary(SUMMARY_MONTHS), bootstrap.summary);
	seed(paths.categories, bootstrap.categories);
	seed(paths.recurring, bootstrap.recurring);
	seed(paths.anomalies, bootstrap.anomalies);
	if (bootstrap.balances) seed(paths.balances, bootstrap.balances);
	if (bootstrap.settings) seed(paths.settings, bootstrap.settings);
	if (bootstrap.goals) seed(paths.goals, bootstrap.goals);
	seedBundle(bootstrap.month);
}

function seedBundle(bundle: Bundle) {
	seed(paths.pace(bundle.month), bundle.pace);
	seed(paths.monthCategories(bundle.month), bundle.categories);
	seed(paths.monthMerchants(bundle.month, 60), bundle.merchants);
	seed(paths.monthMerchants(bundle.month, 5), bundle.merchants.slice(0, 5));
	seed(paths.transactions(monthTransactionFilter(bundle.month)), bundle.transactions);
	seed(paths.analysis({ from: bundle.analysis.from, to: bundle.analysis.to, granularity: bundle.analysis.granularity, group_by: bundle.analysis.group_by, top: 8 }), bundle.analysis);
}

export const sessionApi = {
	config: () => get<{ google_client_id: string }>('/api/config'),
	logout: () => post<{ ok: boolean }>('/api/auth/logout'),
	me: () => raw<{ email: string; user_id: string }>('/api/me'),
	/** Everything the five tabs need for one month, in one round trip; fills the cache. */
	bootstrap: async (month: string, userId: string) => {
		const bootstrap = await warmWith(raw<Bootstrap>(`/api/bootstrap${queryString({ month })}`));
		seedBootstrap(bootstrap);
		persist(userId, bootstrap);
		return bootstrap;
	},
	/** The last bootstrap of this user from this device, so the numbers are on screen before the
	 *  server answers (a cold Cloud Run instance takes seconds). Returns it when there is one. */
	restore: (userId: string): Bootstrap | null => {
		const bootstrap = restore(userId);
		if (bootstrap) seedBootstrap(bootstrap);
		return bootstrap;
	},
	/** Prefetch of a month (no loading indicator); a no-op when it is already cached. */
	prefetchMonth: async (month: string) => {
		const key = `/api/months/${month}/bundle`;
		if (cached(paths.pace(month)) || inflight.has(key)) return;
		const request = raw<Bundle>(key, { quiet: true })
			.then(seedBundle)
			.catch((error) => {
				// a failed prefetch is harmless: the screen reads the month itself and shows its error;
				// rethrowing here would reject the shared inflight entry that screen may be awaiting
				if (!(error instanceof ApiError)) console.error('month prefetch failed', key, error);
			})
			.finally(() => inflight.delete(key));
		inflight.set(key, request);
		await request;
	}
};
