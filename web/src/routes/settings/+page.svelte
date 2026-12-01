<script lang="ts">
	// One screen, one shape: every provider is a hairline block with one action and the rare ones
	// behind "…", every explanation is behind a sheet, and nothing unknown is drawn as "no".
	// busy is shared on purpose: while one provider works, the others' actions wait.
	import { api, forgetStored, type Bank } from '$lib/api';
	import { page } from '$app/state';
	import AppearanceSection from '$lib/components/settings/AppearanceSection.svelte';
	import BankCard from '$lib/components/settings/BankCard.svelte';
	import BrokerCard from '$lib/components/settings/BrokerCard.svelte';
	import DataSection from '$lib/components/settings/DataSection.svelte';
	import ReviewsSection from '$lib/components/settings/ReviewsSection.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	let me = $state<{ email: string } | null>(null);
	let error = $state('');
	let busy = $state('');
	// what /callback hands back after the bank's sign-in: consent=ok|none, skipped=<accounts in
	// another currency>, pull=1 when the first fetch of transactions is already running
	function consentNotice(params: URLSearchParams): string {
		const consent = params.get('consent');
		if (consent === 'none') return 'Banka nema račun u eurima, pa ništa nije povezano: aplikacija broji samo eure.';
		if (consent !== 'ok') return '';
		const pulling = params.get('pull') === '1' ? 'Povlačim transakcije, gotovo za minutu-dvije.' : 'Transakcije stižu s idućim osvježavanjem.';
		const skipped = Number(params.get('skipped')) > 0 ? ' Računi u drugim valutama nisu povezani: aplikacija broji samo eure.' : '';
		return `Banka je povezana. ${pulling}${skipped}`;
	}
	let notice = $state(consentNotice(page.url.searchParams));
	let isGoodNews = $state(page.url.searchParams.get('consent') !== 'none');
	let erased = $state(false);
	// bumped by "Pokušaj ponovno": every section's load reads it and runs again
	let attempt = $state(0);
	// one block per bank the app can connect, connected or not
	let banks = $state<Bank[]>([]);

	$effect(() => {
		void attempt;
		api.me().then((identity) => (me = identity)).catch((failure) => {
			me = null;
			console.error('me load failed; the signed-in email stays "…"', failure);
		});
		api.banks().then((loaded) => (banks = loaded)).catch((failure) => showError(failure.message));
	});

	const showError = (message: string) => (error = message);
	const retry = () => {
		error = '';
		attempt += 1;
	};
	const showNotice = (message: string) => {
		notice = message;
		isGoodNews = true;
	};
</script>

<main class="page">
	<header class="header row"><a href="/more" class="btn quiet back" aria-label="Natrag">‹</a><h1 class="grow">Postavke</h1></header>
	{#if notice}<div class="notice" class:pos={isGoodNews}>{notice}</div>{/if}
	{#if error}<ErrorLine message={error} onretry={retry} />{/if}
	{#if erased}<div class="notice">Brisanje je pokrenuto i gotovo je za minutu. Osvježi stranicu; ponovna prijava kreće od nule.</div>{/if}

	<section class="section flush">
		<div class="section-head"><h2>Veze</h2></div>
		{#each banks as bank (bank.bank_id)}
			<div class="connection"><BankCard {bank} {attempt} bind:busy onerror={showError} onnotice={showNotice} /></div>
		{/each}
		<div class="connection"><BrokerCard {attempt} bind:busy onerror={showError} onnotice={showNotice} /></div>
	</section>

	<ReviewsSection {attempt} onerror={showError} />
	<AppearanceSection />
	<DataSection email={me?.email ?? null} bind:busy onerror={showError} onerased={() => (erased = true)} />

	<section class="section">
		<div class="small ink-2">Prijavljen: {me?.email ?? '…'}</div>
		<div class="small ink-2">Podaci u EU (Frankfurt). <a href="https://github.com/IvanVatroslav/Financier/blob/main/docs/PRIVACY.md" class="privacy-link">Privatnost</a></div>
		<button class="btn quiet flush logout" onclick={async () => { forgetStored(); await api.logout(); location.href = '/'; }}>Odjava</button>
	</section>
</main>

<style>
	/* the providers under one heading: no boxes (Tihi izvatak), just a hairline between them */
	.connection + .connection {
		margin-top: 14px;
		padding-top: 14px;
		border-top: 1px solid var(--hair);
	}
	.privacy-link {
		display: inline-flex;
		align-items: center;
		min-height: 44px;
		text-decoration: underline;
	}
	.logout {
		margin-top: 10px;
	}
</style>
