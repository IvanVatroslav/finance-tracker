<script lang="ts">
	// Balance on the accounts, one point per day over the analysed span. The y range hugs the
	// values; a tap (or the mouse) writes the day under the chart; the ends are the only labels.
	import type { BalanceSeries } from '$lib/api';
	import { money, dateShort } from '$lib/format';

	let { data, header = true }: { data: BalanceSeries; header?: boolean } = $props();
	const days = $derived(data.days);
	const HEIGHT = 150;
	const balances = $derived(days.map((day) => day.balance));
	const span = $derived(Math.max(1, Math.max(...balances) - Math.min(...balances)));
	const rangeLow = $derived(Math.min(...balances) - span * 0.1);
	const rangeHigh = $derived(Math.max(...balances) + span * 0.1);
	const y = (balance: number) => HEIGHT - 6 - ((balance - rangeLow) / (rangeHigh - rangeLow || 1)) * (HEIGHT - 12);
	const x = (i: number) => (days.length > 1 ? (i / (days.length - 1)) * 100 : 50);
	const path = $derived(days.map((day, i) => `${x(i)},${y(day.balance)}`).join(' '));
	const first = $derived(days[0]);
	const last = $derived(days.at(-1));
	let picked = $state<number | null>(null);
	let chartElement = $state<HTMLDivElement | null>(null);
	function at(event: PointerEvent) {
		if (!chartElement || !days.length) return;
		const bounds = chartElement.getBoundingClientRect();
		picked = Math.max(0, Math.min(days.length - 1, Math.round(((event.clientX - bounds.left) / bounds.width) * (days.length - 1))));
	}
	const lowest = $derived(days.length ? days.reduce((best, day) => (day.balance < best.balance ? day : best)) : null);
	const highest = $derived(days.length ? days.reduce((best, day) => (day.balance > best.balance ? day : best)) : null);
</script>

{#if days.length}
	{#if header}
	<div class="row head">
		<span class="num balance">{money(last?.balance)}</span>
		<span class="small ink-2">{dateShort(last?.date)}{#if first && last && first.date !== last.date}, {last.balance - first.balance >= 0 ? `${money(last.balance - first.balance)} više` : `${money(first.balance - last.balance)} manje`} nego {dateShort(first.date)}{/if}</span>
	</div>
	{/if}
	<div class="wrap" bind:this={chartElement} onpointerdown={at} onpointermove={(event) => event.buttons && at(event)} role="img" aria-label="Stanje na računima po danima">
		<svg viewBox="0 0 100 {HEIGHT}" preserveAspectRatio="none">
			<polyline points={path} vector-effect="non-scaling-stroke" />
		</svg>
		{#if picked !== null && days[picked]}
			<span class="mark" style="left:{x(picked)}%"></span>
			<span class="dot" style="left:{x(picked)}%;top:{y(days[picked].balance)}px"></span>
		{/if}
		<div class="labels"><span>{dateShort(first?.date)}</span><span>{dateShort(last?.date)}</span></div>
	</div>
	<div class="chart-note num">
		{#if picked !== null && days[picked]}
			{dateShort(days[picked].date)} · {money(days[picked].balance)}
		{:else if lowest && highest}
			najniže {money(lowest.balance)} ({dateShort(lowest.date)}) · najviše {money(highest.balance)} ({dateShort(highest.date)})
		{/if}
	</div>
{:else}
	<div class="empty">Stanje je poznato tek od 20. rujna 2026.; za ranija razdoblja nema podataka.</div>
{/if}

<style>
	.wrap {
		position: relative;
		margin-top: 6px;
		padding: 0 4px;
		touch-action: pan-y;
		cursor: crosshair;
	}
	svg {
		display: block;
		width: 100%;
		height: 150px;
		overflow: visible;
	}
	polyline {
		fill: none;
		stroke: var(--bar);
		stroke-width: 2;
		stroke-linejoin: round;
	}
	.mark {
		position: absolute;
		top: 0;
		height: 150px;
		border-left: 1px dashed var(--axis);
	}
	.dot {
		position: absolute;
		width: 10px;
		height: 10px;
		margin: -5px 0 0 -5px;
		border-radius: 50%;
		background: var(--bar);
		border: 2px solid var(--surface);
		box-sizing: border-box;
	}
	.labels {
		display: flex;
		justify-content: space-between;
		font-size: var(--fs-xs);
		color: var(--muted);
		margin-top: 4px;
	}
	.head {
		align-items: baseline;
		flex-wrap: wrap;
	}
	.balance {
		font-size: var(--fs-xl);
		font-weight: 600;
	}
</style>
