<script lang="ts">
	// Ink bars per category with an accent tick at the 3-month average; 44 px rows; tap navigates.
	// The delta is the headline's: against the same days of the month before, one-offs left out.
	// Under the bars, lines for what the bars leave out, so bars and lines add up to the headline
	// (UX review 7, top 2): categories shown elsewhere (`hidden`), the rest past `limit`, "Povrati".
	import type { MonthCategory } from '$lib/api';
	import { money, signed, categoryLabel, spendDeltaTone } from '$lib/format';
	import { refundsTotal } from '$lib/spending';
	import { goto } from '$app/navigation';
	import CategoryIcon from './CategoryIcon.svelte';

	let { rows = [] as MonthCategory[], limit = 8, loading = false, hidden = [] as string[] } = $props();
	const spending = $derived(rows.filter((category) => category.total > 0));
	const shown = $derived(spending.filter((category) => !hidden.includes(category.category_id)).slice(0, limit));
	const hiddenRows = $derived(spending.filter((category) => hidden.includes(category.category_id)));
	const rest = $derived(spending.filter((category) => !hidden.includes(category.category_id)).slice(limit).reduce((sum, category) => sum + category.total, 0));
	const refunds = $derived(refundsTotal(rows));
	const hasLines = $derived(hiddenRows.length > 0 || rest > 0 || refunds < 0);
	const total = $derived(rows.reduce((sum, category) => sum + category.total, 0));
	const max = $derived(Math.max(1, ...shown.map((category) => Math.max(category.total, category.avg_3m ?? 0))));
</script>

<div class="bars" aria-busy={loading}>
		{#each shown as category}
			<button class="bar-row" onclick={() => goto(`/categories/${category.category_id}`)}>
				<span class="name" class:accent={category.category_id === 'other'}><CategoryIcon id={category.category_id} size={16} /> {categoryLabel(category.category_id)}</span>
				<span class="bar-track">
					<span class="bar-fill" style="width:{(Math.max(0, category.total) / max) * 100}%"></span>
					{#if category.avg_3m && category.avg_3m > 0}
						<span class="bar-tick" style="left:calc({(category.avg_3m / max) * 100}% - 1px)" title="3-mjesečni prosjek {money(category.avg_3m)}"></span>
					{/if}
				</span>
				<span class="amount">{money(category.total)}
					{#if category.change != null && Math.abs(category.change) >= 5}
						<span class="delta {spendDeltaTone(category.change)}">{signed(category.change)}</span>
					{/if}
				</span>
			</button>
		{/each}
		{#if shown.length === 0 && !loading}
			<div class="empty">Nema potrošnje u ovom mjesecu.</div>
		{/if}
		{#if hasLines && !loading}
			{#each hiddenRows as category}
				<div class="line"><span>{categoryLabel(category.category_id)}</span><span class="amount">{money(category.total)}</span></div>
			{/each}
			{#if rest > 0}<div class="line"><span>Ostale kategorije</span><span class="amount">{money(rest)}</span></div>{/if}
			{#if refunds < 0}<div class="line"><span>Povrati <span class="xs muted">· još bez računa</span></span><span class="amount pos">{money(refunds)}</span></div>{/if}
			<div class="line total"><span>Ukupno</span><span class="amount">{money(total)}</span></div>
		{/if}
</div>

<style>
	.line {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 12px;
		min-height: 40px;
		font-size: var(--fs-sm);
		color: var(--ink-2);
	}
	.line.total {
		color: var(--ink);
		font-weight: 600;
	}
</style>
