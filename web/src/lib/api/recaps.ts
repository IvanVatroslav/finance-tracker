// What the model writes or answers: monthly recaps, Godišnji pregled, the weekly verdict, and Pitaj.

import { get, post } from './cache';
import { persistRecaps } from './device';
import { raw } from './http';
import { paths } from './paths';
import type { Transaction } from './transactions';

export type Recap = { month: string; markdown: string; model: string; prompt_version: string; created_at: string };

/** Pregled's "Prošli tjedan": the rule's verdict on the week that ended, with the model's one sentence. */
export type WeeklyVerdict = { week_start: string; week_end: string; verdict: 'chill' | 'usual' | 'over'; sentence: string; spend: number; baseline: number; created_at: string };

/** Godišnji pregled: fixed cards from the data, each with the model's sentence. */
export type YearStory = {
	year: number;
	cards: { key: string; title: string; figure: string; rows: [string, string][]; text: string }[];
	prompt_version: string;
	created_at: string;
};

/** "Pitaj": the query the model picked (checked by the app) and its result; plan null = "ne znam". */
type AskPlan = {
	query: 'spend' | 'compare' | 'top' | 'largest';
	date_from: string;
	date_to: string;
	category_id: string | null;
	merchant_key: string | null;
	compare_from: string | null;
	compare_to: string | null;
	group_by: 'category' | 'merchant' | null;
	limit: number;
	/** the category or merchant name the answer is about; null = all spending */
	subject: string | null;
};
type AskAnswer =
	| { kind: 'spend'; total: number; count: number; transactions: Transaction[] }
	| { kind: 'compare'; total: number; compare_total: number; delta: number }
	| { kind: 'top'; total: number; rows: { key: string; label: string; total: number; count: number }[] }
	| { kind: 'largest'; total: number; transactions: Transaction[] };
export type AskResult = { plan: AskPlan | null; answer: AskAnswer | null };

export const recapsApi = {
	/** Not cached: every question is its own model call. */
	ask: (question: string) => raw<AskResult>('/api/ask', { method: 'POST', body: JSON.stringify({ question }) }),
	verdict: () => get<WeeklyVerdict | null>(paths.verdict),
	years: () => raw<{ year: number; written: boolean }[]>('/api/years'),
	/** read fresh: the story appears a minute after writeYearStory */
	yearStory: (year: number) => raw<{ story: YearStory | null }>(`/api/years/${year}`),
	writeYearStory: (year: number) => raw<{ execution: string }>(`/api/years/${year}/story`, { method: 'POST' }),
	recaps: async (fresh = false) => {
		const recaps = await (fresh ? raw<Recap[]>('/api/recaps') : get<Recap[]>('/api/recaps'));
		persistRecaps(recaps);
		return recaps;
	},
	recapRegenerate: (month: string) => post<{ execution: string; month: string }>(`/api/recaps/${month}/regenerate`)
};
