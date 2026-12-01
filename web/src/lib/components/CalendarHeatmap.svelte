<script lang="ts">
	// One calendar month, Monday first, every day shaded by its gross spend (the darker, the more);
	// tap opens that day's transactions. Reads the day totals the analysis already returns. A refund
	// never lowers a day (UX review 7, top 3): the day shows what was spent and a "+" when money came back.
	import { money, dateShort, localIsoDate } from '$lib/format';
	import { goto } from '$app/navigation';

	type DayTotal = { period: string; spend: number; refunds: number };
	let { days = [] as DayTotal[], month = '' }: {
		/** spend is net of refunds, as the analysis returns it */
		days: DayTotal[];
		/** YYYY-MM */
		month: string;
	} = $props();
	const WEEKDAY_NAMES = ['pon', 'uto', 'sri', 'čet', 'pet', 'sub', 'ned'];
	const byDay = $derived(new Map(days.map((dayTotal) => [dayTotal.period, dayTotal])));
	const gross = (dayTotal: DayTotal) => dayTotal.spend + dayTotal.refunds;
	const max = $derived(Math.max(1, ...days.map(gross)));
	const cells = $derived.by(() => {
		if (!month) return [];
		const [year, monthNumber] = month.split('-').map(Number);
		const first = new Date(year, monthNumber - 1, 1);
		const count = new Date(year, monthNumber, 0).getDate();
		const lead = (first.getDay() + 6) % 7;
		const out: { iso: string | null; day: number; spend: number; refunds: number }[] = [];
		for (let i = 0; i < lead; i++) out.push({ iso: null, day: 0, spend: 0, refunds: 0 });
		for (let day = 1; day <= count; day++) {
			const iso = `${month}-${String(day).padStart(2, '0')}`;
			const dayTotal = byDay.get(iso);
			out.push({ iso, day, spend: dayTotal ? gross(dayTotal) : 0, refunds: dayTotal?.refunds ?? 0 });
		}
		return out;
	});
	const cellLabel = (cell: { iso: string | null; spend: number; refunds: number }) =>
		`${dateShort(cell.iso)}, ${money(cell.spend)}${cell.refunds > 0 ? `, povrat ${money(cell.refunds)}` : ''}`;
	const today = localIsoDate();
	// five shades, never a full-strength cell for a few euros: the scale is the month's biggest day
	const level = (amount: number) => (amount <= 0 ? 0 : Math.min(5, Math.ceil((amount / max) * 5)));
</script>

<div class="heat" role="grid" aria-label="Potrošnja po danu">
	{#each WEEKDAY_NAMES as weekday}<div class="dow">{weekday}</div>{/each}
	{#each cells as cell}
		{#if cell.iso}
			<button class="cell l{level(cell.spend)}" class:future={cell.iso > today} class:today={cell.iso === today} disabled={cell.iso > today} onclick={() => goto(`/transactions?day=${cell.iso}&month=${(cell.iso as string).slice(0, 7)}&visit=1`)} title={cellLabel(cell)} aria-label={cellLabel(cell)}>
				<span class="d">{cell.day}</span>
				{#if cell.spend > 0}<span class="v">{Math.round(cell.spend)}</span>{/if}
				{#if cell.refunds > 0}<span class="refund" aria-hidden="true">+</span>{/if}
			</button>
		{:else}
			<div></div>
		{/if}
	{/each}
</div>
<div class="xs muted footnote">Brojka je potrošnja tog dana u eurima; + znači da je taj dan stigao povrat.</div>

<style>
	.heat {
		display: grid;
		grid-template-columns: repeat(7, minmax(0, 1fr));
		gap: 4px;
	}
	.dow {
		font-size: var(--fs-xs);
		color: var(--muted);
		text-align: center;
		padding-bottom: 2px;
	}
	.cell {
		position: relative;
		aspect-ratio: 1;
		min-height: 40px;
		border: 0;
		border-radius: 6px;
		background: var(--surface-2);
		color: var(--ink);
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: 1px;
		padding: 0;
		font: inherit;
		cursor: pointer;
	}
	.cell .d {
		font-size: var(--fs-xs);
		color: var(--ink-2);
		line-height: 1;
	}
	.cell .v {
		font-size: var(--fs-xs);
		font-weight: 600;
		font-variant-numeric: tabular-nums;
		line-height: 1;
	}
	.cell .refund {
		position: absolute;
		top: 2px;
		right: 4px;
		font-size: var(--fs-xs);
		font-weight: 600;
		line-height: 1;
		color: var(--pos);
	}
	.cell.l1 { background: color-mix(in srgb, var(--bar) 26%, var(--surface-2)); }
	.cell.l2 { background: color-mix(in srgb, var(--bar) 34%, var(--surface-2)); }
	.cell.l3 { background: color-mix(in srgb, var(--bar) 52%, var(--surface-2)); }
	.cell.l4 { background: color-mix(in srgb, var(--bar) 72%, var(--surface-2)); color: var(--accent-ink); }
	.cell.l5 { background: var(--bar); color: var(--accent-ink); }
	.cell.l4 .d, .cell.l5 .d { color: inherit; opacity: 0.8; }
	.cell.l4 .refund, .cell.l5 .refund { color: inherit; }
	.cell.future { opacity: 0.45; cursor: default; }
	@media (min-width: 640px) {
		.cell { aspect-ratio: auto; height: 52px; }
		.cell .v { font-size: var(--fs-sm); }
	}
	.cell.today { outline: 2px solid var(--ink); outline-offset: -2px; }
</style>
