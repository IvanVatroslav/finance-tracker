// The user's bank accounts, settings, data export and erasure, sync.

import { get, invalidate, post } from './cache';
import { raw } from './http';
import { paths } from './paths';

export type Account = {
	account_id: string;
	bank_id: string;
	provider: string;
	iban_masked: string | null;
	currency: string | null;
	product: string | null;
	holder_name: string | null;
	consent_valid_until: string | null;
	consent_status: string;
	last_synced_at: string | null;
	/** the last pull from the bank failed at this time; a later successful pull clears it */
	last_sync_error_at: string | null;
	/** why: consent | bank_unavailable | rate_limited | invalid_request | app_access | unexpected */
	last_sync_error_reason: string | null;
	/** the user's own name for the account */
	nickname: string | null;
	/** hidden: not listed and not counted in the balance; its transactions still count */
	hidden: boolean;
};

/** A bank the app can connect (GET /api/banks); bank_id is what Account.bank_id carries */
export type Bank = { bank_id: string; name: string };

/** When the monthly recap lands: the 1st, the first working day (no weekends, no Croatian holidays), or a day of the month. */
export type UserSettings = { recap_rule: 'first' | 'first_workday' | 'day'; recap_day: number; recap_hour: number };

export const accountApi = {
	settings: () => get<UserSettings>(paths.settings),
	exportMe: () => '/api/me/export',
	eraseMe: (confirm_email: string) => raw<{ execution: string }>('/api/me', { method: 'DELETE', body: JSON.stringify({ confirm_email }) }),
	setSettings: async (settings: UserSettings) => {
		const out = await raw<UserSettings>(paths.settings, { method: 'PUT', body: JSON.stringify(settings) });
		invalidate();
		return out;
	},
	setAccount: async (account_id: string, nickname: string | null, hidden: boolean) => {
		const out = await raw<Account[]>(`/api/accounts/${encodeURIComponent(account_id)}`, {
			method: 'PUT',
			body: JSON.stringify({ nickname, hidden })
		});
		invalidate();
		return out;
	},
	accounts: (fresh = false) => (fresh ? raw<Account[]>(paths.accounts) : get<Account[]>(paths.accounts)),
	sync: () => post<{ execution: string }>('/api/sync'),
	banks: () => get<Bank[]>('/api/banks'),
	consentStart: (bankId: string) => raw<{ url: string }>(`/api/consent/start?bank=${encodeURIComponent(bankId)}`)
};
