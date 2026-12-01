<script lang="ts">
	// Transactions grouped by day with a daily sum; pending rows in their own block on top.
	import { api, type Category, type Transaction } from '$lib/api';
	import { categoryLabel, money, signed, dateDay, dateShort } from '$lib/format';
	import { toast } from '$lib/toast.svelte';
	import CategoryPicker from './CategoryPicker.svelte';

	import type { Snippet } from 'svelte';
	let { rows = [] as Transaction[], categories = [] as Category[], loading = false, groupByDay = true, hideCategory = false, hideDayTotals = false, isDocked = false, empty, ondeleted = (id: string) => {} }: {
		rows: Transaction[];
		categories: Category[];
		loading?: boolean;
		groupByDay?: boolean;
		/** the screen already names the category (detail, category filter): do not repeat it per row */
		hideCategory?: boolean;
		/** one merchant's rows: a day total would only repeat the row under it */
		hideDayTotals?: boolean;
		/** desktop Transakcije: a row opens in a pane after the list, which the page lays out as a
		 *  right-hand column (.with-pane), instead of the bottom sheet */
		isDocked?: boolean;
		empty?: Snippet;
		ondeleted?: (id: string) => void;
	} = $props();
	let editing = $state<Transaction | null>(null);
	// the row a pane was opened from gets focus back when the pane closes (Escape, a pick)
	let opener: HTMLElement | null = null;
	function open(event: MouseEvent, transaction: Transaction) {
		opener = event.currentTarget as HTMLElement;
		editing = transaction;
	}
	function close() {
		editing = null;
		if (isDocked) opener?.focus();
	}
	// after a save: the toast with "Poništi"; undo restores what the rows showed before
	type CategorySnapshot = Pick<Transaction, 'category_id' | 'category_source' | 'suggested_category_id'>;

	function saved(id: string, category_id: string, merchant_key: string | null) {
		const transaction = rows.find((row) => row.transaction_id === id);
		const who = transaction?.merchant_display ?? transaction?.counterparty_name ?? '';
		const before = new Map<string, CategorySnapshot>();
		for (const row of rows) {
			const hit = merchant_key ? row.merchant_key === merchant_key && !row.is_transfer && row.category_source !== 'override' : row.transaction_id === id;
			if (!hit) continue;
			before.set(row.transaction_id, { category_id: row.category_id, category_source: row.category_source, suggested_category_id: row.suggested_category_id });
			row.category_id = category_id;
			row.category_source = merchant_key ? 'manual' : 'override';
			row.suggested_category_id = null;
		}
		toast.show(merchant_key ? `Sve od ${who} → ${categoryLabel(category_id)}` : `${who} → ${categoryLabel(category_id)}`, async () => {
			if (merchant_key) await api.clearMerchantCategory(merchant_key);
			else await api.clearCategory(id);
			for (const row of rows) {
				const previous = before.get(row.transaction_id);
				if (previous) Object.assign(row, previous);
			}
		});
	}

	// day header: what the day spent, signed like every other amount (UX review 8, sitnice); refunds
	// and income each in their own words, never netted into the spending. A day of one row has none:
	// it would repeat it.
	type Total = { text: string; isIn: boolean };
	type Group = { key: string; label: string; rows: Transaction[]; totals: Total[]; pending: boolean };
	function dayTotals(list: Transaction[]): Total[] {
		if (hideDayTotals || list.length < 2) return [];
		const spend = list.reduce((sum, transaction) => sum + Math.max(0, transaction.spend_net), 0);
		const refunds = list.reduce((sum, transaction) => sum + Math.max(0, -transaction.spend_net), 0);
		const income = list.reduce((sum, transaction) => sum + transaction.income, 0);
		const totals: Total[] = [];
		if (spend >= 0.5) totals.push({ text: signed(-spend), isIn: false });
		if (refunds >= 0.5) totals.push({ text: `+${money(refunds)} povrat`, isIn: true });
		if (income >= 0.5) totals.push({ text: `+${money(income)} ušlo`, isIn: true });
		return totals;
	}
	const groups = $derived.by((): Group[] => {
		const pending = rows.filter((transaction) => transaction.status === 'pending');
		const booked = rows.filter((transaction) => transaction.status !== 'pending');
		const out: Group[] = [];
		if (pending.length) out.push({ key: 'pending', label: `Na čekanju (${pending.length})`, rows: pending, totals: dayTotals(pending), pending: true });
		if (!groupByDay) {
			if (booked.length) out.push({ key: 'all', label: '', rows: booked, totals: [], pending: false });
			return out;
		}
		const byDay = new Map<string, Transaction[]>();
		for (const transaction of booked) {
			const day = transaction.booking_date.slice(0, 10);
			if (!byDay.has(day)) byDay.set(day, []);
			byDay.get(day)!.push(transaction);
		}
		for (const [day, list] of byDay) out.push({ key: day, label: dateDay(day), rows: list, totals: dayTotals(list), pending: false });
		return out;
	});
