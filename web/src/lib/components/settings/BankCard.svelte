<script lang="ts">
	// One bank connection: its accounts (rename, hide), refresh from the bank, and the consent behind "…";
	// a bank that is not connected yet is one row and "Poveži banku". Renders inside its own hairline
	// block on Postavke, next to the other providers; the sheets live here so they stay inside it.
	import { api, type Account, type Bank } from '$lib/api';
	import { app, latestSyncFailure } from '$lib/app.svelte';
	import { dateFull, stamp, syncFailureText } from '$lib/format';
	import ProviderRow from '$lib/components/ProviderRow.svelte';
	import Sheet from '$lib/components/Sheet.svelte';

	let { bank, attempt = 0, busy = $bindable(''), onerror = (message: string) => {}, onnotice = (message: string) => {} }: {
		bank: Bank;
		attempt?: number;
		busy?: string;
		onerror?: (message: string) => void;
		onnotice?: (message: string) => void;
	} = $props();
	// "consent" plus the bank: with two banks on screen only the tapped button says "Otvaram banku…"
	const consentBusy = $derived(`consent-${bank.bank_id}`);
	const ofBank = (loaded: Account[]) => loaded.filter((account) => account.bank_id === bank.bank_id);

	let accounts = $state<Account[] | null>(null);
	let sheet = $state<'bank-more' | 'bank-help' | 'account' | null>(null);
	let edited = $state<Account | null>(null);
	let editedName = $state('');
	let editedHidden = $state(false);

	$effect(() => {
		void attempt;
		// the list restored from this device can be older than a rename: read again once the server's arrives
		void app.epoch;
		api.accounts().then((loaded) => (accounts = ofBank(loaded))).catch((error) => onerror(error.message));
	});

	const soonest = $derived((accounts ?? []).map((account) => account.consent_valid_until).filter(Boolean).sort()[0] ?? null);
	const days = $derived(soonest ? Math.floor((new Date(soonest).getTime() - Date.now()) / 86400000) : null);
	const failure = $derived(latestSyncFailure(accounts ?? []));
	const needsConsent = $derived(failure?.reason === 'consent');
	const consentDot = $derived(needsConsent ? 'var(--neg)' : days === null ? 'var(--muted)' : days <= 7 ? 'var(--neg)' : days <= 30 ? 'var(--accent)' : 'var(--pos)');

	function accountName(account: Account): string {
		return account.nickname || account.product || `Račun ···${account.iban_masked ?? ''}`;
	}

	async function sync() {
		await app.sync();
		accounts = ofBank(await api.accounts(true));
		const failed = latestSyncFailure(accounts);
		onnotice(app.syncNote || (failed ? syncFailureText(failed) : `Gotovo, podaci od ${stamp(app.lastSynced)}.`));
	}

	async function reauthorize() {
		busy = consentBusy;
		try {
			const { url } = await api.consentStart(bank.bank_id);
			location.href = url;
		} catch (error) {
			onerror((error as Error).message);
			busy = '';
		}
	}

	function editAccount(account: Account) {
		edited = account;
		editedName = account.nickname ?? '';
		editedHidden = account.hidden;
		sheet = 'account';
	}

	async function saveAccount() {
		if (!edited) return;
		busy = 'account';
		try {
			accounts = ofBank(await api.setAccount(edited.account_id, editedName.trim() || null, editedHidden));
			sheet = null;
			edited = null;
		} catch (error) {
			onerror((error as Error).message);
		} finally {
			busy = '';
		}
	}
</script>

