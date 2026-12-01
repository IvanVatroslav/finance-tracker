<script lang="ts">
	// "Izgled": the theme for this device and, outside the installed app, how to install it.
	import { theme, themeOptions } from '$lib/theme/theme.svelte';

	let installEvent = $state<Event | null>(null);

	$effect(() => {
		const onInstall = (event: Event) => { event.preventDefault(); installEvent = event; };
		window.addEventListener('beforeinstallprompt', onInstall);
		return () => window.removeEventListener('beforeinstallprompt', onInstall);
	});

	async function install() {
		const deferredPrompt = installEvent as (Event & { prompt: () => Promise<void> }) | null;
		if (deferredPrompt) await deferredPrompt.prompt();
	}

	const isIOS = typeof navigator !== 'undefined' && /iphone|ipad/i.test(navigator.userAgent);
	const standalone = typeof window !== 'undefined' && (window.matchMedia('(display-mode: standalone)').matches || (navigator as unknown as { standalone?: boolean }).standalone === true);
</script>

<section class="section">
	<div class="section-head"><h2>Izgled</h2></div>
	<div class="seg" role="radiogroup" aria-label="Tema">
		{#each themeOptions as option}
			<button role="radio" aria-checked={theme.id === option.id} class:active={theme.id === option.id} onclick={() => theme.set(option.id)}>{option.label}</button>
		{/each}
	</div>
	<div class="small ink-2 device-note">Vrijedi za ovaj uređaj.</div>
	{#if !standalone}
		<div class="row tight install">
			{#if installEvent}
				<button class="btn" onclick={install}>Instaliraj aplikaciju</button>
			{:else}
				<div class="small ink-2">{isIOS ? 'Safari: gumb Dijeli, pa „Dodaj na početni zaslon“.' : 'U izborniku preglednika: „Instaliraj aplikaciju“.'}</div>
			{/if}
		</div>
	{/if}
</section>

<style>
	.device-note {
		margin-top: 6px;
	}
	.install {
		margin-top: 12px;
	}
</style>
