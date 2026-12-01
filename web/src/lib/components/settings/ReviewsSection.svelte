<script lang="ts">
	// "Pregledi": when the monthly recap arrives (rule, day, hour; the sheet saves on Spremi).
	import { api, type UserSettings } from '$lib/api';
	import Sheet from '$lib/components/Sheet.svelte';

	let { attempt = 0, onerror = (message: string) => {} }: { attempt?: number; onerror?: (message: string) => void } = $props();

	const HOURS = [7, 12, 17, 20];

	let preferences = $state<UserSettings | null>(null);
	// the sheet edits a copy: Spremi writes it, Odustani and back drop it (one save model, owner 2026-09-24)
	let draft = $state<UserSettings | null>(null);
	let saving = $state(false);

	$effect(() => {
		void attempt;
		api.settings().then((loaded) => (preferences = loaded)).catch((error) => {
			preferences = null;
			onerror((error as Error).message);
		});
	});

	const slotText = (settings: UserSettings | null) =>
		!settings
			? '…'
			: `${settings.recap_rule === 'first' ? '1. u mjesecu' : settings.recap_rule === 'first_workday' ? 'prvi radni dan' : `${settings.recap_day}. u mjesecu`} u ${settings.recap_hour}:00`;

	function open() {
		if (preferences) draft = { ...preferences };
	}

	function change(patch: Partial<UserSettings>) {
		if (draft) draft = { ...draft, ...patch };
	}

	async function save() {
		if (!draft) return;
		saving = true;
		try {
			preferences = await api.setSettings(draft);
			draft = null;
		} catch (error) {
			onerror((error as Error).message);
		} finally {
			saving = false;
		}
	}
</script>

<section class="section flush">
	<div class="section-head"><h2>Pregledi</h2></div>
	<div class="list">
		<button class="item" onclick={open}>
			<div class="grow"><div class="title">Mjesečni pregled</div><div class="sub">Stiže {slotText(preferences)}</div></div>
			<span class="muted">›</span>
		</button>
	</div>
	{#if draft}
		<Sheet title="Mjesečni pregled stiže" onclose={() => (draft = null)}>
			<div class="stack fields">
				<div class="seg" role="radiogroup" aria-label="Dan">
					{#each [['first', '1. u mjesecu'], ['first_workday', 'prvi radni dan'], ['day', 'na dan…']] as [id, label]}
						<button class:active={draft.recap_rule === id} onclick={() => change({ recap_rule: id as UserSettings['recap_rule'] })}>{label}</button>
					{/each}
				</div>
				{#if draft.recap_rule === 'day'}
					<select class="input" value={draft.recap_day} onchange={(event) => change({ recap_day: Number((event.target as HTMLSelectElement).value) })} aria-label="Dan u mjesecu">
						{#each Array.from({ length: 28 }, (_, i) => i + 1) as day}<option value={day}>{day}. u mjesecu</option>{/each}
					</select>
				{/if}
				<div class="seg" role="radiogroup" aria-label="Sat">
					{#each HOURS as hour}<button class:active={draft.recap_hour === hour} onclick={() => change({ recap_hour: hour })}>{hour}:00</button>{/each}
				</div>
				<div class="small ink-2">Stiže {slotText(draft)} po Zagrebu, za prethodni mjesec.{draft.recap_rule === 'first_workday' ? ' Vikendi i hrvatski blagdani se preskaču.' : ''}</div>
				<div class="row tight">
					<button class="btn grow" onclick={() => (draft = null)}>Odustani</button>
					<button class="btn primary grow" onclick={save} disabled={saving}>{saving ? 'Spremam…' : 'Spremi'}</button>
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