</script>

<div aria-busy={loading}>
		{#each groups as group (group.key)}
			{#if group.label}
				<div class="day-head">
					<span>{group.label}{#if group.pending}{' · '}<span class="ink-2 regular">banka ih proknjiži za dan-dva</span>{/if}</span>
					<span class="num">{#each group.totals as total, i}{#if i > 0}{' · '}{/if}<span class:pos={total.isIn}>{total.text}</span>{/each}</span>
				</div>
			{/if}
			<div class="list">
				{#each group.rows as transaction (transaction.transaction_id)}
					<button class="item" class:selected={isDocked && editing?.transaction_id === transaction.transaction_id} onclick={(event) => open(event, transaction)} aria-describedby="txn-hint">
						<div class="grow">
							<div class="title">{transaction.merchant_display ?? transaction.counterparty_name ?? '—'}</div>
							<div class="sub">
								{#if !hideCategory}<span class:accent={transaction.category_id === 'other' && !transaction.is_transfer}>{categoryLabel(transaction.category_id)}</span>{:else if hideCategory && transaction.account_id !== 'manual' && transaction.status === 'pending'}<span>na čekanju</span>{/if}{#if transaction.suggested_category_id && transaction.category_id === 'other'}{' · '}prijedlog: {categoryLabel(transaction.suggested_category_id)}{/if}{#if transaction.is_refund}{' · '}povrat{/if}{#if transaction.is_one_off}{' · '}jednokratno{/if}{#if transaction.account_id === 'manual'}{' · '}ručni unos{:else if transaction.category_source === 'override' || transaction.category_source === 'manual'}{' · '}ručno{/if}
							</div>
						</div>
						<div class="amount" class:pos={transaction.amount > 0}>{transaction.amount > 0 ? "+" : ""}{money(transaction.amount, true)}</div>
					</button>
				{/each}
			</div>
		{/each}
		<span id="txn-hint" class="sr-only">Otvara odabir kategorije</span>
		{#if rows.length === 0 && !loading}
			<div class="empty">{#if empty}{@render empty()}{:else}Nema transakcija.{/if}</div>
	{/if}
</div>

{#if editing}
	<!-- a new row in the pane is a new picker: its switches and inputs belong to one transaction -->
	{#key editing.transaction_id}
		<CategoryPicker txn={editing} {categories} {isDocked} onclose={close} onsaved={saved} ondeleted={(id) => { editing = null; ondeleted(id); }} />
	{/key}
{:else if isDocked}
	<p class="pane-hint small ink-2">Odaberi transakciju: ovdje su njezini detalji i kategorije.</p>
{/if}

<style>
	/* the row shown in the pane; the tint reaches past the row's text on both sides */
	.selected {
		background: var(--surface-2);
		box-shadow: -8px 0 var(--surface-2), 8px 0 var(--surface-2);
	}
	.pane-hint {
		position: sticky;
		top: calc(var(--month-bar-h, 0px) + 8px);
		margin: 0;
		padding: 14px 0 0 24px;
		border-left: 1px solid var(--hair);
	}
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0 0 0 0);
		white-space: nowrap;
	}
</style>
