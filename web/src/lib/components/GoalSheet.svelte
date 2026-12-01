<script lang="ts">
	// Bottom sheet for one savings goal: name, amount on top of today's net worth, the month it is
	// due. While typing it says what that takes a month next to what the last 3 months saved.
	import { api, ApiError, type Goal, type Goals } from '$lib/api';
	import { money, monthLong } from '$lib/format';
	import Sheet from './Sheet.svelte';
	import ErrorLine from './ErrorLine.svelte';

	let { goal = null, pace = null, onclose = () => {}, onsaved = () => {} }: {
		goal?: Goal | null;
		/** income minus spending, average of the last 3 full months */
		pace?: number | null;
		onclose?: () => void;
		onsaved?: (goals: Goals) => void;
	} = $props();

	const DAYS_PER_MONTH = 365.25 / 12;
	const lastDay = (year: number, month: number) => {
		const date = new Date(year, month + 1, 0);
		return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
	};
	const now = new Date();
	// this month up to three years ahead; the deadline is the month's last day
	const months = Array.from({ length: 37 }, (_, i) => lastDay(now.getFullYear(), now.getMonth() + i));

	// svelte-ignore state_referenced_locally the form copies the prop once; typing must not follow it
	let name = $state(goal?.name ?? '');
	// svelte-ignore state_referenced_locally
	let amount = $state(goal ? String(goal.target_amount) : '');
	// svelte-ignore state_referenced_locally
	let deadline = $state(goal?.deadline ?? months[12]);
	let saving = $state(false);
	let error = $state('');
	let first = $state<HTMLInputElement | null>(null);
	$effect(() => {
		if (!goal) first?.focus();
	});

	// "5.000" is how a goal is said here, so a dot before three digits is a thousands separator
	const parseAmount = (text: string) => {
		const compact = text.replace(/\s/g, '');
		return Number(/^\d{1,3}(\.\d{3})+(,\d*)?$/.test(compact) ? compact.replace(/\./g, '').replace(',', '.') : compact.replace(',', '.'));
	};
	const value = $derived(parseAmount(String(amount)));
	const needed = $derived.by(() => {
		if (!(value > 0)) return null;
		const left = value - (goal?.saved ?? 0);
		if (left <= 0) return 0;
		// whole days, as the server counts them, so the sheet and the row say the same number
		const [year, month, day] = deadline.split('-').map(Number);
		const days = Math.round((new Date(year, month - 1, day).getTime() - new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()) / 86400000);
		return left / Math.max(days / DAYS_PER_MONTH, 1);
	});

	async function save() {
		if (!(value > 0)) {
			error = 'Upiši iznos u eurima.';
			return;
		}
		saving = true;
		error = '';
		const body = { name: name.trim() || 'Cilj', target_amount: Math.round(value * 100) / 100, deadline };
		try {
			onsaved(goal ? await api.updateGoal(goal.goal_id, body) : await api.addGoal(body));
		} catch (caught) {
			error = caught instanceof ApiError && caught.status === 409 ? 'Cilj se ne može spremiti: još nema stanja računa ili već imaš 20 ciljeva.' : (caught as Error).message;
		} finally {
			saving = false;
		}
	}
	async function remove() {
		if (!goal) return;
		saving = true;
		try {
			onsaved(await api.deleteGoal(goal.goal_id));
		} catch (caught) {
			error = (caught as Error).message;
		} finally {
			saving = false;
		}
	}
</script>

<Sheet title={goal ? 'Cilj' : 'Novi cilj'} {onclose}>
	<div class="small ink-2 sheet-intro">
		{#if goal}Mjeri se od {money(goal.baseline)}, stanja na dan kad je cilj postavljen.{:else}Koliko želiš imati više nego danas (računi + broker), i do kada.{/if}
	</div>
	{#if error}<ErrorLine message={error} />{/if}
	<div class="stack">
		<label class="field">Za što<input class="input" bind:this={first} bind:value={name} maxlength="40" placeholder="npr. Ljetovanje" aria-label="Naziv" /></label>
		<label class="field">Koliko više, u €<input class="input num" bind:value={amount} inputmode="decimal" placeholder="npr. 5.000" aria-label="Iznos" onkeydown={(event) => event.key === 'Enter' && save()} /></label>
		<label class="field">Do kada
		<select class="input" bind:value={deadline} aria-label="Rok">
			{#if goal && !months.includes(goal.deadline)}<option value={goal.deadline}>do kraja: {monthLong(goal.deadline)}</option>{/if}
			{#each months as monthEnd}<option value={monthEnd}>do kraja: {monthLong(monthEnd)}</option>{/each}
		</select>
		</label>
		<div class="small ink-2 hint">
			{#if needed !== null && needed > 0}Treba {money(needed)} mjesečno{#if pace !== null}{' · '}zadnja 3 mj. u prosjeku {money(pace)}{/if}.{:else if needed === 0}Već ostvareno.{:else}&nbsp;{/if}
		</div>
		<div class="row tight">
			<button class="btn grow" onclick={onclose}>Odustani</button>
			<button class="btn primary grow" onclick={save} disabled={saving}>{saving ? 'Spremam…' : 'Spremi'}</button>
		</div>
		{#if goal}<button class="btn quiet" onclick={remove} disabled={saving}>Ukloni cilj</button>{/if}
	</div>
</Sheet>

<style>
	.hint {
		min-height: 1.45em;
	}
</style>
