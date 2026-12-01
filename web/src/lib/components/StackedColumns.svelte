<script lang="ts">
	// Analysis chart. mode "spend": one column per period stacked by the top groups (validated
	// categorical order), rest folded into "Ostalo". mode "income": single green columns.
	// mode "net": what is left, as a running line over the span (daily net columns showed
	// nothing but payday). A tap writes the period's numbers under the chart; the hover tooltip
	// is for a mouse only.
	import type { Analysis } from '$lib/api';
	import { money, periodLabel, categoryLabel } from '$lib/format';

	let { data, mode = 'spend' as 'spend' | 'income' | 'net', onperiod = (period: string) => {} }: {
		data: Analysis;
		mode?: 'spend' | 'income' | 'net';
		onperiod?: (period: string) => void;
	} = $props();

	const labelFor = (key: string) => {
		if (key === '__other__') return 'Ostale kategorije';
		const group = data.groups.find((entry) => entry.key === key);
		if (data.group_by === 'category') return categoryLabel(key);
		return group?.label ?? key;
	};
	const series = $derived([...data.top_keys, ...(data.periods.some((entry) => entry.key === '__other__') ? ['__other__'] : [])]);
	const color = (i: number, key: string) => (key === '__other__' ? 'var(--series-other)' : `var(--series-${(i % 8) + 1})`);

	const totals = $derived(new Map(data.period_totals.map((periodTotal) => [periodTotal.period, periodTotal])));
	const periods = $derived([...new Set([...data.periods.map((entry) => entry.period), ...data.period_totals.map((periodTotal) => periodTotal.period)])].sort());
	const byPeriod = $derived(
		periods.map((period) => {
			const totalsByKey = new Map(data.periods.filter((entry) => entry.period === period).map((entry) => [entry.key, entry.total]));
			const periodTotal = totals.get(period);
			const spend = periodTotal?.spend ?? [...totalsByKey.values()].reduce((sum, amount) => sum + amount, 0);
			const income = periodTotal?.income ?? 0;
			return { period, totalsByKey, spend, income, net: income - spend };
		})
	);
	const max = $derived(Math.max(1, ...byPeriod.map((column) => (mode === 'spend' ? column.spend : column.income))));
	// net: running total, drawn as a line; zero is a dashed axis
	const HEIGHT = 150;
	const cumulative = $derived.by(() => {
		let runningNet = 0;
		return byPeriod.map((column) => (runningNet += column.net));
	});
	const lineMax = $derived(Math.max(1, ...cumulative.map((total) => Math.abs(total))));
	// zero sits at the bottom when nothing dips below it (UX review 3, top 7)
	const lineMin = $derived(Math.min(0, ...cumulative));
	const zeroY = $derived(lineMin < 0 ? HEIGHT / 2 : HEIGHT - 4);
	const yOf = (total: number) => (lineMin < 0 ? zeroY - (total / lineMax) * (HEIGHT / 2 - 4) : zeroY - (total / lineMax) * (HEIGHT - 8));
	const points = $derived(cumulative.map((total, i) => `${((i + 0.5) / cumulative.length) * 100},${yOf(total)}`).join(' '));
	let hover = $state<number | null>(null);
	let picked = $state<number | null>(null);
	$effect(() => {
		void mode;
		void data;
		picked = null;
	});
	// day view: label the 1st, 5th, 10th... instead of every n-th column ("1.." was unreadable)
	const every = $derived(periods.length > 14 ? Math.ceil(periods.length / 7) : 1);
	const showLabel = (period: string, i: number) => {
		if (data.granularity === 'day') {
			const day = Number(period.slice(8, 10));
			return day === 1 || day % 5 === 0;
		}
		return i % every === 0;
	};
	const note = $derived.by(() => {
		if (picked === null || !byPeriod[picked]) return ''; // the hero already says the total
		const column = byPeriod[picked];
		const head = periodLabel(column.period, data.granularity);
		if (mode === 'net') return `${head} · ostaje do tada ${money(cumulative[picked])} · taj dan ${money(column.net)}`;
		return `${head} · potrošnja ${money(column.spend)} · prihod ${money(column.income)}`;
	});
	function tap(i: number, period: string) {
		picked = picked === i ? null : i;
		onperiod(period);
	}
