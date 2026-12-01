// Typed client for the FastAPI backend: one `api` object assembled from the domain modules.

import { accountApi } from './account';
import { invalidate } from './cache';
import { eventsApi } from './events';
import { investmentsApi } from './investments';
import { monthsApi } from './months';
import { planningApi } from './planning';
import { recapsApi } from './recaps';
import { sessionApi } from './session';
import { transactionsApi } from './transactions';

export type { Account, Bank, UserSettings } from './account';
export { holdReads } from './cache';
export { forgetStored, storedRecaps } from './device';
export type { SettlementGroup, TripEvent, TripEventBody, TripEventDetail } from './events';
export { ApiError } from './http';
export type { Investments, Snapshot, SnapshotDiff } from './investments';
export { Latest } from './latest';
export type { Analysis, BalanceSeries, Granularity, GroupBy, MonthCategory, MonthMerchant, Pace, Summary } from './months';
export type { Goal, Goals, Subscriptions } from './planning';
export type { AskResult, Recap, WeeklyVerdict, YearStory } from './recaps';
export type { Anomaly, Category, Recurring, Transaction } from './transactions';

export const api = {
	...sessionApi,
	...monthsApi,
	...transactionsApi,
	...planningApi,
	...eventsApi,
	...investmentsApi,
	...accountApi,
	...recapsApi,
	invalidate
};
