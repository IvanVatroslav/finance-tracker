<script lang="ts">
	import { api, type Category, type Transaction, type Summary, Latest } from '$lib/api';
	import MonthColumns from '$lib/components/MonthColumns.svelte';
	import { app } from '$lib/app.svelte';
	import { page } from '$app/state';
	import { month } from '$lib/month.svelte';
	import { categoryLabel, money, monthShort, monthLong, compare } from '$lib/format';
	import TransactionList from '$lib/components/TransactionList.svelte';
	import CategoryIcon from '$lib/components/CategoryIcon.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	const id = $derived(page.params.id as string);
	// a recap link opens its own month here without moving the other tabs (lib/month.svelte.ts)
	const urlMonth = page.url.searchParams.get('month');
	if (urlMonth && page.url.searchParams.get('visit') === '1') month.visit(urlMonth, page.url.pathname);
	let history = $state<{ month: string; total: number; total_regular?: number; txn_count: number; delta_vs_prev_month: number | null; avg_3m: number | null }[]>([]);
	let rows = $state<Transaction[]>([]);
	let categories = $state<Category[]>([]);
	let loading = $state(false);
	let error = $state('');
	const latest = new Latest();
	let retries = $state(0);

	$effect(() => {
		api.categories().then((loaded) => (categories = loaded)).catch((failure) => {
			categories = [];
			console.error('categories load failed; the category picker offers none', failure);
		});
	});
	$effect(() => {
		void retries;
		error = '';
		api.categoryHistory(id, 13).then((loaded) => (history = loaded)).catch((failure) => (error = failure.message));
	});
	$effect(() => {
		void [app.epoch, retries];
		const monthKey = month.key;
		const ticket = latest.next();
		loading = true;
		api.transactions({ month: monthKey, category: id, limit: 400 }).then((fetched) => latest.is(ticket) && (rows = fetched)).catch((failure) => {
			if (!latest.is(ticket)) return;
			rows = [];
			error = failure.message;
		}).finally(() => latest.is(ticket) && (loading = false));
	});
	const max = $derived(Math.max(1, ...history.map((monthEntry) => monthEntry.total)));
	// MonthColumns reads outflow; a category's total plays that role here
	const columns = $derived(history.map((monthEntry) => ({ month: monthEntry.month, outflow: monthEntry.total })) as unknown as Summary[]);
	const selectedMonth = $derived(history.find((monthEntry) => monthEntry.month.slice(0, 7) === month.key));
</script>

<main class="page">
	<header class="header row">
		<a href="/categories" class="btn quiet back" aria-label="Natrag" onclick={(event) => { if (window.history.length > 1) { event.preventDefault(); window.history.back(); } }}>‹</a>
		<h1 class="grow"><CategoryIcon id={id ?? ""} size={22} /> {categoryLabel(id)}</h1>
	</header>
	{#if error}
		<ErrorLine message={error} onretry={() => retries++} />
	{:else}
	<section class="section flush hero">
		<div class="value num">{money(selectedMonth?.total)}</div>
		<div class="sub">
			{monthLong(month.iso)}{#if selectedMonth?.delta_vs_prev_month != null && Math.abs(selectedMonth.delta_vs_prev_month) >= 1}, <span class:neg={selectedMonth.delta_vs_prev_month > 0} class:pos={selectedMonth.delta_vs_prev_month < 0}>{compare(selectedMonth.delta_vs_prev_month, 'prošli mjesec')}</span>{/if}
			{#if id === 'other'}<div class="xs muted other-hint">Transakcije koje još nemaju kategoriju. Tapni redak da je odabereš.</div>{/if}
		</div>
	</section>

	{/if}

	<!-- the same six columns as on Pregled; the full year folds away below -->
	<section class="section">
		<div class="section-head"><h2>Zadnjih 6 mjeseci</h2></div>
		<MonthColumns rows={columns} selected={month.key} n={6} income={false} avg={selectedMonth?.avg_3m ?? null} onselect={(monthKey) => month.set(monthKey)} />
	</section>
	{#if history.length > 6}
		<details class="section history">
			<summary class="small ink-2">Svih {history.length} mjeseci</summary>
			<div class="bars">
				{#each [...history].reverse() as monthEntry}
					<button class="bar-row" onclick={() => month.set(monthEntry.month.slice(0, 7))} aria-pressed={monthEntry.month.slice(0, 7) === month.key}>
						<span class="name" style="font-weight:{monthEntry.month.slice(0, 7) === month.key ? 600 : 400}">{monthShort(monthEntry.month)}</span>
						<span class="bar-track"><span class="bar-fill" style="width:{(monthEntry.total / max) * 100}%;background:{monthEntry.month.slice(0, 7) === month.key ? 'var(--bar)' : 'var(--bar-2)'}"></span></span>
						<span class="amount">{money(monthEntry.total)}</span>
					</button>
				{/each}
			</div>
		</details>
	{/if}

	<section class="section">
		<div class="section-head"><h2>Transakcije</h2></div>
		{#if !error}<TransactionList {rows} {categories} {loading} hideCategory={true} />{/if}
	</section>
</main>

<style>
	.other-hint {
		margin-top: 4px;
	}
	.history {
		padding-top: 0;
	}
	.history summary {
		min-height: 44px;
		display: flex;
		align-items: center;
		cursor: pointer;
	}
</style>
