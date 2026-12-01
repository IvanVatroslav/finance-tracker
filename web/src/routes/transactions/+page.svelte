<script lang="ts">
	// Transactions of the selected month. One row of filters: everything, needs a look, one
	// category (picked in a sheet, amounts live there), and, when reached from a merchant, that
	// merchant for this month or for all time. The list carries the numbers; nothing is repeated.
	import { api, type Category, type Transaction, type MonthCategory, Latest } from '$lib/api';
	import { app } from '$lib/app.svelte';
	import { month } from '$lib/month.svelte';
	import { categoryLabel, money, monthLong, transactionCount, dateShort } from '$lib/format';
	import { page } from '$app/state';
	import { tick } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import { replaceState } from '$app/navigation';
	import TransactionList from '$lib/components/TransactionList.svelte';
	import AddTransaction from '$lib/components/AddTransaction.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';
	import Sheet from '$lib/components/Sheet.svelte';

	let rows = $state<Transaction[]>([]);
	let categories = $state<Category[]>([]);
	let monthCategories = $state<MonthCategory[]>([]);
	let query = $state(page.url.searchParams.get('q') ?? '');
	let category = $state(page.url.searchParams.get('category') ?? '');
	let merchant = $state(page.url.searchParams.get('merchant') ?? '');
	let allTime = $state(page.url.searchParams.get('all') === '1');
	let uncategorized = $state(page.url.searchParams.get('uncategorized') === '1');
	// one day (from Neobično "skupi dani"): filtered here, the month's rows are already cached
	let day = $state(page.url.searchParams.get('day') ?? '');
	let picking = $state(false);
	// ?add=1 is the icon's long-press shortcut "Dodaj trošak" (manifest shortcuts)
	let adding = $state(page.url.searchParams.get('add') === '1');
	let loading = $state(false);
	let error = $state('');
	const latest = new Latest();
	// desktop (the app.css breakpoint): a tapped row opens in a pane beside the list, not a sheet (owner, 2026-09-24)
	const isWide = new MediaQuery('min-width: 1024px');
	let debounce: ReturnType<typeof setTimeout>;

	const urlMonth = page.url.searchParams.get('month');
	// a recap link shows its month here without moving the other tabs (lib/month.svelte.ts)
	if (urlMonth && page.url.searchParams.get('visit') === '1') month.visit(urlMonth, page.url.pathname);
	else if (urlMonth) month.set(urlMonth);
	// a day link always means that day's month, whatever the strip had (UX review 4, top 2)
	const urlDay = page.url.searchParams.get('day');
	if (urlDay) month.set(urlDay.slice(0, 7));

	$effect(() => {
		api.categories().then((loaded) => (categories = loaded)).catch((failure) => {
			categories = [];
			console.error('categories load failed; the category picker offers none', failure);
		});
	});
	$effect(() => {
		const monthKey = month.key;
		api.monthCategories(monthKey).then((loaded) => (monthCategories = loaded)).catch((failure) => {
			monthCategories = [];
			console.error(`month categories load failed for ${monthKey}; the filter chips show no counts`, failure);
		});
	});

	async function load() {
		const ticket = latest.next();
		loading = true;
		error = '';
		try {
			const fetched = await api.transactions({
				month: merchant && allTime ? undefined : month.key,
				category: category || undefined,
				merchant: merchant || undefined,
				q: query || undefined,
				uncategorized,
				limit: 400
			});
			if (!latest.is(ticket)) return;
			rows = day ? fetched.filter((transaction) => transaction.booking_date.slice(0, 10) === day) : fetched;
		} catch (failure) {
			if (!latest.is(ticket)) return;
			// the previous month's rows must never stand under the new month's label
			rows = [];
			error = (failure as Error).message;
		} finally {
			if (latest.is(ticket)) loading = false;
		}
	}
	$effect(() => {
		void [month.key, category, merchant, uncategorized, allTime, day, app.epoch];
		clearTimeout(debounce);
		debounce = setTimeout(load, query ? 250 : 0);
		void query;
	});
	// derived: replaceState sets a new page.state each time, the effect must not re-run on that
	const isSheetOpen = $derived(!!page.state.sheet);
	$effect(() => {
		const params = new URLSearchParams();
		if (category) params.set('category', category);
		if (merchant) params.set('merchant', merchant);
		if (merchant && allTime) params.set('all', '1');
		if (uncategorized) params.set('uncategorized', '1');
		if (day) params.set('day', day);
		if (query) params.set('q', query);
		params.set('month', month.key);
		if (month.visiting) params.set('visit', '1');
		// an open sheet owns the current history entry; the address follows once it has closed
		if (isSheetOpen) return;
		// after a tick: on the first render the router does not exist yet and a write breaks it
		tick().then(() => {
			if (page.state.sheet) return;
			try {
				replaceState(`/transactions?${params}`, {});
			} catch (failure) {
				// dev only: SvelteKit refuses until the router has started; the next filter change writes the URL
				if (!(failure instanceof Error && failure.message.includes('before router is initialized'))) throw failure;
			}
		});
	});

	const uncategorizedCount = $derived(
		monthCategories.find((monthCategory) => monthCategory.category_id === 'other')?.txn_count ?? 0
	);
	const sheetCategories = $derived(
		[...monthCategories]
			.filter((monthCategory) => monthCategory.total > 0 || monthCategory.income_total > 0)
			.sort((a, b) => b.total - a.total)
	);
	const filtered = $derived(!!(category || merchant || query || uncategorized || day));
	const shownSpend = $derived(rows.reduce((total, transaction) => total + transaction.spend_net, 0));
	const merchantName = $derived(rows[0]?.merchant_display ?? merchant);
	const monthSummary = $derived(app.summary?.find((summaryRow) => summaryRow.month.slice(0, 7) === month.key));

	function pickCategory(id: string) {
		category = id;
		uncategorized = false;
		picking = false;
	}
	function clearAll() {
		category = '';
		uncategorized = false;
		merchant = '';
		allTime = false;
		day = '';
	}
