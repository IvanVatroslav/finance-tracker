<script lang="ts">
	// Analiza › Stanje, like Wealthy Exile (owner 2026-09-23): every bank pull is a snapshot (the
	// daily 06:00 run and each Osvježi); pick two and see what changed, how fast, where the money
	// went and what the market did on its own.
	import { api, type Snapshot, type SnapshotDiff } from '$lib/api';
	import { app } from '$lib/app.svelte';
	import { money, signed, categoryLabel, dateShort } from '$lib/format';
	import CategoryIcon from './CategoryIcon.svelte';
	import ErrorLine from './ErrorLine.svelte';

	type Granularity = 'all' | 'day' | 'week' | 'month';
	let granularity = $state<Granularity>('all');
	let list = $state<Snapshot[]>([]);
	let isLoaded = $state(false);
	let from = $state('');
	let to = $state('');
	let result = $state<SnapshotDiff | null>(null);
	let error = $state('');

	// "22.9. 16:26", the app's own date with the time the pull ran
	const when = (iso: string) => {
		const takenAt = new Date(iso);
		const day = `${takenAt.getFullYear()}-${String(takenAt.getMonth() + 1).padStart(2, '0')}-${String(takenAt.getDate()).padStart(2, '0')}`;
		return `${dateShort(day)} ${takenAt.toLocaleTimeString('hr-HR', { hour: '2-digit', minute: '2-digit' })}`;
	};

	function load() {
		error = '';
		api.snapshots(granularity)
			.then((snapshots) => {
				list = snapshots;
				isLoaded = true;
				// newest against the one before it: "what happened since the last look"
				to = snapshots[0]?.taken_at ?? '';
				from = snapshots[1]?.taken_at ?? '';
			})
			.catch((failure) => (error = failure.message));
	}
	$effect(() => {
		void granularity;
		load();
	});
	// a finished Osvježi is a new snapshot
	let wasSyncing = false;
	$effect(() => {
		if (wasSyncing && !app.syncing) load();
		wasSyncing = app.syncing;
	});
	$effect(() => {
		if (!from || !to || from === to) {
			result = null;
			return;
		}
		api.snapshotDiff(from, to).then((diff) => (result = diff)).catch((failure) => (error = failure.message));
	});
	const perHour = $derived(result?.per_hour ?? null);
	const max = $derived(Math.max(1, ...list.map((snapshot) => snapshot.total)));
	const min = $derived(Math.min(...list.map((snapshot) => snapshot.total)));
	// the line, oldest left; a flat history still shows as a line in the middle
	const points = $derived.by(() => {
		const oldestFirst = [...list].reverse();
		const span = max - min || 1;
		return oldestFirst.map((snapshot, i) => ({ snapshot, x: oldestFirst.length > 1 ? (i / (oldestFirst.length - 1)) * 100 : 50, y: max === min ? 50 : 90 - ((snapshot.total - min) / span) * 80 }));
	});
</script>