</script>

<div class="cols-wrap">
	{#if mode === 'net'}
		<svg class="line" viewBox="0 0 100 {HEIGHT}" preserveAspectRatio="none" aria-label="Ostaje, kumulativno">
			<line x1="0" x2="100" y1={zeroY} y2={zeroY} class="zero" vector-effect="non-scaling-stroke" />
			<polyline {points} vector-effect="non-scaling-stroke" />
		</svg>
		<div class="cols taps" style="gap:{periods.length > 20 ? 2 : 6}px">
			{#each byPeriod as column, i}
				<button class="col" class:active={picked === i} aria-label="{periodLabel(column.period, data.granularity)}: ostaje {money(cumulative[i])}" onclick={() => tap(i, column.period)} onmouseenter={() => (hover = i)} onmouseleave={() => (hover = null)}>
					<span class="lbl">{showLabel(column.period, i) ? periodLabel(column.period, data.granularity) : ''}</span>
				</button>
			{/each}
		</div>
	{:else}
		<div class="cols" style="gap:{periods.length > 20 ? 2 : 6}px">
			{#each byPeriod as column, i}
				{@const total = mode === 'spend' ? column.spend : column.income}
				<button class="col" class:active={picked === i} aria-label="{periodLabel(column.period, data.granularity)}: {money(total)}" onclick={() => tap(i, column.period)} onmouseenter={() => (hover = i)} onmouseleave={() => (hover = null)}>
					{#if mode === 'spend'}
						{#each [...series].reverse() as key}
							{@const amount = column.totalsByKey.get(key) ?? 0}
							{#if amount > 0}
								<span class="seg" style="height:{(amount / max) * 100}%; background:{color(series.indexOf(key), key)}"></span>
							{/if}
						{/each}
					{:else}
						<span class="seg income" style="height:{(column.income / max) * 100}%"></span>
					{/if}
					<span class="lbl">{showLabel(column.period, i) ? periodLabel(column.period, data.granularity) : ''}</span>
				</button>
			{/each}
		</div>
	{/if}
	{#if hover !== null && byPeriod[hover]}
		{@const column = byPeriod[hover]}
		<div class="tooltip" style="left:{((hover + 0.5) / byPeriod.length) * 100}%; top:{mode === 'net' ? yOf(cumulative[hover]) : HEIGHT - ((mode === 'spend' ? column.spend : column.income) / max) * HEIGHT}px; white-space:normal; min-width:170px; text-align:left">
			<div><b>{periodLabel(column.period, data.granularity)}</b></div>
			{#if mode === 'net'}
				<div>ostaje do tada {money(cumulative[hover])} · taj dan {money(column.net)}</div>
			{:else}
				<div>potrošnja {money(column.spend)} · prihod {money(column.income)}</div>
			{/if}
			{#if mode === 'spend'}
				{#each series.filter((key) => (column.totalsByKey.get(key) ?? 0) > 0).slice(0, 6) as key}
					<div>{labelFor(key)}: {money(column.totalsByKey.get(key))}</div>
				{/each}
			{/if}
		</div>
	{/if}
</div>
<div class="chart-note num" aria-live="polite">{note}</div>
{#if mode === 'spend'}
	<div class="legend">
		{#each series as key, i}
			<span><i class="swatch" style="background:{color(i, key)}"></i>{labelFor(key)}</span>
		{/each}
	</div>
{/if}

<style>
	.line {
		display: block;
		width: 100%;
		height: 150px;
		overflow: visible;
	}
	.line polyline {
		fill: none;
		stroke: var(--bar);
		stroke-width: 2;
		stroke-linejoin: round;
	}
	.line .zero {
		stroke: var(--axis);
		stroke-width: 1;
		stroke-dasharray: 4 4;
	}
	/* tap targets under the line: same columns, no bars */
	.cols.taps {
		position: absolute;
		inset: 0 0 22px 0;
		height: auto;
	}
	.cols.taps .col {
		background: none;
	}
	.cols.taps .col.active {
		background: var(--surface-2);
		border-radius: 3px;
	}
</style>
