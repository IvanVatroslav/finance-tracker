<script lang="ts">
	// One savings goal as a list row: saved of target, the deadline, a bar, and one line that says
	// whether the pace gets there. Red only when it does not; unknown is grey, never red.
	import type { Goal } from '$lib/api';
	import { money, monthLong } from '$lib/format';

	let { goal, pace = null, href = null, onclick = null }: {
		goal: Goal;
		pace?: number | null;
		href?: string | null;
		onclick?: (() => void) | null;
	} = $props();

	const state = $derived(goal.done ? 'done' : goal.on_track === false ? 'behind' : goal.on_track ? 'ok' : 'unknown');
	const line = $derived.by(() => {
		if (goal.done) return 'Ostvareno.';
		if (goal.overdue) return `Rok je prošao, nedostaje ${money(goal.remaining)}.`;
		if (goal.needed_per_month === null) return 'Još nema stanja računa.';
		const need = `Treba ${money(goal.needed_per_month)}/mj.`;
		return pace === null ? need : `${need} Zadnja 3 mj.: ${money(pace)}/mj.`;
	});
</script>

{#snippet body()}
	<div class="grow">
		<div class="row tight">
			<div class="title grow">{goal.name}</div>
			<div class="amount">{money(goal.saved)}<span class="of">{' '}od {money(goal.target_amount)}</span></div>
		</div>
		<span class="bar-track goal-track"><span class="bar-fill {state}" style="width:{Math.round((goal.progress ?? 0) * 100)}%"></span></span>
		<div class="sub wrap2" class:behind={state === 'behind'}>do kraja: {monthLong(goal.deadline)} · {line}</div>
	</div>
{/snippet}

{#if href}
	<a {href} class="item goal">{@render body()}<span class="muted">›</span></a>
{:else}
	<button type="button" class="item goal" onclick={onclick ?? undefined}>{@render body()}</button>
{/if}

<style>
	.goal {
		font: inherit;
		color: inherit;
		text-decoration: none;
	}
	.goal .behind {
		color: var(--neg);
	}
	.goal-track {
		margin: 6px 0 4px;
		height: 6px;
	}
	.of {
		font-weight: 400;
		color: var(--muted);
	}
	.bar-fill.behind {
		background: var(--neg);
	}
	.bar-fill.done {
		background: var(--pos);
	}
	.bar-fill.unknown {
		background: var(--bar-2);
	}
</style>
