<script lang="ts">
	// Last N months as HTML columns: spending per month as the bar, income as a short tick at its own
	// height (owner, 2026-09-21: both in one block), the 3-month average of spend as a dashed accent
	// line, tap selects the month. On a phone the tap writes the numbers under the chart; the hover
	// tooltip is for a mouse. The scale is spending's alone (UX review 7, top 5): the block answers
	// "is this month's spending normal?", so income never sets the height; an income above the scale
	// is a tick at the top with a caret. One outlier month (a car) does not set the scale either: it
	// stops at 1.5x the second-largest bar, and a bar cut there carries its own figure.
	import type { Summary } from '$lib/api';
	import { money, monthShort } from '$lib/format';

	// avg is the selected month's 3-month average from the marts: the one reference every screen uses
	let { rows = [] as Summary[], selected = '', n = 6, onselect = (monthKey: string) => {}, income = true, avg = null as number | null }: { rows?: Summary[]; selected?: string; n?: number; onselect?: (monthKey: string) => void; income?: boolean; avg?: number | null } = $props();
	const CAP = 1.5;
	const data = $derived([...rows].sort((a, b) => a.month.localeCompare(b.month)).slice(-n));
	const max = $derived.by(() => {
		const heights = data.map((monthRow) => monthRow.outflow).sort((a, b) => b - a);
		const capped = heights.length > 1 ? Math.min(heights[0], heights[1] * CAP) : (heights[0] ?? 0);
		return Math.max(1, capped, avg ?? 0);
	});
	const height = (amount: number) => Math.min(100, Math.max(2, (amount / max) * 100));
	let hover = $state<number | null>(null);
</script>

<div class="cols-wrap">
	<div class="cols">
		{#each data as monthRow, i}
			{@const monthKey = monthRow.month.slice(0, 7)}
			{@const isSpendCut = monthRow.outflow > max}
			{@const isIncomeCut = (monthRow.income ?? 0) > max}
			<button
				class="col"
				class:active={monthKey === selected}
				class:dimmed={monthKey !== selected}
				aria-pressed={monthKey === selected}
				aria-label="{monthShort(monthRow.month).split(' ')[0]}: potrošnja {money(monthRow.outflow)}{income ? `, prihod ${money(monthRow.income)}` : ''}"
				onclick={() => onselect(monthKey)}
				onmouseenter={() => (hover = i)}
				onmouseleave={() => (hover = null)}
			>
				{#if isSpendCut}<span class="cut-value">{money(monthRow.outflow)}</span>{/if}
				<span class="seg single" class:cut={isSpendCut} style="height:{height(monthRow.outflow)}%"></span>
				{#if income && (monthRow.income ?? 0) > 0}
					<span class="income-tick" style={isIncomeCut ? 'top:0' : `bottom:${height(monthRow.income ?? 0)}%`}>{#if isIncomeCut}<span class="caret">▴</span>{/if}</span>
				{/if}
				<span class="lbl">{monthShort(monthRow.month).split(' ')[0]}</span>
			</button>
		{/each}
	</div>
	{#if avg}
		<div class="avg-line" style="bottom:calc(22px + {(avg / max) * 150}px)"></div>
	{/if}
	{#if hover !== null && data[hover]}
		<div class="tooltip" style="left:{((hover + 0.5) / data.length) * 100}%; top:{Math.max(28, 150 - (Math.min(max, data[hover].outflow) / max) * 150)}px">
			{monthShort(data[hover].month)} · potrošnja {money(data[hover].outflow)}{#if income}{' · '}prihod {money(data[hover].income)}{/if}
		</div>
	{/if}
</div>
{#if income || avg}
	<div class="legend">{#if income}<span><i class="swatch spend"></i>potrošnja</span><span><i class="swatch income"></i>prihod</span>{/if}{#if avg}<span><i class="swatch dashed"></i>prosjek zadnja 3 mj. {money(avg)}</span>{/if}</div>
{/if}

<style>
	.swatch.spend {
		background: var(--bar);
	}
	.swatch.income {
		background: none;
		border-top: 2px solid var(--pos);
		height: 0;
		width: 14px;
		vertical-align: 2px;
	}
	/* every month's spending is the solid bar; the selected month is named by its label */
	.col .seg.single {
		background: var(--bar);
	}
	/* income: a short line at its own height, drawn over the bar, never a second column */
	.income-tick {
		position: absolute;
		left: 18%;
		right: 18%;
		height: 0;
		border-top: 2px solid var(--pos);
		pointer-events: none;
	}
	.caret {
		position: absolute;
		left: 0;
		right: 0;
		top: 3px;
		text-align: center;
		font-size: 10px;
		line-height: 10px;
		color: var(--pos);
	}
	/* cut at the scale's edge: a ragged top instead of a flat one that looks like the true size */
	.seg.cut {
		mask-image: linear-gradient(to top, var(--ink) 80%, transparent);
	}
	.cut-value {
		position: absolute;
		top: 0;
		left: -8px;
		right: -8px;
		text-align: center;
		font-size: 10px;
		line-height: 14px;
		color: var(--ink-2);
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
</style>
