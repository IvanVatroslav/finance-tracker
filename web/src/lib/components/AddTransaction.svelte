<script lang="ts">
	// Bottom sheet: enter cash or anything the bank never sees. Amount is what left the wallet
	// (a toggle flips it to money in); date defaults to today; category from the same list as
	// the picker. A new category is a step of its own inside the sheet, so the form has one
	// submit, Spremi (UX review 6); the form keeps what was typed while the step is open.
	import { api, type Category, type Transaction } from '$lib/api';
	import { categoryLabel, categoryNames, localIsoDate } from '$lib/format';
	import { holdModal } from '$lib/modal';
	import ErrorLine from './ErrorLine.svelte';

	const NEW_CATEGORY = '__new';

	let { categories = [] as Category[], onclose = () => {}, onadded = (transaction: Transaction) => {} }: {
		categories: Category[];
		onclose?: () => void;
		onadded?: (transaction: Transaction) => void;
	} = $props();
	let date = $state(localIsoDate());
	let amount = $state('');
	let isIncoming = $state(false);
	let name = $state('');
	let note = $state('');
	let category = $state('');
	let newName = $state('');
	let extra = $state<Category[]>([]);
	let isNamingCategory = $state(false);
	let saving = $state(false);
	let error = $state('');
	let first = $state<HTMLInputElement | null>(null);
	let categoryInput = $state<HTMLInputElement | null>(null);

	$effect(() => {
		(isNamingCategory ? categoryInput : first)?.focus();
	});
	$effect(() => holdModal(() => onclose()));

	const options = $derived(
		[...categories, ...extra]
			.filter((choice) => choice.category_id !== 'other' && !choice.is_transfer)
			.sort((a, b) => categoryLabel(a.category_id).localeCompare(categoryLabel(b.category_id), 'hr'))
	);
	const value = $derived(Number(String(amount).replace(',', '.')));

	function chooseCategory(select: HTMLSelectElement) {
		if (select.value !== NEW_CATEGORY) {
			category = select.value;
			return;
		}
		// the list keeps showing the current choice until a new one exists
		select.value = category;
		error = '';
		isNamingCategory = true;
	}

	async function addCategory() {
		if (newName.trim().length < 2) return;
		saving = true;
		error = '';
		try {
			const created = await api.addCategory(newName.trim());
			categoryNames[created.category_id] = created.name;
			if (!options.some((existing) => existing.category_id === created.category_id)) extra = [...extra, created];
			category = created.category_id;
			newName = '';
			isNamingCategory = false;
		} catch (failure) {
			error = (failure as Error).message;
		} finally {
			saving = false;
		}
	}

	async function save() {
		if (!name.trim() || !(value > 0)) {
			error = 'Treba ime i iznos.';
			return;
		}
		saving = true;
		error = '';
		try {
			const transaction = await api.addTransaction({
				booking_date: date,
				amount: isIncoming ? value : -value,
				name: name.trim(),
				note: note.trim() || undefined,
				category_id: category || undefined
			});
			onadded(transaction);
			onclose();
		} catch (failure) {
			error = (failure as Error).message;
		} finally {
			saving = false;
		}
	}
</script>

<button class="sheet-backdrop" aria-label="Zatvori" onclick={onclose}></button>
<div class="sheet" role="dialog" aria-modal="true" aria-label="Novi unos">
	<div class="handle"></div>
	{#if isNamingCategory}
		<div class="heading">Nova kategorija</div>
		{#if error}<ErrorLine message={error} />{/if}
		<div class="stack">
			<label class="field">Naziv kategorije<input class="input" bind:this={categoryInput} bind:value={newName} aria-label="Nova kategorija" maxlength="40" onkeydown={(event) => event.key === 'Enter' && addCategory()} /></label>
			<div class="row tight">
				<button class="btn grow" onclick={() => { isNamingCategory = false; error = ''; }}>Natrag</button>
				<button class="btn primary grow" onclick={addCategory} disabled={saving || newName.trim().length < 2}>{saving ? 'Dodajem…' : 'Dodaj'}</button>
			</div>
		</div>
	{:else}
		<div class="heading">Novi unos</div>
		{#if error}<ErrorLine message={error} />{/if}
		<div class="stack">
			<!-- labels above the fields, never a placeholder that disappears while typing (UX review 6) -->
			<label class="field">Što<input class="input" bind:this={first} bind:value={name} placeholder="npr. kava, tržnica" aria-label="Naziv" maxlength="80" /></label>
			<div class="row tight amount-row">
				<label class="field fill">Iznos u €<input class="input num" bind:value={amount} inputmode="decimal" aria-label="Iznos" /></label>
				<div class="seg">
					<button class:active={!isIncoming} onclick={() => (isIncoming = false)}>trošak</button>
					<button class:active={isIncoming} onclick={() => (isIncoming = true)}>uplata</button>
				</div>
			</div>
			<label class="field">Datum<input class="input" type="date" bind:value={date} aria-label="Datum" max={localIsoDate()} /></label>
			<label class="field">Kategorija<select class="input" value={category} aria-label="Kategorija" onchange={(event) => chooseCategory(event.currentTarget)}>
				<option value="">Bez kategorije</option>
				{#each options as choice}<option value={choice.category_id}>{categoryLabel(choice.category_id)}</option>{/each}
				<option value={NEW_CATEGORY}>+ Nova kategorija…</option>
			</select></label>
			<label class="field">Bilješka, nije obavezno<input class="input" bind:value={note} aria-label="Bilješka" maxlength="200" /></label>
			<div class="row tight">
				<button class="btn grow" onclick={onclose}>Odustani</button>
				<button class="btn primary grow" onclick={save} disabled={saving}>{saving ? 'Spremam…' : 'Spremi'}</button>
			</div>
		</div>
	{/if}
</div>

<style>
	.heading {
		font-weight: 600;
		margin-bottom: 10px;
	}
	.fill {
		flex: 1;
	}
	/* the button beside a labelled field lines up with the field, not with its label */
	.amount-row {
		align-items: flex-end;
	}
</style>
