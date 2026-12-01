<script lang="ts">
	// Unusual months per category and unusually large transactions. A large transaction is often a
	// wrong category, so its row opens the same category sheet as the transaction list.
	// Pretplate lives here at the bottom (2026-09-25): what the Pretplate category costs a year, the
	// other recurring charges (Naknade, režije) and the ended plans. It lights no badge.
	import { api, type Anomaly, type Category, type Recurring, type Subscriptions, type Transaction } from '$lib/api';
	import { app, badgeSignals } from '$lib/app.svelte';
	import { toast } from '$lib/toast.svelte';
	import { money, dateShort, dateDay, dateFull, monthLong, categoryLabel, signedPercent, plural } from '$lib/format';
	import { tick } from 'svelte';
	import { page } from '$app/state';
	import CategoryPicker from "$lib/components/CategoryPicker.svelte";
	import { month } from "$lib/month.svelte";
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	let all = $state<Anomaly[] | null>(null);
	let categories = $state<Category[]>([]);
	let editing = $state<Transaction | null>(null);
	let error = $state('');
	// "U redu": a looked-at signal leaves the screen; the folded list at the bottom brings it back
	let showDone = $state(false);
	let retries = $state(0);
	$effect(() => {
		void retries;
		error = '';
		api.anomalies().then((anomalies) => (all = anomalies)).catch((failure) => (error = failure.message));
		api.categories().then((loadedCategories) => (categories = loadedCategories)).catch((failure) => {
			categories = [];
			console.error('categories load failed; the category picker offers none', failure);
		});
	});
	const rows = $derived(all === null ? null : all.filter((anomaly) => !anomaly.dismissed));
	const done = $derived((all ?? []).filter((anomaly) => anomaly.dismissed));
	// the badge on Više follows every "U redu" and "Poništi" here, for the running month only
	$effect(() => {
		if (all) app.openSignals = badgeSignals(all);
	});
	const label = (anomaly: Anomaly) => (anomaly.kind === 'big_day' ? dateDay(anomaly.booking_date as string) : anomaly.kind === 'category' ? `${categoryLabel(anomaly.category_id)} · ${monthLong(anomaly.month)}` : (anomaly.merchant_display ?? '—'));
	async function resolve(anomaly: Anomaly, dismissed = true) {
		if (!all) return;
		const before = all;
		all = all.map((existing) => (existing.kind === anomaly.kind && existing.ref === anomaly.ref ? { ...existing, dismissed } : existing));
		try {
			await api.dismissAnomaly(anomaly.kind, anomaly.ref, dismissed);
		} catch (failure) {
			all = before;
			error = (failure as Error).message;
			return;
		}
		if (!dismissed) return;
		toast.show(`U redu: ${label(anomaly)}`, () => resolve(anomaly, false));
	}
	const largeTransactions = $derived((rows ?? []).filter((anomaly) => anomaly.kind === 'transaction'));
	// "obično do 75 € · Restorani i kafići" six times in six rows: say it once per category and month
	type Group = { key: string; month: string; category_id: string; reference: number; rows: Anomaly[] };
	const groups = $derived.by((): Group[] => {
		const grouped: Group[] = [];
		for (const anomaly of largeTransactions) {
			const key = `${anomaly.month}|${anomaly.category_id}`;
			let group = grouped.find((candidate) => candidate.key === key);
			if (!group) grouped.push((group = { key, month: anomaly.month, category_id: anomaly.category_id, reference: anomaly.reference_amount, rows: [] }));
			group.rows.push(anomaly);
		}
		for (const group of grouped) group.rows.sort((a, b) => (b.booking_date ?? '').localeCompare(a.booking_date ?? ''));
		return grouped;
	});
	const categorySignals = $derived((rows ?? []).filter((anomaly) => anomaly.kind === 'category'));
	// the four signals the app computes from the live rows (owner likes this screen, 2026-09-21)
	const prices = $derived((rows ?? []).filter((anomaly) => anomaly.kind === 'price_change'));
	const fresh = $derived((rows ?? []).filter((anomaly) => anomaly.kind === 'new_merchant'));
	const days = $derived((rows ?? []).filter((anomaly): anomaly is Anomaly & { booking_date: string } => anomaly.kind === 'big_day'));
	const duplicates = $derived((rows ?? []).filter((anomaly) => anomaly.kind === 'duplicate'));

	async function open(anomaly: Anomaly) {
		if (!anomaly.transaction_id) return;
		try {
			const list = await api.transactions({ month: anomaly.month.slice(0, 7), merchant: anomaly.merchant_key ?? undefined, limit: 400 });
			editing = list.find((transaction) => transaction.transaction_id === anomaly.transaction_id) ?? null;
			if (!editing) error = 'Transakcija više nije u tom mjesecu.';
		} catch (failure) {
			error = (failure as Error).message;
		}
	}
	const recategorize = (id: string, category_id: string) => {
		if (all) all = all.map((existing) => (existing.transaction_id === id ? { ...existing, category_id } : existing));
	};
	// the same toast as the transaction list: a category picked here also says it stuck
	function saved(id: string, category_id: string, merchant_key: string | null) {
		const row = all?.find((existing) => existing.transaction_id === id);
		const previous = row?.category_id ?? 'other';
		const who = row?.merchant_display ?? '';
		recategorize(id, category_id);
		editing = null;
		toast.show(merchant_key ? `Sve od ${who} → ${categoryLabel(category_id)}` : `${who} → ${categoryLabel(category_id)}`, async () => {
			if (merchant_key) await api.clearMerchantCategory(merchant_key);
			else await api.clearCategory(id);
			recategorize(id, previous);
		});
	}

	let subscriptions = $state<Subscriptions | null>(null);
	let subscriptionsError = $state('');
	$effect(() => {
		void [app.epoch, retries];
		subscriptionsError = '';
		api.subscriptions().then((loaded) => (subscriptions = loaded)).catch((failure) => (subscriptionsError = failure.message));
	});
	// the server leaves the plans out of the recurring charges, so each charge shows once; the
	// fixed-cost figure counts only what came every month of the window, "3 of 4" is a maybe
	const sure = $derived((subscriptions?.recurring ?? []).filter((row) => row.months_present >= 4));
	const maybe = $derived((subscriptions?.recurring ?? []).filter((row) => row.months_present < 4));
	const sumExpected = (rows: Recurring[]) => rows.reduce((total, row) => total + row.expected_amount, 0);
	const merchantHref = (key: string, day: string) => `/transactions?merchant=${encodeURIComponent(key)}&month=${day.slice(0, 7)}&visit=1`;
	const isOverdue = (row: Recurring) => (Date.now() - new Date(row.last_seen).getTime()) / 86400000 > 35 && row.months_present >= 4;

	// a link to #pretplate lands on the section: it only exists once its figures arrive, after the
	// router gave up on the hash, and the signals above it must be in place first
	let isHashPending = page.url.hash === '#pretplate';
	$effect(() => {
		if (!isHashPending || !subscriptions || (rows === null && !error)) return;
		isHashPending = false;
		tick().then(() => document.getElementById('pretplate')?.scrollIntoView({ block: 'start' }));
	});
