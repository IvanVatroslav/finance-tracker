<script lang="ts">
	// Bottom sheet for one trip or project: a name and the days it covers. Every spending in those
	// days is offered on the event's screen; the user unticks what does not belong.
	import { api, type TripEventBody } from '$lib/api';
	import { localIsoDate } from '$lib/format';
	import Sheet from './Sheet.svelte';
	import ErrorLine from './ErrorLine.svelte';

	let { event = null, onclose = () => {}, onsaved = (id: string | null) => {} }: {
		event?: (TripEventBody & { event_id: string }) | null;
		onclose?: () => void;
		/** the event's id after a save, null after a delete */
		onsaved?: (id: string | null) => void;
	} = $props();

	const today = localIsoDate();
	// svelte-ignore state_referenced_locally the form copies the prop once; typing must not follow it
	let name = $state(event?.name ?? '');
	// svelte-ignore state_referenced_locally
	let from = $state(event?.date_from ?? today);
	// svelte-ignore state_referenced_locally
	let to = $state(event?.date_to ?? today);
	let saving = $state(false);
	let deleting = $state(false);
	let error = $state('');

	async function save() {
		if (to < from) {
			error = 'Kraj je prije početka.';
			return;
		}
		saving = true;
		error = '';
		const body = { name: name.trim() || 'Putovanje', date_from: from, date_to: to };
		try {
			if (event) {
				await api.updateEvent(event.event_id, body);
				onsaved(event.event_id);
			} else {
				onsaved((await api.addEvent(body)).event_id);
			}
		} catch (caught) {
			error = (caught as Error).message;
		} finally {
			saving = false;
		}
	}
	async function remove() {
		if (!event || !confirm(`Obrisati „${event.name}“? Transakcije ostaju.`)) return;
		deleting = true;
		try {
			await api.deleteEvent(event.event_id);
			onsaved(null);
		} catch (caught) {
			error = (caught as Error).message;
		} finally {
			deleting = false;
		}
	}
</script>

<Sheet title={event ? 'Putovanje ili projekt' : 'Novo putovanje ili projekt'} {onclose}>
	<div class="small ink-2 sheet-intro">Sve potrošeno u tim danima bit će ponuđeno; odznačiš što ne pripada, a dodaš i ranije plaćanje (npr. let).</div>
	{#if error}<ErrorLine message={error} />{/if}
	<div class="stack">
		<label class="field">Naziv<input class="input" bind:value={name} maxlength="40" placeholder="npr. Ljetovanje Vis" aria-label="Naziv" /></label>
		<div class="row tight">
			<label class="field grow">Od<input class="input" type="date" bind:value={from} aria-label="Od" /></label>
			<label class="field grow">Do<input class="input" type="date" bind:value={to} min={from} aria-label="Do" /></label>
		</div>
		<div class="row tight">
			<button class="btn grow" onclick={onclose} disabled={deleting}>Odustani</button>
			<button class="btn primary grow" onclick={save} disabled={saving || deleting}>{saving ? 'Spremam…' : 'Spremi'}</button>
		</div>
		{#if event}<button class="btn quiet" onclick={remove} disabled={saving || deleting}>{deleting ? 'Brišem…' : 'Obriši'}</button>{/if}
	</div>
</Sheet>
