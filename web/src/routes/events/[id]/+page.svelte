<script lang="ts">
	// One trip or project: the total, by category, and every payment the days offer with a tick.
	// An untick takes it out; a payment from before (a flight) is added from its own sheet.
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { api, type TripEventDetail } from '$lib/api';
	import { tap } from '$lib/haptics';
	import { categoryLabel, money, dateShort, dateFull } from '$lib/format';
	import EventSheet from '$lib/components/EventSheet.svelte';
	import CategoryIcon from '$lib/components/CategoryIcon.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	const id = $derived(page.params.id ?? '');
	let data = $state<TripEventDetail | null>(null);
	let error = $state('');
	let editing = $state(false);
	let busy = $state<string | null>(null);

	const load = () => api.event(id).then((loaded) => (data = loaded)).catch((failure) => (error = failure.message));
	$effect(() => {
		void id;
		load();
	});

	async function toggle(transaction_id: string, included: boolean) {
		tap();
		busy = transaction_id;
		error = '';
		// the tick and the total change at once; the reload only refreshes categories and days
		const row = data?.transactions.find((transaction) => transaction.transaction_id === transaction_id);
		if (data && row) {
			row.included = included;
			data.total = Math.round((data.total + (included ? 1 : -1) * row.spend_net) * 100) / 100;
			data.count += included ? 1 : -1;
		}
		try {
			await api.markEvent(id, transaction_id, included);
			await load();
		} catch (failure) {
			error = (failure as Error).message;
		} finally {
			busy = null;
		}
	}
	const rows = $derived(data ? [...data.transactions].sort((a, b) => b.booking_date.localeCompare(a.booking_date)) : []);
</script>

<main class="page">
	<header class="header row">
		<a href="/events" class="btn quiet back" aria-label="Natrag">‹</a>
		<h1 class="grow ellipsis">{data?.name ?? ''}</h1>
		{#if data}<button class="btn quiet" onclick={() => (editing = true)}>Uredi</button>{/if}
	</header>
	{#if error}<ErrorLine message={error} onretry={data === null ? () => { error = ''; load(); } : undefined} />{/if}

	{#if data}
		<section class="section flush">
			<div class="small ink-2">{dateShort(data.date_from)} – {dateFull(data.date_to)}</div>
			<div class="big num">{money(data.total)}</div>
			<div class="small ink-2">{data.count} plaćanja{#if data.per_day !== null}{' · '}{money(data.per_day)} po danu{/if}</div>
		</section>

		{#if data.categories.length}
			<section class="section">
				<div class="section-head"><h2>Po kategorijama</h2></div>
				<div class="list">
					{#each data.categories as category (category.category_id)}
						<div class="item plain">
							<div class="grow"><div class="title"><CategoryIcon id={category.category_id} /> {categoryLabel(category.category_id)}</div></div>
							<div class="amount">{money(category.total)}</div>
						</div>
					{/each}
				</div>
			</section>
		{/if}

		<section class="section">
			<div class="section-head"><h2>Plaćanja</h2><span class="small ink-2">odznači što ne pripada</span></div>
			{#if rows.length}
				<div class="list">
					{#each rows as transaction (transaction.transaction_id)}
						<label class="item" class:off={!transaction.included}>
							<input type="checkbox" checked={transaction.included} disabled={busy === transaction.transaction_id} onchange={() => toggle(transaction.transaction_id, !transaction.included)} aria-label="Pripada: {transaction.merchant_display ?? transaction.counterparty_name ?? ''}" />
							<div class="grow">
								<div class="title">{transaction.merchant_display ?? transaction.counterparty_name ?? '—'}</div>
								<div class="sub">{dateShort(transaction.booking_date)} · {categoryLabel(transaction.category_id)}{#if !transaction.suggested && transaction.included}{' · '}dodano{/if}</div>
							</div>
							<div class="amount" class:pos={transaction.amount > 0}>{transaction.amount > 0 ? '+' : ''}{money(transaction.amount, true)}</div>
						</label>
					{/each}
				</div>
			{:else}
				<p class="ink-2">U tim danima nema plaćanja.</p>
			{/if}
		</section>
	{/if}
</main>

{#if editing && data}
	<EventSheet event={data} onclose={() => (editing = false)} onsaved={(saved) => { if (saved) { editing = false; load(); } else goto('/events', { replaceState: true }); }} />
{/if}

<style>
	.off .grow,
	.off .amount {
		opacity: 0.45;
	}
	input[type='checkbox'] {
		width: 20px;
		height: 20px;
		accent-color: var(--accent);
		margin: 0 10px 0 0;
		flex: 0 0 auto;
	}
</style>
