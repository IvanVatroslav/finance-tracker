<script lang="ts">
	// Stopa štednje: the share of income left over, one column per month for the last 12, above
	// the line when something stayed, below when more went out than came in. A tap names the
	// month's numbers under the chart. The running month is drawn pale: it is not over yet.
	import type { Summary } from '$lib/api';
	import { money, percent, monthShort, monthLong, currentMonthKey } from '$lib/format';

	let { rows = [] as Summary[], n = 12 } = $props();
	const data = $derived([...rows].sort((a, b) => a.month.localeCompare(b.month)).slice(-n));
	const up = $derived(Math.max(0.05, ...data.map((monthRow) => monthRow.savings_rate ?? 0)));
	const down = $derived(Math.max(0, ...data.map((monthRow) => -(monthRow.savings_rate ?? 0))));
	// the zero line sits where the numbers need it: a single bad month gets a sliver, not half
	const top = $derived(Math.max(0.6, Math.min(0.9, up / (up + down || 1))) * 100);
	const running = currentMonthKey();
	// every column says its own number, so a bar cut at the edge still tells the truth; "83 %" with
	// the Croatian space, a narrow one so twelve columns still fit a phone
	const short = (rate: number | null) => (rate === null ? '' : `${Math.round(rate * 100)} %`.replace('-', '−'));
	let picked = $state<string | null>(null);
	const selected = $derived(
		data.find((monthRow) => monthRow.month.slice(0, 7) === picked) ?? [...data].reverse().find((monthRow) => monthRow.month.slice(0, 7) !== running) ?? null
	);
</script>

<div class="cols-wrap">
	<div class="cols diverging">
		{#each data as monthRow}
			{@const monthKey = monthRow.month.slice(0, 7)}
			{@const rate = monthRow.savings_rate ?? 0}
			<button
				class="col"
				class:active={selected?.month === monthRow.month}
				class:pale={monthKey === running}
				aria-pressed={selected?.month === monthRow.month}
				aria-label="{monthShort(monthRow.month)}: stopa štednje {percent(monthRow.savings_rate)}"
				onclick={() => (picked = monthKey)}
			>
				<span class="val" class:neg={rate < 0}>{short(monthRow.savings_rate)}</span>
				<span class="half" style="height:{top}%">{#if rate > 0}<span class="seg net-pos" style="height:{Math.max(2, (rate / up) * 100)}%"></span>{/if}</span>
				<span class="half bottom" style="height:{100 - top}%">{#if rate < 0}<span class="seg net-neg" class:cut={(-rate * top) / up / (100 - top) > 1} style="height:{Math.min(100, Math.max(2, ((-rate * top) / up / (100 - top)) * 100))}%"></span>{/if}</span>
				<span class="lbl">{monthShort(monthRow.month).split(' ')[0]}</span>
			</button>
		{/each}
	</div>
</div>
{#if selected}
	<div class="small ink-2 detail">
		{monthLong(selected.month)}{selected.month.slice(0, 7) === running ? ', do danas' : ''}: prihodi {money(selected.income)}, potrošnja {money(selected.outflow)},
		{selected.net >= 0 ? 'ostaje' : 'nedostaje'} {money(Math.abs(selected.net))}{#if selected.savings_rate !== null}{' '}({percent(selected.savings_rate)}){/if}.
	</div>
{/if}

<style>
	.col.pale {
		opacity: 0.45;
	}
	.detail {
		margin-top: 6px;
	}
	.val {
		display: block;
		text-align: center;
		font-size: 10px;
		line-height: 14px;
		color: var(--muted);
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.val.neg {
		color: var(--neg);
	}
	/* cut at the edge: a ragged end instead of a flat one that looks like the true size */
	.seg.cut {
		mask-image: linear-gradient(to bottom, var(--ink) 80%, transparent);
	}
</style>
