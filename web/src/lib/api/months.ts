// A month's numbers, the Analiza view over a range, and the balance over time.

import { get } from './cache';
import { queryString } from './http';
import { paths, type AnalysisFilter } from './paths';

export type Summary = {
	month: string;
	income: number;
	outflow: number;
	outflow_gross: number;
	refunds: number;
	/** "Jednokratni trošak" in this month: in outflow and net, not in the averages */
	one_off: number;
	net: number;
	/** net without the one-offs: what "zadnja 3 mj." and the goals' pace use */
	net_regular: number;
	savings_rate: number | null;
	transfer_volume: number;
	txn_count: number;
	pending_count: number;
	uncategorized_count: number;
	uncategorized_spend: number;
	uncategorized_share: number | null;
	outflow_prev_month: number | null;
	outflow_avg_3m: number | null;
	income_prev_month: number | null;
};

export type Pace = {
	month: string;
	day: number;
	days_in_month: number;
	/** what the change compares with: the same days of the month before, the whole of it once the month is over */
	prev_from: string;
	prev_to: string;
	to_date: number;
	/** the one-offs inside to_date; the comparison leaves them out */
	one_off: number;
	prev_same_span: number;
	prev_full: number;
	projected: number;
	uncategorized_count: number;
	uncategorized_spend: number;
	pending_count: number;
};

export type MonthCategory = {
	category_id: string;
	category_name: string;
	total: number;
	total_gross: number;
	refunds: number;
	income_total: number;
	txn_count: number;
	/** total without a one-off; the deltas and averages are measured on this */
	total_regular?: number;
	delta_vs_prev_month: number | null;
	delta_vs_3m_avg: number | null;
	avg_3m: number | null;
	share_of_month: number | null;
	/** spend to date without one-offs minus the same of prev_from..prev_to (Pace); null without a baseline */
	change: number | null;
	prev_same_span: number;
};

export type MonthMerchant = {
	merchant_key: string;
	merchant_display: string;
	category_id: string;
	total: number;
	total_gross: number;
	refunds: number;
	txn_count: number;
	last_seen: string;
	is_new_this_month: boolean;
	rank_in_month: number;
};

export type Granularity = 'day' | 'week' | 'month';
export type GroupBy = 'category' | 'merchant' | 'account';
type AnalysisGroup = {
	key: string;
	label: string | null;
	total: number;
	txn_count: number;
	prev_total: number;
	/** without one-offs, against the previous span; null without a baseline */
	change: number | null;
	share: number | null;
	rank: number;
};
export type Analysis = {
	from: string;
	to: string;
	prev_from: string;
	prev_to: string;
	granularity: Granularity;
	group_by: GroupBy;
	groups: AnalysisGroup[];
	top_keys: string[];
	periods: { period: string; key: string; total: number }[];
	period_totals: { period: string; spend: number; income: number; refunds: number }[];
	total: number;
	prev_total: number;
	change: number | null;
	income_total: number;
	prev_income_total: number;
};

export type BalanceHistory = { current: number | null; as_of: string | null; months: { month: string; balance: number }[] };
export type BalanceSeries = { current: number | null; as_of: string | null; days: { date: string; balance: number }[] };

export const monthsApi = {
	pace: (month: string) => get<Pace>(paths.pace(month)),
	monthCategories: (month: string) => get<MonthCategory[]>(paths.monthCategories(month)),
	monthMerchants: (month: string, limit = 20) => get<MonthMerchant[]>(paths.monthMerchants(month, limit)),
	balanceSeries: (range: { from: string; to: string }) => get<BalanceSeries>(`/api/balances/series${queryString(range)}`),
	analysis: (filter: AnalysisFilter) => get<Analysis>(paths.analysis(filter))
};
