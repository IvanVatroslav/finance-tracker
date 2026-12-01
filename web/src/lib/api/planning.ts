// Savings goals and subscriptions.

import { get, invalidate, post, remove } from './cache';
import { raw } from './http';
import { paths } from './paths';
import type { Recurring } from './transactions';

/** A savings goal: `saved` counts from the net worth on the day it was set. `on_track` null = unknown (grey, not red). */
export type Goal = {
	goal_id: string;
	name: string;
	target_amount: number;
	deadline: string;
	created_at: string;
	baseline: number;
	saved: number | null;
	remaining: number | null;
	progress: number | null;
	needed_per_month: number | null;
	on_track: boolean | null;
	done: boolean;
	overdue: boolean;
};
/** Goals with what they are measured against: bank + broker now, and income minus spending over the last 3 full months. */
export type Goals = { net_worth: { total: number | null; bank: number | null; broker: number | null }; pace: number | null; goals: Goal[] };
type GoalInput = { name: string; target_amount: number; deadline: string };

type Subscription = {
	merchant_key: string;
	name: string;
	cadence: 'monthly' | 'yearly';
	/** a month: the median of the last 3 charged months; a year: the last charge */
	price: number;
	per_year: number;
	paid_last_12m: number;
	paid_total: number;
	charges: number;
	first_charge: string;
	last_charge: string;
	next_charge?: string;
};
/** `recurring`: the recurring charges that are no plan, active or ended (fees, utilities) */
export type Subscriptions = { per_year: number; per_month: number; active: Subscription[]; ended: Subscription[]; recurring: Recurring[] };

export const planningApi = {
	subscriptions: () => get<Subscriptions>('/api/subscriptions'),
	goals: () => get<Goals>(paths.goals),
	addGoal: (goal: GoalInput) => post<Goals>(paths.goals, goal),
	updateGoal: async (id: string, goal: GoalInput) => {
		const out = await raw<Goals>(`${paths.goals}/${id}`, { method: 'PUT', body: JSON.stringify(goal) });
		invalidate();
		return out;
	},
	deleteGoal: (id: string) => remove<Goals>(`${paths.goals}/${id}`)
};
