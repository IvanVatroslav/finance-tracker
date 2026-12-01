// Transactions and their categories, recurring payments and anomalies.

import { get, invalidate, post, remove } from './cache';
import { queryString, raw } from './http';
import { paths, type TransactionFilter } from './paths';

export type Transaction = {
	transaction_id: string;
	account_id: string;
	booking_date: string;
	amount: number;
	currency: string;
	status: 'booked' | 'pending';
	counterparty_name: string | null;
	merchant_key: string | null;
	merchant_display: string | null;
	remittance_info: string | null;
	category_id: string;
	category_source: string;
	/** the model's guess when it was not sure enough to decide (category stays 'other') */
	suggested_category_id: string | null;
	merchant_confidence: number | null;
	is_transfer: boolean;
	is_refund: boolean;
	is_one_off?: boolean;
	spend: number;
	refund: number;
	income: number;
	spend_net: number;
};

export type Category = { category_id: string; name: string; is_transfer: boolean; is_income: boolean; custom?: boolean };

export type Recurring = {
	merchant_key: string;
	merchant_display: string;
	category_id: string;
	months_present: number;
	expected_amount: number;
	amount_cv: number;
	last_seen: string;
	charges_per_month: number;
	cadence: string;
	missing_last_month: boolean;
};

export type Anomaly = {
	kind: 'transaction' | 'category' | 'price_change' | 'new_merchant' | 'big_day' | 'duplicate';
	other_date?: string;
	month: string;
	category_id: string;
	category_name: string;
	transaction_id: string | null;
	booking_date: string | null;
	merchant_display: string | null;
	merchant_key: string | null;
	amount: number;
	reference_amount: number;
	pct_over: number | null;
	/** what "U redu" is keyed on (transaction, day or month|category) */
	ref: string;
	dismissed: boolean;
};

export const transactionsApi = {
	categories: () => get<Category[]>(paths.categories),
	setOneOff: async (id: string, is_one_off: boolean) => {
		const out = await raw<{ transaction_id: string; is_one_off: boolean }>(`/api/transactions/${id}/one-off`, {
			method: 'PUT',
			body: JSON.stringify({ is_one_off })
		});
		invalidate();
		return out;
	},
	addCategory: (name: string) => post<Category>('/api/categories', { name }),
	addTransaction: (body: { booking_date: string; amount: number; name: string; note?: string; category_id?: string }) =>
		post<Transaction>('/api/transactions', body),
	deleteTransaction: (id: string) => remove<{ transaction_id: string; deleted: boolean }>(`/api/transactions/${id}`),
	categoryHistory: (id: string, months = 13) =>
		get<{ month: string; total: number; total_regular?: number; txn_count: number; delta_vs_prev_month: number | null; avg_3m: number | null }[]>(
			`/api/categories/${id}/history${queryString({ months })}`
		),
	recurring: () => get<Recurring[]>(paths.recurring),
	dismissAnomaly: (kind: Anomaly['kind'], ref: string, dismissed = true) =>
		post<{ kind: string; ref: string; dismissed: boolean }>('/api/anomalies/dismiss', { kind, ref, dismissed }),
	anomalies: () => get<Anomaly[]>(paths.anomalies),
	transactions: (filter: TransactionFilter) => get<Transaction[]>(paths.transactions(filter)),
	setCategory: (id: string, category_id: string, note?: string) =>
		post<{ transaction_id: string; category_id: string }>(`/api/transactions/${id}/category`, { category_id, note }),
	setMerchantCategory: (merchant_key: string, category_id: string) =>
		post<{ merchant_key: string; category_id: string }>('/api/merchants/category', { merchant_key, category_id }),
	clearCategory: (id: string) => remove<{ transaction_id: string; cleared: boolean }>(`/api/transactions/${id}/category`),
	clearMerchantCategory: (merchant_key: string) =>
		remove<{ merchant_key: string; cleared: boolean }>(`/api/merchants/category${queryString({ merchant_key })}`)
};
