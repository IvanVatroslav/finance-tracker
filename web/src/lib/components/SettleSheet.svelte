<script lang="ts">
	// Keks money friends sent back, grouped under the bill it most likely paid. Every payment
	// has its own tick, all on: untick what does not belong ("Cres" is a trip), then Spremi.
	// Ticked ones net against that bill instead of Osobe, unticked ones stay in Osobe for good
	// (owner, 2026-09-22). One bill at a time, newest first.
	import { api, type SettlementGroup } from '$lib/api';
	import { money, dateShort, categoryLabel } from '$lib/format';
	import Sheet from './Sheet.svelte';
	import ErrorLine from './ErrorLine.svelte';

	let { groups = $bindable([] as SettlementGroup[]), onclose = () => {}, onchanged = () => {} }: {
		groups: SettlementGroup[];
		onclose?: () => void;
		onchanged?: () => void;
	} = $props();
	let busy = $state(false);
	let error = $state('');
	let off = $state<Set<string>>(new Set());
	const group = $derived(groups[0] ?? null);
	const back = $derived(group ? group.credits.filter((credit) => !off.has(credit.transaction_id)).reduce((total, credit) => total + credit.amount, 0) : 0);

	function toggle(id: string) {
		const next = new Set(off);
		if (next.has(id)) next.delete(id);
		else next.add(id);
		off = next;
	}

	async function save(none = false) {
		if (!group) return;
		busy = true;
		error = '';
		const yes = none ? [] : group.credits.filter((credit) => !off.has(credit.transaction_id)).map((credit) => credit.transaction_id);
		const no = group.credits.map((credit) => credit.transaction_id).filter((id) => !yes.includes(id));
		try {
			let left = groups;
			if (yes.length) left = await api.settle(group.bill.transaction_id, yes);
			if (no.length) left = await api.settle(null, no);
			groups = left;
			off = new Set();
			onchanged();
			if (!groups.length) onclose();
		} catch (caught) {
			error = (caught as Error).message;
		} finally {
			busy = false;
		}
	}
</script>

<Sheet title="Keks: je li ovo vraćeno za račun?" {onclose}>
	{#if error}<ErrorLine message={error} />{/if}
	{#if group}
		<div class="small ink-2">Još {groups.length} {groups.length === 1 ? 'račun' : 'računa'} za provjeru</div>
		<div class="bill">
			<div class="row tight">
				<div class="grow title">{group.bill.merchant_display ?? '—'}</div>
				<div class="amount num">{money(group.bill.spend, true)}</div>
			</div>
			<div class="small ink-2">{dateShort(group.bill.booking_date)} · {categoryLabel(group.bill.category_id)} · platio si ti</div>
		</div>
		<div class="list">
			{#each group.credits as credit (credit.transaction_id)}
				<label class="item credit">
					<input type="checkbox" checked={!off.has(credit.transaction_id)} onchange={() => toggle(credit.transaction_id)} />
					<div class="grow"><div class="title">{credit.sender ?? 'Keks'}</div><div class="sub">{dateShort(credit.booking_date)}{#if credit.note}{' · '}„{credit.note}“{/if}</div></div>
					<div class="amount" class:pos={!off.has(credit.transaction_id)} class:muted={off.has(credit.transaction_id)}>+{money(credit.amount, true)}</div>
				</label>
			{/each}
		</div>
		<div class="small ink-2 explain">
			{#if back > 0}{categoryLabel(group.bill.category_id)} se smanjuje za {money(back, true)}, tvoj dio računa je {money(group.bill.spend - back, true)}.{:else}Ništa od ovoga nije za taj račun: uplate ostaju u Osobama.{/if}
		</div>
		<div class="row tight">
			<button class="btn primary grow" onclick={() => save()} disabled={busy}>Spremi</button>
			<button class="btn quiet" onclick={() => save(true)} disabled={busy}>Ništa od ovoga</button>
		</div>
	{/if}
</Sheet>

<style>
	.bill {
		margin: 8px 0 4px;
	}
	.bill .title {
		font-weight: 600;
	}
	.bill .amount {
		font-weight: 600;
	}
	.credit {
		min-height: 48px;
	}
	.credit input {
		width: 20px;
		height: 20px;
		accent-color: var(--accent);
		flex: 0 0 auto;
	}
	.explain {
		margin: 8px 0 12px;
	}
</style>
