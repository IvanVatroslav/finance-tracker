// The broker (Trading 212): holdings, return, and Stanje snapshots.

import { get, invalidate } from './cache';
import { queryString, raw } from './http';

export type Snapshot = { taken_at: string; source: 'auto' | 'manual'; bank: number; broker: number | null; total: number };
export type SnapshotDiff = {
	from: string;
	to: string;
	hours: number;
	change: number;
	per_hour: number | null;
	per_day: number | null;
	bank_change: number;
	broker_change: number | null;
	deposits: number;
	/** sent to invest where the app reads no value (Revolut's investment account): it left the total */
	invested_untracked: number;
	/** the broker's move without the money paid in; null when a side has no broker */
	market: number | null;
	income: number;
	spend: number;
	days: { from: string; to: string };
	categories: { category_id: string; income: number; spend: number }[];
	merchants: { name: string; spend: number }[];
};

/** Latest broker snapshot (Trading 212); `connected` false when no broker is linked. */
export type Investments = {
	connected: boolean;
	has_data?: boolean;
	as_of?: string;
	currency?: string;
	total_value?: number;
	cash?: number;
	/** the current value of the positions, not what went in (that is return.cost) */
	invested_value?: number;
	unrealized_pl?: number;
	positions_count?: number;
	previous_total_value?: number | null;
	/** one point per stored snapshot, oldest first */
	series?: { as_of: string; total_value: number }[];
	events?: BrokerEvent[];
	positions?: Position[];
	/** Prinos: cost of the open positions, their value, realised gains from sales, dividends */
	return?: {
		cost: number;
		value: number;
		unrealized_pl: number;
		unrealized_pct: number | null;
		realized_pl: number;
		dividends: number;
		total_pl: number;
	};
};

/** One holding. `value` and `unrealized_pl` are in the wallet's currency, `price` in the instrument's. */
type Position = {
	ticker: string | null;
	name: string | null;
	quantity: number;
	price: number;
	price_currency: string | null;
	value: number;
	unrealized_pl: number;
	/** what the holding cost, in the wallet's currency */
	cost: number;
	currency: string | null;
};

/** A filled order or a paid dividend. `amount` is what the wallet did: a purchase is negative. */
type BrokerEvent = {
	kind: 'order' | 'dividend';
	occurred_at: string;
	ticker: string | null;
	instrument_name: string | null;
	quantity: number | null;
	price: number | null;
	price_currency: string | null;
	amount: number | null;
	currency: string | null;
	status: string | null;
};

export const investmentsApi = {
	snapshots: (granularity: 'all' | 'day' | 'week' | 'month') => raw<Snapshot[]>(`/api/snapshots${queryString({ granularity })}`),
	snapshotDiff: (a: string, b: string) => get<SnapshotDiff>(`/api/snapshots/diff${queryString({ a, b })}`),
	investments: () => get<Investments>('/api/investments'),
	brokerConnect: async (api_key: string, api_secret?: string) => {
		const out = await raw<{ connected: boolean }>('/api/broker/connect', { method: 'POST', body: JSON.stringify({ api_key, api_secret: api_secret || null }) });
		invalidate();
		return out;
	},
	brokerDisconnect: async () => {
		const out = await raw<{ connected: boolean }>('/api/broker/connect', { method: 'DELETE' });
		invalidate();
		return out;
	}
};
