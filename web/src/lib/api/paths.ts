import { queryString } from './http';
import type { Granularity, GroupBy } from './months';

export type AnalysisFilter = { from: string; to: string; granularity: Granularity; group_by: GroupBy; top?: number };
export type TransactionFilter = { month?: string; category?: string; merchant?: string; q?: string; uncategorized?: boolean; limit?: number; offset?: number };

/** Cache keys, shared by the single endpoints and by the bundles that pre-fill them. */
export const paths = {
	accounts: '/api/accounts',
	categories: '/api/categories',
	recurring: '/api/recurring',
	anomalies: '/api/anomalies',
	balances: '/api/balances',
	settings: '/api/settings',
	goals: '/api/goals',
	verdict: '/api/verdict',
	summary: (months: number) => `/api/summary${queryString({ months })}`,
	pace: (month: string) => `/api/months/${month}/pace`,
	monthCategories: (month: string) => `/api/months/${month}/categories`,
	monthMerchants: (month: string, limit: number) => `/api/months/${month}/merchants${queryString({ limit })}`,
	transactions: (filter: TransactionFilter) => `/api/transactions${queryString(filter)}`,
	analysis: (filter: AnalysisFilter) => `/api/analysis${queryString(filter)}`
};
export const SUMMARY_MONTHS = 36;
/** The transactions screen's unfiltered request for a month; the bundle answers exactly this. */
export const monthTransactionFilter = (month: string): TransactionFilter => ({ month, uncategorized: false, limit: 400 });
