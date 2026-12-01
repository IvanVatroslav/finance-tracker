<script lang="ts">
	// Bottom sheet: pick a category for one transaction, or for every transaction of the same
	// merchant, past and future (UX review item 7). The model's guess, when there is one, comes
	// first (item 6). Two columns, focus trapped in the sheet, Escape closes, body scroll locked.
	// Docked (desktop Transakcije, owner 2026-09-24): the same content in a right-hand pane next to
	// the list, not modal; Escape closes it too, the page still scrolls.
	import { untrack } from 'svelte';
	import { tap } from '$lib/haptics';
	import { api, type Category, type Transaction, type TripEvent } from '$lib/api';
	import { categoryLabel, categoryNames, money, dateFull } from '$lib/format';
	import CategoryIcon from './CategoryIcon.svelte';
	import { holdModal } from '$lib/modal';
	import { toast } from '$lib/toast.svelte';
	import ErrorLine from './ErrorLine.svelte';

	let {
		txn,
		categories = [] as Category[],
		onclose = () => {},
		onsaved = (id: string, category: string, merchant_key: string | null) => {},
		ondeleted = (id: string) => {},
		isDocked = false
	}: {
		txn: Transaction;
		categories: Category[];
		onclose?: () => void;
		onsaved?: (id: string, category: string, merchant_key: string | null) => void;
		ondeleted?: (id: string) => void;
		/** a pane beside the list instead of a bottom sheet */
		isDocked?: boolean;
	} = $props();
	let newName = $state('');
	let extra = $state<Category[]>([]);
	let saving = $state(false);
	let error = $state('');
	let forMerchant = $state(false);
	let isOneOff = $state(false);
	$effect.pre(() => {
		isOneOff = !!txn.is_one_off;
	});
	// a big one-off (a car): in the totals, not in averages and comparisons (owner, 2026-09-23)
	const canBeOneOff = $derived(txn.amount < 0 && !txn.is_transfer);
	// a payment made before the trip (a flight) is added to it from here
	let events = $state<TripEvent[]>([]);
	let addedTo = $state('');
	$effect(() => {
		if (canBeOneOff)
			api.events().then((loaded) => (events = loaded)).catch((failure) => {
				events = [];
				console.error('trips load failed; "add to a trip" stays hidden', failure);
			});
	});
	async function addToEvent(event: Event) {
		const select = event.currentTarget as HTMLSelectElement;
		const tripEvent = events.find((candidate) => candidate.event_id === select.value);
		select.value = '';
		if (!tripEvent) return;
		tap();
		error = '';
		try {
			await api.markEvent(tripEvent.event_id, txn.transaction_id, true);
			addedTo = tripEvent.name;
		} catch (failure) {
			error = (failure as Error).message;
		}
	}
	let sheet = $state<HTMLElement | null>(null);

	$effect(() => {
		sheet?.querySelector<HTMLButtonElement>('button[data-cat]')?.focus();
	});
	$effect(() => {
		if (!isDocked) return holdModal(() => onclose());
		// a pane keeps no history entry and no scroll lock; like a sheet it takes the previous edit's toast
		return untrack(() => {
			toast.hide();
			const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onclose();
			window.addEventListener('keydown', onKey);
			return () => window.removeEventListener('keydown', onKey);
		});
	});

	const suggestion = $derived(txn.suggested_category_id && txn.suggested_category_id !== txn.category_id ? txn.suggested_category_id : null);
	const canApplyToMerchant = $derived(!!txn.merchant_key && !txn.is_transfer);
	const merchantName = $derived(txn.merchant_display ?? txn.merchant_key ?? '');
	// the bank reference before "|" is noise; the part after it is the real description
	const description = $derived((txn.remittance_info ?? '').split('|').pop()?.trim() ?? '');
	const ordered = $derived.by(() => {
		return [...categories, ...extra]
			.filter((category) => category.category_id !== suggestion && category.category_id !== 'other')
			.sort((a, b) => categoryLabel(a.category_id).localeCompare(categoryLabel(b.category_id), 'hr'));
	});

	async function addCategory() {
		if (newName.trim().length < 2) return;
		try {
			const created = await api.addCategory(newName.trim());
			categoryNames[created.category_id] = created.name;
			if (!categories.some((existing) => existing.category_id === created.category_id)) extra = [...extra, created];
			newName = '';
			await pick(created.category_id);
		} catch (failure) {
			error = (failure as Error).message;
		}
	}
	async function remove() {
		if (!confirm('Obrisati ovaj ručni unos?')) return;
		saving = true;
		try {
			await api.deleteTransaction(txn.transaction_id);
			ondeleted(txn.transaction_id);
		} catch (failure) {
			error = (failure as Error).message;
		} finally {
			saving = false;
		}
	}

	// a switch saves at once and says so in the toast, with "Poništi" (one save model, owner 2026-09-24)
	// the row is held, not read through the prop: "Poništi" may come after the sheet has closed
	async function setOneOff(row: Transaction, next: boolean) {
		await api.setOneOff(row.transaction_id, next);
		isOneOff = next;
		row.is_one_off = next;
	}
	async function toggleOneOff() {
		tap();
		const row = txn;
		const next = !isOneOff;
		saving = true;
		error = '';
		try {
			await setOneOff(row, next);
			toast.show(`${row.merchant_display ?? row.counterparty_name ?? 'Transakcija'}: ${next ? 'jednokratni trošak' : 'nije jednokratni trošak'}`, () => setOneOff(row, !next));
		} catch (failure) {
			error = (failure as Error).message;
		} finally {
			saving = false;
		}
	}

	async function pick(category_id: string) {
		tap();
		saving = true;
		error = '';
		try {
			if (forMerchant && txn.merchant_key) {
				await api.setMerchantCategory(txn.merchant_key, category_id);
				onsaved(txn.transaction_id, category_id, txn.merchant_key);
			} else {
				await api.setCategory(txn.transaction_id, category_id);
				onsaved(txn.transaction_id, category_id, null);
			}
			onclose();
		} catch (failure) {
			error = (failure as Error).message;
		} finally {
			saving = false;
		}
	}
