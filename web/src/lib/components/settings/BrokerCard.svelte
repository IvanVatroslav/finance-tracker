<script lang="ts">
	// The Trading 212 connection: portfolio at a glance, connect with an API key, disconnect behind "…".
	// Renders inside its own hairline block on Postavke, next to the other provider; the sheets live
	// here so they stay inside it.
	import { api, type Investments } from '$lib/api';
	import { money, stamp } from '$lib/format';
	import ProviderRow from '$lib/components/ProviderRow.svelte';
	import Sheet from '$lib/components/Sheet.svelte';

	let { attempt = 0, busy = $bindable(''), onerror = (message: string) => {}, onnotice = (message: string) => {} }: {
		attempt?: number;
		busy?: string;
		onerror?: (message: string) => void;
		onnotice?: (message: string) => void;
	} = $props();

	let investments = $state<Investments | null>(null);
	let sheet = $state<'broker-more' | 'broker-help' | 'broker-connect' | null>(null);
	let brokerKey = $state('');
	let brokerSecret = $state('');

	$effect(() => {
		void attempt;
		// a failed read stays unknown (grey), never "nije povezan", as the bank card does
		api.investments().then((loaded) => (investments = loaded)).catch((error) => {
			investments = null;
			onerror(error.message);
		});
	});

	async function connectBroker() {
		busy = 'broker';
		try {
			await api.brokerConnect(brokerKey.trim(), brokerSecret.trim());
			brokerKey = '';
			brokerSecret = '';
			sheet = null;
			onnotice('Trading 212 je povezan, prvi podaci stižu za minutu.');
			investments = await api.investments();
		} catch (error) {
			onerror((error as Error).message);
		} finally {
			busy = '';
		}
	}

	async function disconnectBroker() {
		busy = 'broker';
		try {
			await api.brokerDisconnect();
			investments = await api.investments();
			sheet = null;
			onnotice('Trading 212 je odspojen, ključ je uništen.');
		} catch (error) {
			onerror((error as Error).message);
		} finally {
			busy = '';
		}
	}
</script>

{#if investments === null}
	<ProviderRow monogram="212" name="Trading 212" sub="" />
	<div class="skeleton"></div>
{:else if investments.connected}
	<ProviderRow
		monogram="212"
		name="Trading 212"
		dot="var(--pos)"
		sub={investments.total_value != null ? `${money(investments.total_value)} · ${investments.positions_count} pozicija · ${stamp(investments.as_of)}` : 'povezano, prvi podaci stižu za minutu'}
	/>
	<div class="row card-actions">
		<a class="btn grow" href="/investments">Otvori Ulaganja</a>
		<button class="btn quiet" onclick={() => (sheet = 'broker-more')} aria-label="Još radnji">⋯</button>
	</div>
{:else}
	<ProviderRow monogram="212" name="Trading 212" dot="var(--muted)" sub="nije povezan" />
	<div class="row card-actions">
		<button class="btn grow" onclick={() => (sheet = 'broker-connect')}>Poveži</button>
		<button class="btn quiet" onclick={() => (sheet = 'broker-help')} aria-label="Objašnjenje">?</button>
	</div>
{/if}

{#if sheet === 'broker-more'}
	<Sheet title="Trading 212" onclose={() => (sheet = null)}>
		<div class="list">
			<!-- replaces the sheet's history entry: back from Ulaganja lands on Postavke, not on a closed sheet -->
			<a class="item" href="/investments" data-sveltekit-replacestate><div class="grow"><div class="title">Otvori Ulaganja</div><div class="sub">{investments?.positions_count ?? 0} pozicija · zadnji podaci {stamp(investments?.as_of)}</div></div><span class="muted">›</span></a>
			<a class="item" href="https://app.trading212.com/" target="_blank" rel="noreferrer noopener"><div class="grow"><div class="title">Otvori Trading 212</div><div class="sub">app.trading212.com</div></div><span class="muted">↗</span></a>
			<button class="item" onclick={() => (sheet = 'broker-help')}><div class="grow"><div class="title">Kako se radi ključ?</div></div><span class="muted">›</span></button>
			<button class="item" onclick={disconnectBroker} disabled={busy === 'broker'}><div class="grow"><div class="title neg">{busy === 'broker' ? 'Odspajam…' : 'Odspoji'}</div><div class="sub">Uništi ključ i obriši spremljene snimke portfelja</div></div></button>
		</div>
	</Sheet>
{:else if sheet === 'broker-help'}
	<Sheet title="Trading 212 ključ" onclose={() => (sheet = null)}>
		<div class="small ink-2 stack">
			<div><b>Prvo prebaci račun na Invest ili Stocks ISA</b> (gore lijevo u aplikaciji). Na Crypto i SIPP računu Settings uopće nema API sekciju.</div>
			<div>Zatim: Settings › API (beta) › Generate API key, označi samo prava za čitanje (account data, portfolio, history).</div>
			<div>Dobiješ API key i API secret; secret se prikazuje samo taj jedan put.</div>
			<div>Ključ spremamo šifrirano u tvoj vlastiti trezor; aplikacija ga poslije ne može pročitati, samo dnevni posao koji povlači stanje.</div>
			<a class="btn" href="https://app.trading212.com/" target="_blank" rel="noreferrer noopener">Otvori Trading 212 ↗</a>
		</div>
	</Sheet>
{:else if sheet === 'broker-connect'}
	<Sheet title="Poveži Trading 212" onclose={() => (sheet = null)}>
		<div class="stack">
			<div class="small ink-2">Ključ se radi na app.trading212.com, na Invest ili Stocks ISA računu.</div>
			<label class="field">API key<input class="input" type="password" bind:value={brokerKey} aria-label="Trading 212 API key" autocomplete="off" spellcheck="false" /></label>
			<label class="field">API secret, ako ga je bilo<input class="input" type="password" bind:value={brokerSecret} aria-label="Trading 212 API secret" autocomplete="off" spellcheck="false" /></label>
			<button class="btn quiet" onclick={() => (sheet = 'broker-help')}>Kako se radi ključ?</button>
			<div class="row tight">
				<button class="btn grow" onclick={() => { sheet = null; brokerKey = ''; brokerSecret = ''; }}>Odustani</button>
				<button class="btn primary grow" onclick={connectBroker} disabled={busy === 'broker' || brokerKey.trim().length < 8}>{busy === 'broker' ? 'Povezujem…' : 'Poveži'}</button>
			</div>
		</div>
	</Sheet>
{/if}

<style>
	.card-actions {
		gap: 8px;
		margin-top: 12px;
	}
	.skeleton {
		height: 44px;
		margin-top: 12px;
		border-radius: 8px;
		background: var(--surface-2);
	}
</style>
