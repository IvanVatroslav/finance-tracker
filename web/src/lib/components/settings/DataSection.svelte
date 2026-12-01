<script lang="ts">
	// "Tvoji podaci": export everything as JSON, or erase everything after typing the signed-in e-mail.
	import { api, forgetStored } from '$lib/api';
	import Sheet from '$lib/components/Sheet.svelte';

	let { email = null, busy = $bindable(''), onerror = (message: string) => {}, onerased = () => {} }: {
		email?: string | null;
		busy?: string;
		onerror?: (message: string) => void;
		onerased?: () => void;
	} = $props();

	let isOpen = $state(false);
	let eraseEmail = $state('');

	function close() {
		isOpen = false;
		eraseEmail = '';
	}

	async function eraseMe() {
		busy = 'erase';
		try {
			await api.eraseMe(eraseEmail.trim());
			onerased();
			isOpen = false;
			forgetStored();
		} catch (error) {
			onerror((error as Error).message);
		} finally {
			busy = '';
		}
	}
</script>

<section class="section flush">
	<div class="section-head"><h2>Tvoji podaci</h2></div>
	<div class="list">
		<a class="item" href={api.exportMe()} download>
			<div class="grow"><div class="title">Preuzmi sve svoje podatke</div><div class="sub">JSON: računi, transakcije, kategorije, pregledi</div></div>
			<span class="muted">›</span>
		</a>
		<button class="item" onclick={() => (isOpen = true)}>
			<div class="grow"><div class="title neg">Obriši sve moje podatke</div><div class="sub">Bez povrata</div></div>
			<span class="muted">›</span>
		</button>
	</div>
	{#if isOpen}
		<Sheet title="Obriši sve moje podatke" onclose={close}>
			<div class="stack fields">
				<div class="small ink-2">Briše transakcije, kategorije, preglede i spojeve, bez povrata. Upiši {email ?? 'svoju e-mail adresu'} za potvrdu.</div>
				<label class="field">Tvoja e-mail adresa<input class="input" bind:value={eraseEmail} aria-label="Potvrda e-mailom" autocomplete="off" /></label>
				<div class="row tight">
					<button class="btn grow" onclick={close}>Odustani</button>
					<button class="btn grow neg" onclick={eraseMe} disabled={busy === 'erase' || eraseEmail.trim().toLowerCase() !== (email ?? '').toLowerCase()}>{busy === 'erase' ? 'Brišem…' : 'Obriši zauvijek'}</button>
				</div>
			</div>
		</Sheet>
	{/if}
</section>

<style>
	.fields {
		gap: 10px;
	}
</style>