</script>

<main class="page wide">
	<header class="header row">
		<h1 class="grow">Transakcije</h1>
		<button class="btn quiet" onclick={() => (adding = true)} aria-label="Novi unos" title="Ručni unos (gotovina i slično)">+ Dodaj</button>
	</header>

	<input class="input" type="search" placeholder="Traži trgovca ili opis" bind:value={query} aria-label="Pretraga" />

	<!-- active filters sit right after "Sve" so they are on screen (UX review 3, top 4) -->
	<div class="chips filters">
		<button class="chip" class:active={!filtered} onclick={clearAll}>Sve</button>
		{#if category}
			<button class="chip active" onclick={() => (category = '')} aria-label="Makni filtar kategorije">{categoryLabel(category)} ×</button>
		{/if}
		{#if day}
			<button class="chip active" onclick={() => (day = '')} aria-label="Makni filtar dana">{dateShort(day)} ×</button>
		{/if}
		{#if merchant}
			<button class="chip active" onclick={() => { merchant = ''; allTime = false; }} aria-label="Makni filtar trgovca">{merchantName} ×</button>
			<!-- names what a tap does, not the state it is in (UX review 6) -->
			<button class="chip" onclick={() => (allTime = !allTime)}>{allTime ? 'pokaži samo ovaj mjesec' : 'pokaži sva razdoblja'}</button>
		{/if}
		<!-- the chip stays (a filter people know), quiet when there is nothing to look at -->
		<button class="chip" class:attention={uncategorizedCount > 0} class:active={uncategorized} onclick={() => { uncategorized = !uncategorized; category = ''; }}>
			Treba pogledati {#if uncategorizedCount}<span class="count">{uncategorizedCount}</span>{/if}
		</button>
		{#if !category && !merchant}
			<button class="chip" onclick={() => (picking = true)}>Kategorija ▾</button>
		{/if}
	</div>

	<!-- one line of fixed height whatever the filter: the list never moves (UX review 3, top 1 and 4) -->
	<div class="meta num ellipsis summary">
		{#if filtered}
			{#if rows.length}{transactionCount(rows.length)} · {money(shownSpend)}{/if}
		{:else if monthSummary}
			{transactionCount(monthSummary.txn_count)} · {money(monthSummary.outflow)} potrošeno · {money(monthSummary.income)} prihodi
		{/if}
	</div>
	{#if error}
		<ErrorLine message={error} onretry={load} />
	{:else}
		<!-- on a desktop the list's pane is the grid's right column (app.css) -->
		<div class="with-pane">
			<TransactionList {rows} {categories} {loading} hideCategory={!!category || !!merchant} hideDayTotals={!!merchant} isDocked={isWide.current} ondeleted={(id) => (rows = rows.filter((row) => row.transaction_id !== id))}>
				{#snippet empty()}
					{#if uncategorized}
						Sve je razvrstano za {monthLong(month.iso)}.
					{:else if merchant && !allTime}
						Nema {merchantName} u {monthLong(month.iso)}. <button class="link" onclick={() => (allTime = true)}>Pokaži sva razdoblja</button>
					{:else if query}
						Ništa za "{query}".
					{:else if day}
						Nema transakcija {dateShort(day)}
					{:else}
						Nema transakcija za {monthLong(month.iso)}.
					{/if}
				{/snippet}
			</TransactionList>
		</div>
	{/if}
</main>

{#if adding}
	<AddTransaction {categories} onclose={() => (adding = false)} onadded={(added) => { rows = [added, ...rows].sort((a, b) => b.booking_date.localeCompare(a.booking_date)); app.refresh(); }} />
{/if}

{#if picking}
	<Sheet label="Filtriraj po kategoriji" onclose={() => (picking = false)}>
		<div class="small ink-2 month-label">{monthLong(month.iso)}</div>
		<div class="list">
			{#each sheetCategories as sheetCategory}
				<button class="item" onclick={() => pickCategory(sheetCategory.category_id)}>
					<div class="grow"><div class="title">{categoryLabel(sheetCategory.category_id)}</div><div class="sub">{transactionCount(sheetCategory.txn_count)}</div></div>
					<div class="amount">{money(sheetCategory.total)}</div>
				</button>
			{/each}
			{#if sheetCategories.length === 0}<div class="empty">Nema potrošnje u ovom mjesecu.</div>{/if}
		</div>
	</Sheet>
{/if}


<style>
	.link {
		border: 0;
		background: none;
		color: var(--accent);
		font: inherit;
		text-decoration: underline;
		cursor: pointer;
		min-height: 44px;
		padding: 0 4px;
	}
	.filters {
		margin-top: 8px;
	}
	.summary {
		margin-top: 2px;
		height: 1.45em;
	}
	.month-label {
		margin-bottom: 8px;
	}
</style>
