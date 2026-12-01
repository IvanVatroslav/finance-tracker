<script lang="ts">
	// The three numbers every screen must make unmistakable: what went out, what came in, what is
	// left. Labels are always written, spending is the big one, each number carries its own
	// comparison in words. Fixed height so a month switch never moves the page.
	import { money, compare } from '$lib/format';

	let {
		spend = null as number | null,
		income = null as number | null,
		spendThan = '' as string,
		spendDelta = null as number | null,
		incomeThan = '' as string,
		incomeDelta = null as number | null,
		spendLabel = 'Potrošnja',
		loading = false
	}: {
		spend: number | null;
		income: number | null;
		spendThan?: string;
		spendDelta?: number | null;
		incomeThan?: string;
		incomeDelta?: number | null;
		spendLabel?: string;
		loading?: boolean;
	} = $props();
	const left = $derived(spend === null || income === null ? null : income - spend);
</script>

<div class="totals" aria-busy={loading}>
	<div class="cell main">
		<div class="lbl">{spendLabel}</div>
		<div class="num big">{money(spend)}</div>
		<div class="delta" class:neg={(spendDelta ?? 0) > 0} class:pos={(spendDelta ?? 0) < 0}>{spendDelta !== null && spendThan ? compare(spendDelta, spendThan) : ''}</div>
	</div>
	<div class="cell">
		<div class="lbl">Prihodi</div>
		<div class="num">{money(income)}</div>
		<div class="delta" class:pos={(incomeDelta ?? 0) > 0} class:neg={(incomeDelta ?? 0) < 0}>{incomeDelta !== null && incomeThan ? compare(incomeDelta, incomeThan) : ''}</div>
	</div>
	<div class="cell">
		<div class="lbl">Ostaje</div>
		<div class="num" class:pos={(left ?? 0) > 0} class:neg={(left ?? 0) < 0}>{left === null ? '–' : (left < 0 ? '−' : '') + money(Math.abs(left))}</div>
		<div class="delta">{left === null ? '' : 'prihodi minus potrošnja'}</div>
	</div>
</div>

<style>
	.totals {
		display: grid;
		grid-template-columns: 1.4fr 1fr 1fr;
		gap: 12px;
		align-items: start;
		min-height: 88px;
		padding: 6px 0 4px;
	}
	.lbl {
		font-size: var(--fs-xs);
		text-transform: uppercase;
		letter-spacing: 0.06em;
		color: var(--muted);
		margin-bottom: 2px;
	}
	.num {
		font-size: var(--fs-lg);
		font-weight: 600;
		letter-spacing: -0.01em;
		line-height: 1.15;
		white-space: nowrap;
	}
	.num.big {
		font-size: var(--fs-xl);
	}
	@media (min-width: 640px) {
		.num.big {
			font-size: 40px;
		}
	}
	.delta {
		font-size: var(--fs-xs);
		color: var(--ink-2);
		min-height: 2.6em;
		line-height: 1.3;
		margin-top: 2px;
	}
	@media (max-width: 380px) {
		.num.big {
			font-size: var(--fs-lg);
		}
	}
</style>