<section class="section">
	<!-- a failed first load: the error alone, no heading over nothing -->
	{#if !error || isLoaded}
	<div class="section-head">
		<h2>Snimke <span class="small ink-2 aside">· računi + broker</span></h2>
		<!-- a choice of spacing means nothing before there are two snapshots (UX review 6) -->
		{#if granularity !== 'all' || list.length >= 2}
		<div class="seg" role="tablist" aria-label="Granularnost snimki">
			{#each [['all', 'Sve'], ['day', 'Dan'], ['week', 'Tjedan'], ['month', 'Mjesec']] as [id, label]}
				<button class:active={granularity === id} onclick={() => (granularity = id as Granularity)}>{label}</button>
			{/each}
		</div>
		{/if}
	</div>
	{/if}
	{#if error}
		<ErrorLine message={error} onretry={load} />
	{:else if !isLoaded}
		<!-- nothing to claim yet: "two snapshots needed" would be a guess -->
	{:else if list.length < 2}
		<p class="ink-2">Treba barem dvije snimke. Nova nastaje svako jutro u 6:00 i kad osvježiš.</p>
		<button class="btn quiet flush small" onclick={() => app.sync()} disabled={app.syncing}>{app.syncing ? app.syncNote || 'Osvježavam…' : 'Osvježi'}</button>
	{:else}
	<div class="plot">
		<svg class="line" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
			<polyline points={points.map((point) => `${point.x},${point.y}`).join(' ')} fill="none" stroke="currentColor" stroke-width="1.5" vector-effect="non-scaling-stroke" />
		</svg>
		<div class="dots">
			{#each points as point (point.snapshot.taken_at)}
				<button class="dot" class:on={point.snapshot.taken_at === from || point.snapshot.taken_at === to} style="left:{point.x}%;top:{point.y}%" aria-label="Snimka {when(point.snapshot.taken_at)}, {money(point.snapshot.total)}" onclick={() => { if (point.snapshot.taken_at > to) { from = to; to = point.snapshot.taken_at; } else from = point.snapshot.taken_at; }}></button>
			{/each}
		</div>
	</div>
	<div class="row xs muted ends"><span>{when(list[list.length - 1].taken_at)}</span><span>{when(list[0].taken_at)}</span></div>

	<div class="stack pickers">
		<label class="field">Od
			<select class="input" bind:value={from} aria-label="Od snimke">
				{#each list as snapshot}<option value={snapshot.taken_at}>{when(snapshot.taken_at)} · {money(snapshot.total)}</option>{/each}
			</select>
		</label>
		<label class="field">Do
			<select class="input" bind:value={to} aria-label="Do snimke">
				{#each list as snapshot}<option value={snapshot.taken_at}>{when(snapshot.taken_at)} · {money(snapshot.total)}</option>{/each}
			</select>
		</label>
	</div>
	<div class="row small ink-2 summary">
		<span>{list.length} snimki · svaki dan u 6:00 i kad osvježiš</span>
		<button class="btn quiet flush small" onclick={() => app.sync()} disabled={app.syncing}>{app.syncing ? app.syncNote || 'Osvježavam…' : 'Osvježi'}</button>
	</div>
	{/if}
</section>

{#if result}
	<section class="section">
		<div class="small ink-2">{when(result.from)} → {when(result.to)} · {Math.round(result.hours)} h</div>
		<div class="big num" class:pos={result.change > 0} class:neg={result.change < 0}>{signed(result.change)}</div>
		<div class="small ink-2">{#if result.per_day !== null}{signed(result.per_day)} po danu · {perHour !== null ? `${perHour > 0 ? '+' : ''}${perHour.toLocaleString('hr-HR', { maximumFractionDigits: 2 })} €` : ''} po satu{/if}</div>
		<div class="list result">
			<div class="item plain"><div class="grow"><div class="title">Ušlo</div><div class="sub">plaće, povrati, uplate</div></div><div class="amount" class:pos={result.income > 0}>{result.income ? signed(result.income) : money(0)}</div></div>
			<div class="item plain"><div class="grow"><div class="title">Otišlo</div><div class="sub">potrošnja, neto od povrata</div></div><div class="amount" class:neg={result.spend > 0}>{result.spend ? signed(-result.spend) : money(0)}</div></div>
			{#if result.deposits}
				<div class="item plain"><div class="grow"><div class="title">Uplaćeno u broker</div><div class="sub">s računa na broker, nije potrošnja</div></div><div class="amount">{money(result.deposits)}</div></div>
			{/if}
			{#if result.invested_untracked}
				<div class="item plain"><div class="grow"><div class="title">Uloženo izvan praćenja</div><div class="sub">npr. Revolut ulaganja: vrijednost se ne vidi, pa nije u stanju</div></div><div class="amount">{signed(-result.invested_untracked)}</div></div>
			{/if}
			<div class="item plain">
				<div class="grow"><div class="title">Tržište</div><div class="sub">{result.market === null ? 'broker nije bio povezan na obje snimke' : 'promjena brokera bez tvojih uplata'}</div></div>
				<div class="amount" class:pos={(result.market ?? 0) > 0} class:neg={(result.market ?? 0) < 0}>{result.market === null ? '–' : signed(result.market)}</div>
			</div>
		</div>
		<p class="xs ink-2 footnote">Banka daje datum, ne sat: broje se plaćanja od {result.days.from.slice(8)}.{result.days.from.slice(5, 7)}. (bez tog dana) do {result.days.to.slice(8)}.{result.days.to.slice(5, 7)}. Iznos po satu je prosjek razdoblja.</p>
	</section>

	{#if result.categories.length}
		<section class="section">
			<div class="section-head"><h2>Po kategorijama</h2></div>
			<div class="list">
				{#each result.categories as category (category.category_id)}
					<div class="item plain">
						<div class="grow"><div class="title"><CategoryIcon id={category.category_id} /> {categoryLabel(category.category_id)}</div></div>
						<div class="amount">{#if category.income > 0}<span class="pos">+{money(category.income)}</span>{' '}{/if}{#if category.spend !== 0}<span>{signed(-category.spend)}</span>{/if}</div>
					</div>
				{/each}
			</div>
		</section>
	{/if}
	{#if result.merchants.length}
		<section class="section">
			<div class="section-head"><h2>Trgovci</h2></div>
			<div class="list">
				{#each result.merchants as merchant}
					<div class="item plain"><div class="grow"><div class="title">{merchant.name}</div></div><div class="amount">{money(merchant.spend)}</div></div>
				{/each}
			</div>
		</section>
	{/if}
{/if}

<style>
	/* the end dots sit inside the column, not half over its edge */
	.plot {
		padding: 0 14px;
	}
	.line {
		width: 100%;
		height: 120px;
		display: block;
		color: var(--accent);
	}
	.dots {
		position: relative;
		height: 120px;
		margin-top: -120px;
	}
	.dot {
		position: absolute;
		width: 28px;
		height: 28px;
		margin: -14px 0 0 -14px;
		border: 0;
		background: none;
		cursor: pointer;
		padding: 0;
	}
	.dot::after {
		content: '';
		position: absolute;
		inset: 9px;
		border-radius: 50%;
		background: var(--surface-2);
		border: 2px solid var(--accent);
	}
	.dot.on::after {
		background: var(--accent);
	}
	label select {
		margin-top: 4px;
	}
	.aside {
		font-weight: 400;
		text-transform: none;
		letter-spacing: 0;
	}
	.ends {
		justify-content: space-between;
	}
	.pickers {
		margin-top: 10px;
	}
	.summary {
		justify-content: space-between;
		margin-top: 6px;
	}
	.result {
		margin-top: 10px;
	}
</style>