</script>

{#if isDocked}
	<section class="pane" aria-label="Odaberi kategoriju" bind:this={sheet}>
		<button class="btn quiet close" onclick={onclose} aria-label="Zatvori">×</button>
		{@render content()}
	</section>
{:else}
	<button class="sheet-backdrop" aria-label="Zatvori" onclick={onclose}></button>
	<div class="sheet" role="dialog" aria-modal="true" aria-label="Odaberi kategoriju" bind:this={sheet}>
		<div class="handle"></div>
		{@render content()}
	</div>
{/if}

{#snippet content()}
	<div class="head">
		<div class="strong ellipsis">{txn.merchant_display ?? txn.counterparty_name ?? '—'}</div>
		<div class="small ink-2">{dateFull(txn.booking_date)} · <span class="num">{money(txn.amount, true)}</span> · sada: {categoryLabel(txn.category_id)}</div>
		{#if description && description.toUpperCase() !== (txn.counterparty_name ?? '').toUpperCase()}<div class="xs muted ellipsis description">{description}</div>{/if}
	</div>
	{#if error}<ErrorLine message={error} />{/if}
	{#if canBeOneOff}
		<div class="row small tight option">
			<span class="grow"><b>Jednokratni trošak</b><span class="ink-2 block">u ukupnom, ali ne u prosjecima i usporedbama</span></span>
			<button class="switch" role="switch" aria-checked={isOneOff} aria-label="Jednokratni trošak" disabled={saving} onclick={toggleOneOff}><span></span></button>
		</div>
	{/if}
	{#if canBeOneOff && events.length}
		<select class="input event-select" onchange={addToEvent} aria-label="Dodaj u putovanje ili projekt">
			<option value="">{addedTo ? `Dodano u: ${addedTo}` : 'Dodaj u putovanje ili projekt…'}</option>
			{#each events as tripEvent (tripEvent.event_id)}<option value={tripEvent.event_id}>{tripEvent.name}</option>{/each}
		</select>
	{/if}
	{#if canApplyToMerchant}
		<label class="row small tight option">
			<input type="checkbox" bind:checked={forMerchant} />
			<span>Za sve transakcije trgovca <b>{merchantName}</b>, i buduće</span>
		</label>
	{/if}
	{#if suggestion}
		<button class="btn suggest" data-cat={suggestion} disabled={saving} onclick={() => pick(suggestion)}>
			<span class="xs ink-2 block">vjerojatno (prijedlog modela)</span>{categoryLabel(suggestion)}
		</button>
	{/if}
	<div class="grid-2">
		{#each ordered as category}
			<button class="btn cat" data-cat={category.category_id} disabled={saving} onclick={() => pick(category.category_id)} aria-pressed={category.category_id === txn.category_id} style={category.category_id === txn.category_id ? 'border-color:var(--ink)' : ''}>
				<CategoryIcon id={category.category_id} size={16} /><span class="cat-name">{categoryLabel(category.category_id)}</span>
			</button>
		{/each}
	</div>
	<div class="row tight new-category">
		<input class="input fill" bind:value={newName} placeholder="Nova kategorija…" aria-label="Nova kategorija" maxlength="40" onkeydown={(event) => event.key === 'Enter' && addCategory()} />
		<button class="btn" onclick={addCategory} disabled={saving || newName.trim().length < 2}>Dodaj</button>
	</div>
	<div class="row tight actions">
		{#if txn.category_id !== 'other'}
			<button class="btn quiet small" data-cat="other" disabled={saving} onclick={() => pick('other')}>Vrati na „bez kategorije“</button>
		{:else}<span></span>{/if}
		{#if txn.account_id === 'manual'}
			<button class="btn quiet small neg" disabled={saving} onclick={remove}>Obriši unos</button>
		{/if}
	</div>
{/snippet}

<style>
	.suggest {
		width: 100%;
		margin-bottom: 8px;
		border-color: var(--accent);
		line-height: 1.2;
		padding-top: 8px;
		padding-bottom: 8px;
	}
	/* min-width 0: a long name must not widen its grid column past the sheet */
	.cat {
		min-width: 0;
		justify-content: flex-start;
		gap: 8px;
		text-align: left;
	}
	/* a long name breaks into two lines next to its icon, never cut */
	.cat-name {
		white-space: normal;
		line-height: 1.15;
	}
	.switch {
		flex: 0 0 auto;
		width: 48px;
		height: 28px;
		border-radius: 14px;
		border: 1px solid var(--hair);
		background: var(--surface-2);
		padding: 2px;
		cursor: pointer;
		display: flex;
		transition: background 0.15s;
	}
	.switch span {
		width: 22px;
		height: 22px;
		border-radius: 50%;
		background: var(--muted);
		transition: transform 0.15s;
	}
	.switch[aria-checked='true'] {
		background: var(--accent);
		border-color: var(--accent);
	}
	.switch[aria-checked='true'] span {
		background: var(--page);
		transform: translateX(20px);
	}
	input[type='checkbox'] {
		width: 20px;
		height: 20px;
		accent-color: var(--accent);
		margin: 0;
	}
	.head {
		margin-bottom: 12px;
	}
	.description {
		margin-top: 2px;
	}
	.option {
		margin-bottom: 10px;
		min-height: 44px;
	}
	label.option {
		cursor: pointer;
	}
	.event-select {
		margin-bottom: 10px;
	}
	.new-category {
		margin-top: 10px;
	}
	.fill {
		flex: 1;
	}
	.actions {
		margin-top: 8px;
		justify-content: space-between;
	}
	/* stays in view while the list scrolls, below the desktop month band */
	.pane {
		position: sticky;
		top: calc(var(--month-bar-h, 0px) + 8px);
		max-height: calc(100vh - var(--month-bar-h, 0px) - 16px);
		overflow-y: auto;
		padding: 12px 0 16px 24px;
		border-left: 1px solid var(--hair);
	}
	.pane .head {
		padding-right: 44px;
	}
	.close {
		position: absolute;
		top: 4px;
		right: 0;
		min-width: 44px;
		font-size: var(--fs-lg);
	}
</style>
