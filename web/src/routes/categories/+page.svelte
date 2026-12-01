<script lang="ts">
	// Every category of the month, adding up to Pregled's big number, each with the headline's change.
	import { api, type MonthCategory, type Pace, Latest } from '$lib/api';
	import { app } from '$lib/app.svelte';
	import { month } from '$lib/month.svelte';
	import { monthLong, baselineLabel } from '$lib/format';
	import CategoryBars from '$lib/components/CategoryBars.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	let rows = $state<MonthCategory[]>([]);
	let pace = $state<Pace | null>(null);
	let loading = $state(false);
	let error = $state('');
	const latest = new Latest();
	let retries = $state(0);
	$effect(() => {
		void [app.epoch, retries];
		const monthKey = month.key;
		const ticket = latest.next();
		loading = true;
		error = '';
		Promise.all([api.monthCategories(monthKey), api.pace(monthKey)]).then(([loadedRows, loadedPace]) => {
			if (!latest.is(ticket)) return;
			rows = loadedRows;
			pace = loadedPace;
		}).catch((failure) => {
			if (!latest.is(ticket)) return;
			rows = [];
			pace = null;
			error = failure.message;
		}).finally(() => latest.is(ticket) && (loading = false));
	});
</script>

<main class="page">
	<header class="header row"><a href="/" class="btn quiet back" aria-label="Natrag" onclick={(event) => { if (history.length > 1) { event.preventDefault(); history.back(); } }}>‹</a><h1 class="grow">Kategorije</h1><span class="small ink-2">{monthLong(month.iso)}</span></header>
	{#if error}
		<ErrorLine message={error} onretry={() => retries++} />
	{:else}
	<section class="section flush">
		<CategoryBars {rows} limit={50} {loading} />
		<div class="xs muted footnote"><span class="bar-tick legend-tick"></span> 3-mjesečni prosjek{#if pace}{' · '}± {baselineLabel(pace.prev_from, pace.prev_to)}{/if}</div>
	</section>
	{/if}
</main>

<style>
	.legend-tick {
		position: static;
		display: inline-block;
		height: 10px;
		vertical-align: middle;
	}
</style>
