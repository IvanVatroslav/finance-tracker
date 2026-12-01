<script lang="ts">
	// Putovanja i projekti (Više › Putovanja, owner 2026-09-23): what a trip or a project cost,
	// newest first. A view only: months and averages do not change.
	import { goto } from '$app/navigation';
	import { api, type TripEvent } from '$lib/api';
	import { money, dateShort, dateFull } from '$lib/format';
	import EventSheet from '$lib/components/EventSheet.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	let data = $state<TripEvent[] | null>(null);
	let error = $state('');
	let adding = $state(false);
	let retries = $state(0);
	$effect(() => {
		void retries;
		error = '';
		api.events().then((loaded) => (data = loaded)).catch((failure) => (error = failure.message));
	});
</script>

<main class="page">
	<header class="header row">
		<a href="/more" class="btn quiet back" aria-label="Natrag">‹</a>
		<h1 class="grow">Putovanja i projekti</h1>
		{#if data?.length}<button class="btn quiet" onclick={() => (adding = true)}>+ Dodaj</button>{/if}
	</header>
	{#if error}<ErrorLine message={error} onretry={data === null ? () => retries++ : undefined} />{/if}

	{#if data}
		<section class="section flush">
			{#if data.length}
				<div class="list">
					{#each data as tripEvent (tripEvent.event_id)}
						<a class="item" href="/events/{tripEvent.event_id}">
							<div class="grow">
								<div class="title">{tripEvent.name}</div>
								<div class="sub">{dateShort(tripEvent.date_from)} – {dateFull(tripEvent.date_to)} · {tripEvent.count} plaćanja</div>
							</div>
							<div class="amount">{money(tripEvent.total)}</div>
						</a>
					{/each}
				</div>
			{:else}
				<p class="ink-2">Npr. ljetovanje ili renovacija: zadaš dane, aplikacija ponudi sve potrošeno u njima, a ti odznačiš što ne pripada. Mjeseci i prosjeci se ne mijenjaju.</p>
				<button class="btn primary" onclick={() => (adding = true)}>Dodaj putovanje ili projekt</button>
			{/if}
		</section>
	{/if}
</main>

{#if adding}
	<EventSheet onclose={() => (adding = false)} onsaved={(id) => (id ? goto(`/events/${id}`, { replaceState: true }) : (adding = false))} />
{/if}
