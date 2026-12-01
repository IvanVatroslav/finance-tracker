// Putovanja i projekti (what a trip cost) and Keks settlements (money back paired with its bill).

import { get, invalidate, post, remove } from './cache';
import { raw } from './http';
import type { Transaction } from './transactions';

export type TripEvent = {
	event_id: string;
	name: string;
	date_from: string;
	date_to: string;
	total: number;
	per_day: number | null;
	count: number;
	categories: { category_id: string; name: string | null; total: number }[];
	days: { day: string; total: number }[];
};
export type TripEventDetail = TripEvent & { transactions: (Transaction & { included: boolean; suggested: boolean })[] };
export type TripEventBody = { name: string; date_from: string; date_to: string };

/** Keks credits the app thinks paid back one bill; a yes nets them against it instead of Osobe. */
export type SettlementGroup = {
	bill: { transaction_id: string; booking_date: string; merchant_display: string | null; category_id: string; spend: number };
	credits: { transaction_id: string; booking_date: string; sender: string | null; note: string | null; amount: number }[];
	total: number;
};

export const eventsApi = {
	/** read fresh: a tick changes the total at once */
	events: () => raw<TripEvent[]>('/api/events'),
	event: (id: string) => raw<TripEventDetail>(`/api/events/${id}`),
	addEvent: (body: TripEventBody) => post<{ event_id: string }>('/api/events', body),
	updateEvent: async (id: string, body: TripEventBody) => {
		const out = await raw<{ event_id: string }>(`/api/events/${id}`, { method: 'PUT', body: JSON.stringify(body) });
		invalidate();
		return out;
	},
	deleteEvent: (id: string) => remove<{ event_id: string; deleted: boolean }>(`/api/events/${id}`),
	markEvent: async (id: string, transaction_id: string, included: boolean) => {
		const out = await raw<{ included: boolean }>(`/api/events/${id}/transactions/${transaction_id}`, {
			method: 'PUT',
			body: JSON.stringify({ included })
		});
		invalidate();
		return out;
	},
	settlements: () => get<SettlementGroup[]>('/api/settlements'),
	/** bill null = "not for a bill": the credits stay in Osobe and are not asked about again */
	settle: (bill_transaction_id: string | null, credit_ids: string[]) =>
		post<SettlementGroup[]>('/api/settlements', { bill_transaction_id, credit_ids })
};
