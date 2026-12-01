<script lang="ts">
	// Analysis, GCP-billing style but with one row of controls: a period (presets and custom dates
	// live in a sheet, granularity follows the span unless overridden there) and the measure.
	// Grouping is a tab row on the table, where it applies. Default: this month.
	// "po trgovcu" is also where Trgovci went (2026-09-24); its recurring charges went to Neobično.
	import { api, type Analysis, type BalanceSeries, type Granularity, type GroupBy, Latest } from '$lib/api';
	import CategoryIcon from '$lib/components/CategoryIcon.svelte';
	import BalanceSeriesChart from '$lib/components/BalanceSeries.svelte';
	import SnapshotPanel from '$lib/components/SnapshotPanel.svelte';
	import { money, percent, signed, spendDeltaTone, categoryLabel, localIsoDate, dateShort, transactionCount, monthGenitive, baselineLabel } from '$lib/format';
	import { refundsTotal } from '$lib/spending';
	import { tick } from 'svelte';
	import { goto } from '$app/navigation';
	import { app } from '$lib/app.svelte';
	import { page } from '$app/state';
	import StackedColumns from '$lib/components/StackedColumns.svelte';
	import CalendarHeatmap from '$lib/components/CalendarHeatmap.svelte';
	import Totals from '$lib/components/Totals.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';
	import Sheet from '$lib/components/Sheet.svelte';

	type Preset = { id: string; label: string; range: () => [Date, Date] };
	type Measure = 'spend' | 'income' | 'net' | 'balance';
	const today = new Date();
	const startOfMonth = (date: Date) => new Date(date.getFullYear(), date.getMonth(), 1);
	const endOfMonth = (date: Date) => new Date(date.getFullYear(), date.getMonth() + 1, 0);
	const monthsAgo = (count: number) => new Date(today.getFullYear(), today.getMonth() - count, 1);
	const presets: Preset[] = [
		// whole months (UX review 2, top 6): the current one runs to its last day, the hero says "do danas"
		{ id: 'month', label: 'Ovaj mjesec', range: () => [startOfMonth(today), endOfMonth(today)] },
		{ id: 'prev', label: 'Prošli mjesec', range: () => [monthsAgo(1), endOfMonth(monthsAgo(1))] },
		{ id: '3m', label: 'Zadnja 3 mjeseca', range: () => [monthsAgo(2), endOfMonth(today)] },
		{ id: '6m', label: 'Zadnjih 6 mjeseci', range: () => [monthsAgo(5), endOfMonth(today)] },
		{ id: '12m', label: 'Zadnjih 12 mjeseci', range: () => [monthsAgo(11), endOfMonth(today)] },
		{ id: 'year', label: 'Ova godina', range: () => [new Date(today.getFullYear(), 0, 1), endOfMonth(today)] },
		{ id: 'prevyear', label: 'Prošla godina', range: () => [new Date(today.getFullYear() - 1, 0, 1), new Date(today.getFullYear() - 1, 11, 31)] }
	];

	let preset = $state(page.url.searchParams.get('preset') ?? 'month');
	let from = $state(page.url.searchParams.get('from') ?? '');
	let to = $state(page.url.searchParams.get('to') ?? '');
	let granularityChoice = $state<Granularity | 'auto'>((page.url.searchParams.get('g') as Granularity) ?? 'auto');
	let groupBy = $state<GroupBy>((page.url.searchParams.get('by') as GroupBy) ?? 'category');
	let measure = $state<Measure>((page.url.searchParams.get('m') as Measure) ?? 'spend');
	let picking = $state(false);
	let data = $state<Analysis | null>(null);
	// a second period next to the first (Up next 5): the API's own previous span, a year back, or dates
	type Compare = 'none' | 'prev' | 'year' | 'custom';
	let compare = $state<Compare>((page.url.searchParams.get('cmp') as Compare) ?? 'none');
	let compareFrom = $state(page.url.searchParams.get('cfrom') ?? '');
	let compareTo = $state(page.url.searchParams.get('cto') ?? '');
	let comparing = $state(false);
	let compareData = $state<Analysis | null>(null);
	const shiftYear = (iso: string) => `${Number(iso.slice(0, 4)) - 1}${iso.slice(4)}`;
	const compareRange = $derived.by((): [string, string] | null => {
		if (compare === 'none' || !data) return null;
		if (compare === 'prev') return [data.prev_from, data.prev_to];
		if (compare === 'year') return [shiftYear(from), shiftYear(to)];
		return compareFrom && compareTo && compareFrom <= compareTo ? [compareFrom, compareTo] : null;
	});
	const compareLabel = $derived(compare === 'prev' ? 'Prethodno razdoblje' : compare === 'year' ? 'Godinu prije' : compare === 'custom' && compareRange ? `${dateShort(compareRange[0])} do ${dateShort(compareRange[1])}` : 'Usporedi');
	// a whole calendar month reads "u srpnju" (as on Pregled), any other span by its dates
	const wholeMonth = (from: string, to: string) => from.slice(8) === '01' && to.slice(0, 7) === from.slice(0, 7) && Number(to.slice(8)) === new Date(Number(to.slice(0, 4)), Number(to.slice(5, 7)), 0).getDate();
	// a running month compares with the same days of the month before: "do 22. kolovoza", as Pregled says
	const spanThan = (from: string, to: string) =>
		wholeMonth(from, to) ? `u ${monthGenitive(from).replace(/a$/, 'u')}` : from.slice(8) === '01' && to.slice(0, 7) === from.slice(0, 7) ? `do ${Number(to.slice(8))}. ${monthGenitive(to)}` : `od ${dateShort(from)} do ${dateShort(to)}`;
	// column heads: the dates themselves, short enough for four columns on a phone
	const columnHead = (start: string, end: string) => {
		const shownEnd = end > localIsoDate(today) ? localIsoDate(today) : end;
		return start.slice(0, 7) === shownEnd.slice(0, 7) ? `${Number(start.slice(8))}.–${dateShort(shownEnd)}` : `${dateShort(start)}–${dateShort(shownEnd)}`;
	};
	// "Pokušaj ponovno" reruns every read of the screen
	let retries = $state(0);
	$effect(() => {
		void [app.epoch, retries];
		const range = compareRange;
		if (!range) {
			compareData = null;
			return;
		}
		api.analysis({ from: range[0], to: range[1], granularity, group_by: groupBy, top: 8 }).then((analysis) => (compareData = analysis)).catch((failure) => {
			// without it the plain table shows under a comparison chip: say why
			compareData = null;
			error = failure.message;
			console.error('comparison period load failed', failure);
		});
	});
	const compareBy = $derived(new Map((compareData?.groups ?? []).map((group) => [group.key, group.total])));
	// the table lists every group either period has; a group missing on one side is 0 there
	const compareRows = $derived.by(() => {
		if (!data || !compareData) return [];
		const other = compareData;
		const keys = [...new Set([...data.groups.map((group) => group.key), ...other.groups.map((group) => group.key)])];
		const current = new Map(data.groups.map((group) => [group.key, group]));
		return keys
			.map((key) => ({ key, label: current.get(key)?.label ?? other.groups.find((group) => group.key === key)?.label ?? null, total: current.get(key)?.total ?? 0, compareTotal: compareBy.get(key) ?? 0 }))
			.filter((row) => row.total > 0 || row.compareTotal > 0)
			.sort((a, b) => Math.max(b.total, b.compareTotal) - Math.max(a.total, a.compareTotal))
			.slice(0, 40);
	});
	let balance = $state<BalanceSeries | null>(null);
	$effect(() => {
		void [app.epoch, retries];
		if (measure !== 'balance' || !from || !to) return;
		api.balanceSeries({ from, to }).then((loadedBalance) => (balance = loadedBalance)).catch((failure) => {
			balance = null;
			error = failure.message;
			console.error('balance series load failed', failure);
		});
	});
	let loading = $state(false);
	let error = $state('');
	const latest = new Latest();

	function applyPreset(id: string) {
		const chosen = presets.find((presetOption) => presetOption.id === id);
		if (!chosen) return;
		preset = id;
		const [start, end] = chosen.range();
		from = localIsoDate(start);
		to = localIsoDate(end);
		picking = false;
	}
	// svelte-ignore state_referenced_locally a first visit without a range starts from the preset, once
	if (!from || !to) applyPreset(preset);

	// days -> the granularity a person would pick: up to 6 weeks by day, up to ~6 months by week
	const spanDays = $derived(from && to ? Math.round((new Date(to).getTime() - new Date(from).getTime()) / 86400000) + 1 : 0);
	const granularity = $derived<Granularity>(granularityChoice !== 'auto' ? granularityChoice : spanDays <= 45 ? 'day' : spanDays <= 190 ? 'week' : 'month');
	const periodLabel = $derived(preset === 'custom' ? `${dateShort(from)} do ${dateShort(to)}` : (presets.find((presetOption) => presetOption.id === preset)?.label ?? ''));

	$effect(() => {
		void [app.epoch, retries];
		if (!from || !to) return;
		const ticket = latest.next();
		loading = true;
		error = '';
		api
			.analysis({ from, to, granularity, group_by: groupBy, top: 8 })
			.then((analysis) => latest.is(ticket) && (data = analysis))
			.catch((failure) => {
				if (!latest.is(ticket)) return;
				// the previous period's figures must never stand under the new period's label
				data = null;
				error = failure.message;
			})
			.finally(() => latest.is(ticket) && (loading = false));
	});

	const labelFor = (group: { key: string; label: string | null }) => (groupBy === 'category' ? categoryLabel(group.key) : (group.label ?? group.key));
	function openGroup(key: string) {
		if (groupBy === 'category') goto(`/transactions?category=${encodeURIComponent(key)}&month=${to.slice(0, 7)}&visit=1`);
		else if (groupBy === 'merchant') goto(`/transactions?merchant=${encodeURIComponent(key)}&month=${to.slice(0, 7)}&all=1&visit=1`);
	}

	// the "ponavljajuće" mark on a merchant row; the list itself is Neobično's Pretplate section
	let recurringKeys = $state(new Set<string>());
	$effect(() => {
		void [app.epoch, retries];
		api.recurring().then((loaded) => (recurringKeys = new Set(loaded.map((row) => row.merchant_key)))).catch((failure) => {
			// the table stands without the mark; say why in the console
			recurringKeys = new Set();
			console.error('recurring load failed; merchant rows show no recurring mark', failure);
		});
	});

	// a link from another screen (Pregled "svi ›") lands on the merchant table: the section only
	// exists once the figures arrive, after the router gave up on the hash
	let isHashPending = page.url.hash === '#trgovci';
	$effect(() => {
		if (!isHashPending || !data) return;
		isHashPending = false;
		tick().then(() => document.getElementById('trgovci')?.scrollIntoView({ block: 'start' }));
	});
