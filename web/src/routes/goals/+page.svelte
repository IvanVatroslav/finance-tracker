<script lang="ts">
	// Savings goals (Više › Ciljevi): what each goal is measured against (bank + broker today,
	// what the last 3 months saved), then one row per goal, nearest deadline first.
	import { api, type Goal, type Goals } from '$lib/api';
	import { app } from '$lib/app.svelte';
	import { money, signed, percent, currentMonthKey } from '$lib/format';
	import GoalRow from '$lib/components/GoalRow.svelte';
	import GoalSheet from '$lib/components/GoalSheet.svelte';
	import SavingsRate from '$lib/components/SavingsRate.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	// the same 3 full months as the pace above, as a share of income: summed, not an average of rates
	const threeMonthRate = $derived.by(() => {
		const full = (app.summary ?? []).filter((summaryRow) => summaryRow.month.slice(0, 7) < currentMonthKey()).slice(0, 3);
		const income = full.reduce((total, summaryRow) => total + summaryRow.income, 0);
		// a one-off (a car) is left out, as in the pace
		return income > 0 ? full.reduce((total, summaryRow) => total + (summaryRow.net_regular ?? summaryRow.net), 0) / income : null;
	});

	let data = $state<Goals | null>(null);
	let error = $state('');
	let editing = $state<Goal | null>(null);
	let adding = $state(false);
	let retries = $state(0);
	$effect(() => {
		void retries;
		error = '';
		api.goals().then((loaded) => (data = loaded)).catch((failure) => (error = failure.message));
	});
	const close = () => {
		editing = null;
		adding = false;
	};
	const saved = (updated: Goals) => {
		data = updated;
		close();
	};
</script>

<main class="page">
	<header class="header row">
		<a href="/more" class="btn quiet back" aria-label="Natrag">‹</a>
		<h1 class="grow">Ciljevi</h1>
		{#if data?.goals.length}<button class="btn quiet" onclick={() => (adding = true)}>+ Dodaj</button>{/if}
	</header>
	{#if error}<ErrorLine message={error} onretry={data === null ? () => retries++ : undefined} />{/if}

	{#if data}
		<section class="section flush">
			<div class="list">
				<div class="item plain">
					<div class="grow">
						<div class="title">Imaš sada</div>
						<div class="sub">{#if data.net_worth.broker !== null}računi {money(data.net_worth.bank)} + broker {money(data.net_worth.broker)}{:else}na računima{/if}</div>
					</div>
					<div class="amount">{money(data.net_worth.total)}</div>
				</div>
				<div class="item plain">
					<div class="grow">
						<div class="title">Ostaje mjesečno</div>
						<div class="sub">prosjek zadnja 3 mj.</div>
					</div>
					<div class="amount" class:pos={(data.pace ?? 0) > 0} class:neg={(data.pace ?? 0) < 0}>{data.pace === null ? '–' : signed(data.pace)}</div>
				</div>
			</div>
		</section>

		<section class="section">
			<div class="section-head"><h2>Tvoji ciljevi</h2></div>
			{#if data.goals.length}
				<div class="list">
					{#each data.goals as goal (goal.goal_id)}
						<GoalRow {goal} pace={data.pace} onclick={() => (editing = goal)} />
					{/each}
				</div>
			{:else}
				<p class="ink-2">Npr. 5.000 € više do lipnja. Napredak se računa od današnjeg stanja; uplate u broker se broje kao ušteđeno. Ostaje mjesečno = prihodi minus potrošnja, kao na Pregledu.</p>
				<button class="btn primary" onclick={() => (adding = true)}>Postavi cilj</button>
			{/if}
		</section>
	{/if}

	{#if app.summary?.length}
		<section class="section">
			<div class="section-head"><h2>Stopa štednje</h2>{#if threeMonthRate !== null}<span class="small ink-2">zadnja 3 mj. {percent(threeMonthRate)}</span>{/if}</div>
			<SavingsRate rows={app.summary} />
		</section>
	{/if}
</main>

{#if adding || editing}
	<GoalSheet goal={editing} pace={data?.pace ?? null} onclose={close} onsaved={saved} />
{/if}