</script>

<main class="page">
	<header class="header row"><a href="/more" class="btn quiet back" aria-label="Natrag">‹</a><h1 class="grow">Neobično</h1></header>
	{#if error}<ErrorLine message={error} onretry={all === null ? () => retries++ : undefined} />{/if}

	{#if rows !== null}
		{#if duplicates.length}
			<section class="section flush">
				<div class="section-head"><h2>Možda dvaput naplaćeno</h2></div>
				<div class="list">
					{#each duplicates as anomaly (anomaly.transaction_id)}
						<div class="signal"><button class="item" onclick={() => open(anomaly)}>
							<div class="grow"><div class="title">{anomaly.merchant_display ?? '—'}</div><div class="sub">isti iznos {dateShort(anomaly.other_date)} i {dateShort(anomaly.booking_date)}</div></div>
							<div class="amount">{money(anomaly.amount, true)}</div>
						</button><button class="btn quiet done" onclick={() => resolve(anomaly)} aria-label="U redu: {anomaly.merchant_display ?? ''}">U redu</button></div>
					{/each}
				</div>
			</section>
		{/if}
		{#if prices.length}
			<section class="section" class:flush={!duplicates.length}>
				<div class="section-head"><h2>Pretplate i naknade s novom cijenom</h2></div>
				<div class="list">
					{#each prices as anomaly (anomaly.transaction_id)}
						<div class="signal"><button class="item" onclick={() => open(anomaly)}>
							<div class="grow"><div class="title">{anomaly.merchant_display ?? '—'}</div><div class="sub">bilo {money(anomaly.reference_amount, true)} · {dateShort(anomaly.booking_date)}</div></div>
							<div class="amount" class:neg={anomaly.amount > anomaly.reference_amount} class:pos={anomaly.amount < anomaly.reference_amount}>{money(anomaly.amount, true)}<span class="delta block regular muted">{signedPercent(anomaly.reference_amount ? (anomaly.amount - anomaly.reference_amount) / anomaly.reference_amount : null)}</span></div>
						</button><button class="btn quiet done" onclick={() => resolve(anomaly)} aria-label="U redu: {anomaly.merchant_display ?? ''}">U redu</button></div>
					{/each}
				</div>
			</section>
		{/if}
		{#if days.length}
			<section class="section" class:flush={!duplicates.length && !prices.length}>
				<div class="section-head"><h2>Neobično skupi dani</h2></div>
				<div class="list">
					{#each days as anomaly (anomaly.booking_date)}
						<div class="signal"><a class="item" href="/transactions?month={anomaly.month.slice(0, 7)}&day={anomaly.booking_date}&visit=1">
							<div class="grow"><div class="title">{dateDay(anomaly.booking_date)}</div><div class="sub">obično {money(anomaly.reference_amount)} na dan</div></div>
							<div class="amount">{money(anomaly.amount)}</div>
						</a><button class="btn quiet done" onclick={() => resolve(anomaly)} aria-label="U redu: {dateDay(anomaly.booking_date)}">U redu</button></div>
					{/each}
				</div>
			</section>
		{/if}
		{#if fresh.length}
			<section class="section" class:flush={!duplicates.length && !prices.length && !days.length}>
				<div class="section-head"><h2>Novi trgovci s većim iznosom</h2></div>
				<div class="list">
					{#each fresh as anomaly (anomaly.transaction_id)}
						<div class="signal"><button class="item" onclick={() => open(anomaly)}>
							<div class="grow"><div class="title">{anomaly.merchant_display ?? '—'}</div><div class="sub">{categoryLabel(anomaly.category_id)} · prvi put {dateShort(anomaly.booking_date)}</div></div>
							<div class="amount">{money(anomaly.amount, true)}</div>
						</button><button class="btn quiet done" onclick={() => resolve(anomaly)} aria-label="U redu: {anomaly.merchant_display ?? ''}">U redu</button></div>
					{/each}
				</div>
			</section>
		{/if}
	{/if}

	<!-- a failed load shows no headings of its own: the error stands in for the whole screen -->
	{#if rows !== null || !error}
	<section class="section" class:flush={!rows || (!duplicates.length && !prices.length && !days.length && !fresh.length)}>
		<div class="section-head"><h2>Kategorije iznad prosjeka</h2></div>
		{#if rows !== null}
			<div class="list">
				{#each categorySignals as anomaly (anomaly.ref)}
					<div class="signal"><a class="item" href="/categories/{anomaly.category_id}" onclick={() => month.set(anomaly.month.slice(0, 7))}>
						<div class="grow">
							<div class="title">{categoryLabel(anomaly.category_id)}</div>
							<div class="sub wrap2">{monthLong(anomaly.month)} · obično {money(anomaly.reference_amount)} mjesečno · {signedPercent(anomaly.pct_over)} iznad 3-mjesečnog prosjeka</div>
						</div>
						<div class="amount">{money(anomaly.amount)}</div>
					</a><button class="btn quiet done" onclick={() => resolve(anomaly)} aria-label="U redu: {categoryLabel(anomaly.category_id)}">U redu</button></div>
				{/each}
				{#if categorySignals.length === 0}<div class="empty">Nijedna kategorija iznad prosjeka.</div>{/if}
			</div>
		{/if}
	</section>

	{#if groups.length > 0}
	<section class="section">
		<div class="section-head"><h2>Neobično velike transakcije</h2></div>
		<div class="list">
			{#each groups as group (group.key)}
				<div class="day-head"><span>{monthLong(group.month)} · {categoryLabel(group.category_id)}</span><span class="ink-2 regular">obično do {money(group.reference)}</span></div>
				{#each group.rows as anomaly (anomaly.transaction_id)}
					<div class="signal"><button class="item" onclick={() => open(anomaly)} aria-describedby="anomaly-hint">
						<div class="grow">
							<div class="title">{anomaly.merchant_display ?? '—'}</div>
							<div class="sub">{dateShort(anomaly.booking_date)}</div>
						</div>
						<div class="amount">{money(anomaly.amount, true)}</div>
					</button><button class="btn quiet done" onclick={() => resolve(anomaly)} aria-label="U redu: {anomaly.merchant_display ?? ''}">U redu</button></div>
				{/each}
			{/each}
			<span id="anomaly-hint" class="sr-only">Otvara odabir kategorije</span>
		</div>
	</section>
	{/if}
	{/if}

	{#if done.length}
		<section class="section">
			<button class="btn quiet show-done" onclick={() => (showDone = !showDone)} aria-expanded={showDone}>U redu ({done.length}) {showDone ? '▴' : '▾'}</button>
			{#if showDone}
				<div class="list">
					{#each done as anomaly (anomaly.kind + anomaly.ref)}
						<div class="signal">
							<div class="item resolved">
								<div class="grow"><div class="title">{label(anomaly)}</div><div class="sub">{anomaly.kind === 'category' ? 'iznad prosjeka' : anomaly.kind === 'big_day' ? 'skup dan' : dateShort(anomaly.booking_date)}</div></div>
								<div class="amount">{money(anomaly.amount)}</div>
							</div>
							<button class="btn quiet" onclick={() => resolve(anomaly, false)}>Vrati</button>
						</div>
					{/each}
				</div>
			{/if}
		</section>
	{/if}

	{#if rows !== null || !error}
	<section class="section" id="pretplate">
		<div class="section-head"><h2>Pretplate</h2>{#if subscriptions}<span class="small num ink-2">{money(subscriptions.per_year)} godišnje</span>{/if}</div>
		{#if subscriptionsError}
			<ErrorLine message={subscriptionsError} onretry={() => retries++} />
		{:else if subscriptions}
			<div class="small ink-2 lead">{money(subscriptions.per_month)} mjesečno · {plural(subscriptions.active.length, 'aktivna', 'aktivne', 'aktivnih')}, po sadašnjim cijenama</div>
			{#if subscriptions.active.length}
				<div class="list">
					{#each subscriptions.active as subscription (subscription.name)}
						<a class="item" href={merchantHref(subscription.merchant_key, subscription.last_charge)}>
							<div class="grow">
								<div class="title">{subscription.name}</div>
								<div class="sub">{money(subscription.price, true)}/{subscription.cadence === 'yearly' ? 'god.' : 'mj.'} · iduća {dateShort(subscription.next_charge)}</div>
								{#if subscription.paid_last_12m > 0}<div class="sub">zadnjih 12 mj.: {money(subscription.paid_last_12m)}</div>{/if}
							</div>
							<div class="amount">{money(subscription.per_year)}<span class="xs ink-2 block">godišnje</span></div>
						</a>
					{/each}
				</div>
			{:else}
				<p class="ink-2">Nema aktivnih pretplata. Pretplata je svaki trgovac u kategoriji Pretplate; kategoriju mijenjaš na transakciji.</p>
			{/if}

			{#if subscriptions.recurring.length}
				<div class="day-head"><h3>Ponavljajući troškovi</h3><span class="num">{#if sure.length}{money(sumExpected(sure))}/mj sigurnih{/if}{#if sure.length && maybe.length}{' · '}{/if}{#if maybe.length}{money(sumExpected(maybe))} možda{/if}</span></div>
				<div class="list">
					{#each [...sure, ...maybe] as row (row.merchant_key)}
						<a class="item" href={merchantHref(row.merchant_key, row.last_seen)}>
							<div class="grow">
								<div class="title">{row.merchant_display}</div>
								<div class="sub wrap2">{#if row.missing_last_month}<span class="neg">izostalo prošli mjesec</span>{' · '}{/if}{#if row.months_present < 4}možda ponavljajuće, {row.months_present} od 4 mj.{:else}svaki mjesec{/if} · {categoryLabel(row.category_id)} · {isOverdue(row) ? 'očekivano ovih dana' : `zadnje ${dateShort(row.last_seen)}`}</div>
							</div>
							<div class="amount">{money(row.expected_amount)}</div>
						</a>
					{/each}
				</div>
			{/if}

			{#if subscriptions.ended.length}
				<details class="fold">
					<summary class="section-head"><h3>Prestale ({subscriptions.ended.length})</h3></summary>
					<div class="list">
						{#each subscriptions.ended as subscription (subscription.name)}
							<a class="item" href={merchantHref(subscription.merchant_key, subscription.last_charge)}>
								<div class="grow">
									<div class="title">{subscription.name}</div>
									<div class="sub">zadnja naplata {dateFull(subscription.last_charge)}</div>
								</div>
								<div class="amount">{money(subscription.paid_total)}<span class="xs ink-2 block">ukupno</span></div>
							</a>
						{/each}
					</div>
				</details>
			{/if}
		{/if}
	</section>
	{/if}
</main>

{#if editing}
	<CategoryPicker txn={editing} {categories} onclose={() => (editing = null)} onsaved={saved} ondeleted={() => (editing = null)} />
{/if}

<style>
	.signal {
		display: flex;
		align-items: center;
		gap: 4px;
	}
	.signal .item {
		flex: 1;
		min-width: 0;
	}
	.signal .done {
		flex: 0 0 auto;
		min-width: 44px;
		padding: 0 6px;
		font-size: var(--fs-xs);
		color: var(--muted);
	}
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0 0 0 0);
		white-space: nowrap;
	}
	.show-done {
		padding-left: 0;
	}
	.resolved {
		opacity: 0.7;
	}
	/* Pretplate's own sub-heads read like the day heads of the list above, not like a section */
	h3 {
		font-size: var(--fs-sm);
		font-weight: 500;
		color: var(--ink-2);
		letter-spacing: 0;
	}
	.lead {
		margin-bottom: 4px;
	}
	summary {
		min-height: 44px;
		align-items: center;
		margin-bottom: 0;
	}
</style>