</script>

<main class="page wide">
	<header class="header"><h1>Analiza</h1></header>

	<div class="row tight toolbar">
		<div class="row presets">
			<button class="chip" onclick={() => (picking = true)}>{periodLabel} ▾</button>
			{#if measure === 'spend'}<button class="chip" style:font-weight={compare !== 'none' ? 600 : 400} onclick={() => (comparing = true)} aria-label="Usporedi s drugim razdobljem">{compareLabel} ▾</button>{/if}
		</div>
		<div class="seg" role="tablist" aria-label="Mjera">
			{#each [['spend', 'Potrošnja'], ['income', 'Prihodi'], ['net', 'Ostaje'], ['balance', 'Stanje']] as [id, label]}
				<button class:active={measure === id} onclick={() => (measure = id as Measure)}>{label}</button>
			{/each}
		</div>
	</div>

	{#if error}
		<ErrorLine message={error} onretry={() => retries++} />
	{:else if data}
		<!-- a whole month of spending is a calendar, not twenty columns (owner, 2026-09-22) -->
		{@const calendar = measure === 'spend' && data.granularity === 'day' && wholeMonth(from, to)}
		<!-- desktop: the numbers and the chart on the left, the table on the right -->
		<div class:split={measure !== 'balance'}>
			<div>
				<!-- Stanje has its own numbers: the spending hero above it read as a third "balance" (UX review 5, top 1) -->
				{#if measure !== 'balance'}
				<section class="section flush">
					<div class="small ink-2 range">{dateShort(data.from)} do {dateShort(data.to > localIsoDate(today) ? localIsoDate(today) : data.to)}{#if data.to > localIsoDate(today)}, do danas{/if}</div>
					<Totals
						spend={data.total}
						income={data.income_total}
						spendDelta={data.change}
						spendThan={spanThan(data.prev_from, data.prev_to)}
						incomeDelta={data.prev_income_total > 0 ? data.income_total - data.prev_income_total : null}
						incomeThan={spanThan(data.prev_from, data.prev_to)}
						{loading}
					/>
				</section>
				{/if}
				<section class="section ruled">
					{#if measure === 'balance'}
						{#if balance}<BalanceSeriesChart data={balance} />{/if}
						<SnapshotPanel />
					{:else if calendar}
						<CalendarHeatmap days={data.period_totals} month={data.from.slice(0, 7)} />
					{:else}
						<StackedColumns {data} mode={measure} />
					{/if}
				</section>
			</div>
			<div>
				{#if measure === 'spend'}
					<section class="section ruled" id="trgovci">
						<div class="tabs" role="tablist">
							{#each [['category', 'po kategoriji'], ['merchant', 'po trgovcu'], ['account', 'po računu']] as [id, label]}
								<button role="tab" aria-selected={groupBy === id} class:active={groupBy === id} onclick={() => (groupBy = id as GroupBy)}>{label}</button>
							{/each}
						</div>
						{#if compare !== 'none' && compareData}
							<!-- two periods side by side; the delta reads "this period minus the other" -->
							<table class="table compare">
								<thead><tr><th>{groupBy === 'category' ? 'Kategorija' : groupBy === 'merchant' ? 'Trgovac' : 'Račun'}</th><th class="r">{columnHead(data.from, data.to)}</th><th class="r">{columnHead(compareData.from, compareData.to)}</th><th class="r">Razlika</th></tr></thead>
								<tbody>
									{#each compareRows as row}
										<tr class="link" onclick={() => openGroup(row.key)}>
											<td><div class="ellipsis row-name-compare" class:accent={row.key === 'other'}>{#if groupBy === 'category'}<CategoryIcon id={row.key} size={16} /> {/if}{labelFor(row)}</div></td>
											<td class="r strong">{money(row.total)}</td>
											<td class="r muted">{money(row.compareTotal)}</td>
											<td class="r {row.compareTotal > 0 ? spendDeltaTone(row.total - row.compareTotal) : ''}">{#if row.compareTotal > 0 || row.total > 0}{signed(row.total - row.compareTotal)}{/if}</td>
										</tr>
									{/each}
									<tr><td class="strong">Ukupno</td><td class="r strong">{money(data.total)}</td><td class="r muted">{money(compareData.total)}</td><td class="r {spendDeltaTone(data.total - compareData.total)}">{signed(data.total - compareData.total)}</td></tr>
								</tbody>
							</table>
						{:else}
							<!-- the rows, "Ostali" past 40 and "Povrati" add up to the total above; shares are of it too -->
							{@const listed = data.groups.filter((group) => group.total >= 0 && group.txn_count > 0)}
							{@const others = listed.slice(40).reduce((sum, group) => sum + group.total, 0)}
							{@const refunds = refundsTotal(data.groups)}
						<table class="table">
							<thead><tr><th>{groupBy === 'category' ? 'Kategorija' : groupBy === 'merchant' ? 'Trgovac' : 'Račun'}</th><th class="r">Iznos</th><th class="r">Udio</th><th class="r">Promjena<span class="xs muted block">{baselineLabel(data.prev_from, data.prev_to)}</span></th></tr></thead>
							<tbody>
								{#each listed.slice(0, 40) as group}
									<tr class="link" onclick={() => openGroup(group.key)}>
										<td>
											<div class="ellipsis row-name" class:accent={group.key === 'other'}>{#if groupBy === 'category'}<CategoryIcon id={group.key} size={16} /> {/if}{labelFor(group)}</div>
											<div class="xs muted">{transactionCount(group.txn_count)}{#if groupBy === 'merchant' && recurringKeys.has(group.key)}{' · '}ponavljajuće{/if}</div>
										</td>
										<td class="r strong">{money(group.total)}</td>
										<td class="r muted">{percent(group.share)}</td>
										<td class="r {spendDeltaTone(group.change)}">
											{#if group.change != null}{signed(group.change)}{:else if group.total > 0}<span class="muted">novo</span>{/if}
										</td>
									</tr>
								{/each}
								{#if others > 0}
									<tr><td>Ostali ({listed.length - 40})</td><td class="r strong">{money(others)}</td><td class="r muted">{percent(data.total > 0 ? others / data.total : null)}</td><td></td></tr>
								{/if}
								{#if refunds < 0}
									<tr><td>Povrati<div class="xs muted">još bez računa</div></td><td class="r strong pos">{money(refunds)}</td><td class="r muted">{percent(data.total > 0 ? refunds / data.total : null)}</td><td></td></tr>
								{/if}
								{#if others > 0 || refunds < 0}
									<tr><td class="strong">Ukupno</td><td class="r strong">{money(data.total)}</td><td></td><td></td></tr>
								{/if}
							</tbody>
						</table>
						{/if}
						{#if data.groups.length === 0}<div class="empty">Nema potrošnje u tom razdoblju.</div>{/if}
					</section>
				{:else if measure !== 'balance'}
					<section class="section ruled">
						<table class="table">
							<thead><tr><th>Razdoblje</th><th class="r">Prihodi</th><th class="r">Potrošnja</th><th class="r">Ostaje</th></tr></thead>
							<tbody>
								{#each [...data.period_totals].reverse().filter((periodTotal) => (measure === 'income' ? periodTotal.income > 0 : periodTotal.income > 0 || periodTotal.spend > 0)) as periodTotal}
									{@const remaining = periodTotal.income - periodTotal.spend}
									<tr>
										<td>{dateShort(periodTotal.period)}</td>
										<td class="r" class:pos={periodTotal.income > 0} class:muted={periodTotal.income === 0}>{money(periodTotal.income)}</td>
										<td class="r">{money(periodTotal.spend)}</td>
										<td class="r strong" class:pos={remaining > 0} class:neg={remaining < 0}>{signed(remaining)}</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</section>
				{/if}
			</div>
		</div>
	{/if}
</main>

{#if comparing}
	<Sheet label="Usporedi s razdobljem" onclose={() => (comparing = false)}>
		<div class="list">
			{#each [['none', 'Bez usporedbe'], ['prev', 'Prethodno razdoblje iste duljine'], ['year', 'Isto razdoblje godinu prije'], ['custom', 'Prilagođeno']] as [id, label]}
				<button class="item option" onclick={() => { compare = id as Compare; if (id !== 'custom') comparing = false; }} aria-pressed={compare === id}>
					<div class="grow"><div class="title" style="font-weight:{compare === id ? 600 : 400}">{label}</div></div>
					{#if compare === id}<span class="muted">✓</span>{/if}
				</button>
			{/each}
		</div>
		{#if compare === 'custom'}
			<div class="grid-2 dates">
				<input class="input" type="date" bind:value={compareFrom} aria-label="Usporedba od" max={compareTo || undefined} />
				<input class="input" type="date" bind:value={compareTo} aria-label="Usporedba do" min={compareFrom || undefined} />
			</div>
		{/if}
		<button class="btn done" onclick={() => (comparing = false)}>Gotovo</button>
	</Sheet>
{/if}

{#if picking}
	<Sheet label="Razdoblje" onclose={() => (picking = false)}>
		<div class="list">
			{#each presets as presetOption}
				<button class="item option" onclick={() => applyPreset(presetOption.id)} aria-pressed={preset === presetOption.id}>
					<div class="grow"><div class="title" style="font-weight:{preset === presetOption.id ? 600 : 400}">{presetOption.label}</div></div>
					{#if preset === presetOption.id}<span class="muted">✓</span>{/if}
				</button>
			{/each}
		</div>
		<div class="small ink-2 custom-label">Prilagođeno</div>
		<div class="grid-2">
			<input class="input" type="date" bind:value={from} aria-label="Od" max={to} onchange={() => (preset = 'custom')} />
			<input class="input" type="date" bind:value={to} aria-label="Do" min={from} onchange={() => (preset = 'custom')} />
		</div>
		<div class="row tight columns">
			<span class="small ink-2">Stupci</span>
			<div class="seg">
				{#each [['auto', 'automatski'], ['day', 'dan'], ['week', 'tjedan'], ['month', 'mjesec']] as [id, label]}
					<button class:active={granularityChoice === id} onclick={() => (granularityChoice = id as Granularity | 'auto')}>{label}</button>
				{/each}
			</div>
		</div>
		<button class="btn done" onclick={() => (picking = false)}>Gotovo</button>
	</Sheet>
{/if}

<style>
	.toolbar {
		justify-content: space-between;
		flex-wrap: wrap;
	}
	.presets {
		gap: 6px;
		flex-wrap: wrap;
	}
	.range {
		margin-top: 4px;
	}
	.row-name-compare {
		max-width: 42vw;
	}
	.row-name {
		max-width: 44vw;
	}
	.option {
		min-height: 44px;
	}
	.dates {
		margin-top: 8px;
	}
	.done {
		width: 100%;
		margin-top: 14px;
	}
	.custom-label {
		margin: 12px 0 6px;
	}
	.columns {
		justify-content: space-between;
		margin-top: 12px;
	}
</style>