{#if accounts === null}
	<ProviderRow bankId={bank.bank_id} name={bank.name} sub="" />
	<div class="skeleton"></div>
{:else if accounts.length === 0}
	<ProviderRow bankId={bank.bank_id} name={bank.name} dot="var(--muted)" sub="nije povezana" />
	<div class="row card-actions">
		<button class="btn primary grow" onclick={reauthorize} disabled={busy !== ''}>{busy === consentBusy ? 'Otvaram banku…' : 'Poveži banku'}</button>
		<button class="btn quiet" onclick={() => (sheet = 'bank-help')} aria-label="Objašnjenje">?</button>
	</div>
{:else}
	<ProviderRow
		bankId={bank.bank_id}
		name={bank.name}
		dot={consentDot}
		sub={`${accounts.length} ${accounts.length === 1 ? 'račun' : 'računa'} · suglasnost do ${dateFull(soonest)}`}
	/>
	{#if failure}<div class="small neg failure" role="status">{syncFailureText(failure)}</div>{/if}
	<div class="list accounts">
		{#each accounts as account (account.account_id)}
			<button class="item" class:dim={account.hidden} onclick={() => editAccount(account)}>
				<div class="grow">
					<div class="title">{accountName(account)}</div>
					<div class="sub">···{account.iban_masked ?? ''}{account.hidden ? ' · skriven' : ''}</div>
				</div>
				<span class="muted">›</span>
			</button>
		{/each}
	</div>
	<div class="row card-actions">
		{#if needsConsent}
			<!-- a pull cannot work without a new consent: that is the one action -->
			<button class="btn primary grow" onclick={reauthorize} disabled={busy !== ''}>{busy === consentBusy ? 'Otvaram banku…' : 'Obnovi suglasnost'}</button>
		{:else}
			<button class="btn primary grow" onclick={sync} disabled={busy !== '' || app.syncing}>{app.syncing ? 'Radi…' : 'Osvježi iz banke'}</button>
		{/if}
		<button class="btn quiet" onclick={() => (sheet = 'bank-more')} aria-label="Još radnji">⋯</button>
	</div>
{/if}

{#if sheet === 'bank-more'}
	<Sheet title={bank.name} onclose={() => (sheet = null)}>
		<div class="list">
			<button class="item" onclick={reauthorize}><div class="grow"><div class="title">Obnovi suglasnost</div><div class="sub">Vrijedi do {dateFull(soonest)}{days !== null ? ` · još ${days} dana` : ''}</div></div><span class="muted">›</span></button>
			{#if bank.bank_id === 'PBZ'}<a class="item" href="https://net.pbz.hr/" target="_blank" rel="noreferrer noopener"><div class="grow"><div class="title">Otvori PBZ</div><div class="sub">net.pbz.hr</div></div><span class="muted">↗</span></a>{/if}
			<button class="item" onclick={() => (sheet = 'bank-help')}><div class="grow"><div class="title">Što suglasnost daje?</div></div><span class="muted">›</span></button>
		</div>
	</Sheet>
{:else if sheet === 'bank-help'}
	<Sheet title="Suglasnost banke" onclose={() => (sheet = null)}>
		<div class="small ink-2 stack">
			<div>Prijava ide na {bank.name}{bank.bank_id === 'PBZ' ? ' (#withKEY ili mToken)' : ''}; aplikacija nikad ne vidi tvoje lozinke.</div>
			<div>Suglasnost vrijedi 180 dana i daje samo čitanje računa i transakcija — nikakva plaćanja.</div>
			<div>Povezuju se samo računi u eurima; računi u drugim valutama se preskaču.</div>
			<div>Računi se vežu uz tvoj Google račun; drugi korisnici vide samo svoje.</div>
			<div>„Osvježi iz banke“ povlači nove transakcije i osvježava brojke, traje minutu-dvije.</div>
		</div>
	</Sheet>
{:else if sheet === 'account' && edited}
	<Sheet title={accountName(edited)} onclose={() => { sheet = null; edited = null; }}>
		<div class="stack fields">
			<label class="field">Naziv računa<input class="input" bind:value={editedName} placeholder={edited.product ?? ''} aria-label="Naziv računa" maxlength="40" /></label>
			<div class="small ink-2">···{edited.iban_masked ?? ''} · {edited.currency ?? ''}{edited.last_synced_at ? ` · osvježeno ${stamp(edited.last_synced_at)}` : ''}</div>
			<label class="row check-row">
				<input type="checkbox" bind:checked={editedHidden} />
				<span class="grow">
					Sakrij račun
					<span class="small ink-2 block">Ne prikazuje se ovdje i ne zbraja se u stanje; transakcije i dalje ulaze u sve brojke.</span>
				</span>
			</label>
			<div class="row tight">
				<button class="btn grow" onclick={() => { sheet = null; edited = null; }}>Odustani</button>
				<button class="btn primary grow" onclick={saveAccount} disabled={busy === 'account'}>{busy === 'account' ? 'Spremam…' : 'Spremi'}</button>
			</div>
		</div>
	</Sheet>
{/if}

<style>
	.card-actions {
		gap: 8px;
		margin-top: 12px;
	}
	.accounts {
		margin: 10px 0 0 56px;
	}
	.failure {
		margin: 6px 0 0 56px;
	}
	.accounts .item {
		min-height: 44px;
	}
	.dim {
		opacity: 0.55;
	}
	.skeleton {
		height: 44px;
		margin-top: 12px;
		border-radius: 8px;
		background: var(--surface-2);
	}
	.fields {
		gap: 10px;
	}
	.check-row {
		align-items: flex-start;
	}
</style>
