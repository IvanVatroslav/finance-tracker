<script lang="ts">
	// The broker's latest snapshot (Trading 212), read-only: value, what it did in 30 days,
	// the return (cost, value, realised, dividends) and the biggest positions. No month strip.
	import { api, type Investments } from '$lib/api';
	import BalanceSeries from '$lib/components/BalanceSeries.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';
	import { money, signed, signedPercent, stamp, dateShort, number, instrumentPrice } from '$lib/format';

	let data = $state<Investments | null>(null);
	let error = $state('');
	let retries = $state(0);
	$effect(() => {
		void retries;
		error = '';
		api.investments().then((loaded) => (data = loaded)).catch((failure) => (error = failure.message));
	});
	const change = $derived(data?.total_value != null && data?.previous_total_value != null ? data.total_value - data.previous_total_value : null);
	// the same line as "Stanje" in Analiza: one point per snapshot instead of per day
	const series = $derived(
		(data?.series?.length ?? 0) > 1
			? {
					current: data?.total_value ?? null,
					as_of: data?.as_of ?? null,
					days: (data?.series ?? []).map((snapshot) => ({ date: snapshot.as_of.slice(0, 10), balance: snapshot.total_value }))
				}
			: null
	);
	const eventLabel = (kind: string, amount: number | null) =>
		kind === 'dividend' ? 'dividenda' : (amount ?? 0) > 0 ? 'prodano' : 'kupljeno';
</script>

<main class="page">
	<header class="header row"><a href="/more" class="btn quiet back" aria-label="Natrag">‹</a><h1 class="grow">Ulaganja</h1></header>
	{#if error}<ErrorLine message={error} onretry={data === null ? () => retries++ : undefined} />{/if}

	{#if data && !data.connected}
		<section class="section flush state">
			<p>Broker još nije povezan. Kad povežeš Trading 212, ovdje stoji vrijednost portfelja, promjena u 30 dana i najveće pozicije.</p>
			<a class="btn primary" href="/settings">Poveži u Postavkama</a>
		</section>
	{:else if data && !data.has_data}
		<section class="section flush state">
			<p>Povezano. Prvi podaci stižu za minutu; osvježi ekran.</p>
		</section>
	{:else if data}
		<section class="section flush hero">
			<div class="value num">{money(data.total_value)}</div>
			<div class="sub">
				{#if data.currency && data.currency !== 'EUR'}{data.currency} · podaci od{:else}Podaci od{/if} {stamp(data.as_of)}
				{#if change !== null}, <span class:pos={change > 0} class:neg={change < 0}>{signed(change)} u 30 dana</span>{/if}
			</div>
		</section>

		{#if series}
			<section class="section">
				<div class="section-head"><h2>Vrijednost</h2></div>
				<BalanceSeries data={series} header={false} />
			</section>
		{/if}

		{#if data.return}
			{@const portfolioReturn = data.return}
			<!-- "Uloženo" is what the open positions cost; it used to show their current value -->
			<section class="section">
				<div class="section-head"><h2>Prinos</h2></div>
				<div class="list">
					<div class="item plain"><div class="grow"><div class="title">Uloženo</div><div class="sub">trošak otvorenih pozicija</div></div><div class="amount">{money(portfolioReturn.cost)}</div></div>
					<div class="item plain"><div class="grow"><div class="title">Nerealizirano</div><div class="sub">dok ne prodaš</div></div><div class="amount" class:pos={portfolioReturn.unrealized_pl > 0} class:neg={portfolioReturn.unrealized_pl < 0}>{signed(portfolioReturn.unrealized_pl)}{#if portfolioReturn.unrealized_pct !== null}{' '}({signedPercent(portfolioReturn.unrealized_pct)}){/if}</div></div>
					<div class="item plain"><div class="grow"><div class="title">Realizirano</div><div class="sub">zarada ili gubitak od prodaja</div></div><div class="amount" class:pos={portfolioReturn.realized_pl > 0} class:neg={portfolioReturn.realized_pl < 0}>{signed(portfolioReturn.realized_pl)}</div></div>
					<div class="item plain"><div class="grow"><div class="title">Dividende</div></div><div class="amount" class:pos={portfolioReturn.dividends > 0}>{signed(portfolioReturn.dividends)}</div></div>
					<div class="item total plain"><div class="grow"><div class="title">Ukupno</div><div class="sub wrap2">nerealizirano + realizirano + dividende</div></div><div class="amount" class:pos={portfolioReturn.total_pl > 0} class:neg={portfolioReturn.total_pl < 0}>{signed(portfolioReturn.total_pl)}</div></div>
					{#if (data.cash ?? 0) > 0}<div class="item plain"><div class="grow"><div class="title">Gotovina na brokeru</div></div><div class="amount">{money(data.cash)}</div></div>{/if}
				</div>
			</section>
		{/if}

		{#if data.events?.length}
			<section class="section">
				<div class="section-head"><h2>Nalozi i dividende</h2></div>
				<div class="list">
					{#each data.events as brokerEvent}
						<div class="item plain">
							<div class="grow">
								<div class="title">{brokerEvent.instrument_name ?? brokerEvent.ticker ?? '—'}</div>
								<div class="sub">
									{dateShort(brokerEvent.occurred_at)} · {eventLabel(brokerEvent.kind, brokerEvent.amount)}{#if brokerEvent.kind === 'order' && brokerEvent.quantity}, {number(Math.abs(brokerEvent.quantity))} kom{/if}
								</div>
							</div>
							<div class="amount" class:pos={(brokerEvent.amount ?? 0) > 0}>{signed(brokerEvent.amount ?? 0)}</div>
						</div>
					{/each}
				</div>
			</section>
		{/if}

		{#if data.positions?.length}
			<section class="section">
				<div class="section-head"><h2>Pozicije</h2><span class="small ink-2">{data.positions_count}</span></div>
				<div class="list">
					{#each data.positions as position}
						<div class="item plain">
							<div class="grow">
								<div class="title full-name">{position.name ?? position.ticker ?? '—'}</div>
								<div class="sub">{number(position.quantity)} kom × {instrumentPrice(position.price, position.price_currency)}</div>
							</div>
							<div class="amount">{money(position.value)}<span class="delta block" class:pos={position.unrealized_pl > 0} class:neg={position.unrealized_pl < 0}>{signed(position.unrealized_pl)}{#if position.cost}{' '}({signedPercent(position.unrealized_pl / position.cost)}){/if}</span></div>
						</div>
					{/each}
				</div>
			</section>
		{/if}
	{/if}
</main>

<style>
	.item.total .title {
		font-weight: 600;
	}
	.state {
		padding-top: 24px;
	}
	.title.full-name {
		white-space: normal;
	}
</style>
