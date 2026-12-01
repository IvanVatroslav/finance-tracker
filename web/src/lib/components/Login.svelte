<script lang="ts">
	// Sign-in screen (used only when the service is not behind IAP): Google Identity Services button
	// in redirect mode, always with the account chooser.
	import { api } from '$lib/api';

	let error = $state('');
	let ready = $state(false);

	$effect(() => {
		api
			.config()
			.then((config) => {
				if (!config.google_client_id) {
					error = 'Prijava nije konfigurirana.';
					return;
				}
				const script = document.createElement('script');
				script.src = 'https://accounts.google.com/gsi/client';
				script.async = true;
				script.onload = () => {
					const google = (window as unknown as { google: any }).google;
					google.accounts.id.initialize({
						client_id: config.google_client_id,
						ux_mode: 'redirect',
						login_uri: `${location.origin}/api/auth/google`,
						auto_select: false,
						itp_support: true
					});
					google.accounts.id.renderButton(document.getElementById('gbtn'), { theme: 'outline', size: 'large', shape: 'pill', text: 'signin_with', locale: 'hr', width: 280 });
					google.accounts.id.disableAutoSelect();
					ready = true;
				};
				script.onerror = () => (error = 'Google prijava se ne može učitati.');
				document.head.appendChild(script);
			})
			.catch((caught) => (error = caught.message));
	});
</script>

<div class="login">
	<img src="/icon.svg" alt="" width="72" height="72" class="logo" />
	<h1>Financier</h1>
	<p class="ink-2">Osobne financije. Prijavi se Google računom koji ima pristup.</p>
	<div id="gbtn" class="google-button"></div>
	{#if !ready && !error}<div class="muted small">Učitavam prijavu…</div>{/if}
	{#if error}<div class="neg small">{error}</div>{/if}
</div>

<style>
	.logo {
		border-radius: 18px;
	}
	.google-button {
		min-height: 44px;
	}
</style>
