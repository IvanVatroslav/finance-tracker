<script lang="ts">
	// Morning screen: date, data freshness, one big number with pace and an honest comparison,
	// the "needs a look" task, categories that add up to the big number, top merchants.
	import { api, type Pace, type MonthCategory, type MonthMerchant, type Goals, type WeeklyVerdict, Latest } from '$lib/api';
	import { page } from '$app/state';
	import { tick } from 'svelte';
	import { replaceState } from '$app/navigation';
	import { app } from '$lib/app.svelte';
	import { month, merchantsHref } from '$lib/month.svelte';
	import { money, categoryLabel, todayLabel, stamp, monthGenitive, monthLong, previousMonthIso, transactionCount, currentMonthKey, plural, baselineLabel, syncFailureText } from '$lib/format';
	import MonthColumns from '$lib/components/MonthColumns.svelte';
	import PullToRefresh from '$lib/components/PullToRefresh.svelte';
	import CategoryBars from '$lib/components/CategoryBars.svelte';
	import Totals from '$lib/components/Totals.svelte';
	import GoalRow from '$lib/components/GoalRow.svelte';
	import AskSheet from '$lib/components/AskSheet.svelte';
	import SettleSheet from '$lib/components/SettleSheet.svelte';
	import ErrorLine from '$lib/components/ErrorLine.svelte';
	import type { SettlementGroup } from '$lib/api';

	let pace = $state<Pace | null>(null);
	let categories = $state<MonthCategory[]>([]);
	let merchants = $state<MonthMerchant[]>([]);
	let goals = $state<Goals | null>(null);
	let weekVerdict = $state<WeeklyVerdict | null>(null);
	// ?ask=1 is the icon's long-press shortcut "Pitaj" (manifest shortcuts); dropped from the URL
	// so a reload or back does not open it again; the sheet opens after that, on the clean address
	let asking = $state(false);
	$effect(() => {
		if (!page.url.searchParams.has('ask')) return;
		// after a tick: on the first render the router does not exist yet and a write breaks it
		tick().then(() => {
			try {
				replaceState('/', {});
			} catch (failure) {
				// dev only: SvelteKit refuses until the router has started; the sheet opens either way
				if (!(failure instanceof Error && failure.message.includes('before router is initialized'))) throw failure;
			}
			asking = true;
		});
	});
	let loading = $state(true);
	let error = $state('');
	const latest = new Latest();

	$effect(() => {
		const summary = app.summary;
		if (summary && summary.length && !summary.some((summaryRow) => summaryRow.month.slice(0, 7) === month.key)) month.set(summary[0].month.slice(0, 7));
	});
	function load() {
		const monthKey = month.key;
		const ticket = latest.next();
		loading = true;
		error = '';
		Promise.all([api.pace(monthKey), api.monthCategories(monthKey), api.monthMerchants(monthKey, 5)])
			.then(([loadedPace, loadedCategories, loadedMerchants]) => {
				if (!latest.is(ticket)) return;
				pace = loadedPace;
				categories = loadedCategories;
				merchants = loadedMerchants;
			})
			.catch((failure) => {
				if (!latest.is(ticket)) return;
				// the previous month's figures must never stand under the new month's label
				pace = null;
				categories = [];
				merchants = [];
				error = failure.message;
			})
			.finally(() => latest.is(ticket) && (loading = false));
	}
	$effect(() => {
		void app.epoch;
		load();
	});
	function retry() {
		if (app.error) app.refresh();
		load();
		loadGoals();
		loadVerdict();
		loadSettlements();
	}
	const failure = $derived(app.error || error);

	// goals are not month-bound: read once per fresh bootstrap, never on a month switch
	function loadGoals() {
		api.goals().then((loadedGoals) => (goals = loadedGoals)).catch((failure) => {
			goals = null;
			console.error('goals load failed; the goal row stays hidden', failure);
		});
	}
	$effect(() => {
		void app.epoch;
		loadGoals();
	});
	// the week that just ended, written on Monday morning; shown with the current month only, and
	// never older than two weeks (a missed Monday run must not leave last month's week standing)
	const VERDICT_LABEL: Record<WeeklyVerdict['verdict'], string> = { chill: 'opušteno', usual: 'po običaju', over: 'preko mjere' };
	function loadVerdict() {
		api.verdict().then((loaded) => (weekVerdict = loaded)).catch((failure) => {
			weekVerdict = null;
			console.error('verdict load failed; the week line stays hidden', failure);
		});
	}
	$effect(() => {
		void app.epoch;
		loadVerdict();
	});
	const isVerdictFresh = $derived(weekVerdict !== null && Date.now() - new Date(weekVerdict.week_end).getTime() <= 13 * 86400000);
	// Keks money back for bills the user paid, waiting for a yes or no (not month-bound either)
	let settleGroups = $state<SettlementGroup[]>([]);
	let settling = $state(false);
	let hasSettled = false;
	// a failed read is not "nothing to settle": the done line waits for an answer (UX review 7, top 1)
	let hasSettlements = $state(false);
	function loadSettlements() {
		hasSettlements = false;
		api.settlements()
			.then((loadedGroups) => {
				settleGroups = loadedGroups;
				hasSettlements = true;
			})
			.catch((failure) => {
				settleGroups = [];
				console.error('settlements load failed; the settle prompt and the done line stay hidden', failure);
			});
	}
	$effect(() => {
		void app.epoch;
		loadSettlements();
	});
	const settleCount = $derived(settleGroups.reduce((count, group) => count + group.credits.length, 0));
	function closeSettle() {
		settling = false;
		// the categories moved on the server; the screen reads them again
		if (hasSettled) app.refresh();
		hasSettled = false;
	}

	// the nearest deadline still open; a goal just reached stays until a new one is set
	const topGoal = $derived(goals?.goals.find((goal) => !goal.done) ?? goals?.goals[0] ?? null);

	const selectedSummary = $derived(app.summary?.find((summaryRow) => summaryRow.month.slice(0, 7) === month.key));
	const isCurrent = $derived(month.key === currentMonthKey());
	// the hero only speaks about the month it has data for (no half-old, half-new sentence)
	const ready = $derived(pace !== null && pace.month.slice(0, 7) === month.key);
	// a one-off counts in the total, never in the comparison (owner, 2026-09-23)
	const regular = $derived(pace ? pace.to_date - (pace.one_off ?? 0) : 0);
	const delta = $derived(pace ? regular - pace.prev_same_span : null);
</script>

<main class="page wide">
	<PullToRefresh onrefresh={() => app.refresh()} />
	<header class="header">
		<div class="date">{todayLabel()}</div>
		<div class="meta row stamp-row">
			<!-- before the accounts arrive there is no date to name: "Učitavam…", never "Podaci od –" -->
			<span class="grow ellipsis">{#if app.accounts === null}{app.connecting ? 'Budim poslužitelj…' : app.error ? '' : 'Učitavam…'}{:else}Podaci od {stamp(app.lastSynced)}{#if pace?.pending_count}{' · '}{pace.pending_count} na čekanju{/if}{#if app.warming}{' · '}osvježavam…{/if}{/if}</span>
			<!-- sync is always one tap away (owner, 2026-09-21) -->
			<button class="btn quiet sync" onclick={() => app.sync()} disabled={app.syncing} aria-label="Osvježi iz banke">{app.syncing ? "Radi…" : "Osvježi"}</button>
		</div>
		{#if app.syncNote}<div class="small ink-2">{app.syncNote}</div>
		{:else if app.syncFailure}
			<!-- the numbers above are from the last pull that worked; say plainly that the newest one failed -->
			<div class="row sync-failure" role="status">
				<span class="small neg grow">{syncFailureText(app.syncFailure)}</span>
				{#if app.syncFailure.reason === 'consent'}<a class="btn quiet sync" href="/settings">Obnovi</a>{/if}
			</div>
		{/if}
		<button class="ask-open" onclick={() => (asking = true)}>Pitaj: koliko sam dao na kafiće ove godine?</button>
	</header>
	{#if asking}<AskSheet onclose={() => (asking = false)} />{/if}

	{#if app.hasAccounts === false}
		<section class="section flush no-bank">
			<h1>Još nema povezane banke</h1>
			<p class="ink-2">Poveži svoju banku (PBZ ili Revolut): prijava u banku traje minutu, povijest transakcija stiže odmah nakon toga. Pristup je samo za čitanje.</p>
			<a class="btn primary" href="/settings">Poveži banku</a>
		</section>
	{/if}

	<!-- desktop: the month and its trend on the left, where the money went on the right -->
	<div class="split">
		<div>
			<!-- three labelled numbers, never a bare figure; the block keeps its height while a month loads
			     and when a failure takes its place -->
			<section class="section flush" class:failed={!!failure}>
				{#if failure}
					<!-- the error stands in the hero's place at the hero's height: a failed month switch moves nothing -->
					<div class="ghost" aria-hidden="true">
						<div class="small pace-month">&nbsp;</div>
						<Totals spend={null} income={null} />
						<div class="small pace-note"></div>
					</div>
					<ErrorLine message={failure} onretry={retry} />
				{:else if !pace}
					<!-- same shape while the first month arrives: labels in place, numbers "–", no placeholder blocks -->
					<div class="small ink-2 pace-month">&nbsp;</div>
					<Totals spend={null} income={null} loading={true} />
					<div class="small ink-2 pace-note"></div>
				{:else}
					<!-- always one line here, so a month switch never moves the block -->
					<div class="small ink-2 pace-month">{monthLong(pace.month)}{#if isCurrent}, do danas{/if}</div>
					<Totals
						spend={pace.to_date}
						income={selectedSummary?.income ?? null}
						spendLabel="Potrošnja"
						spendDelta={isCurrent ? (pace.prev_same_span > 0 ? delta : null) : (pace.prev_full > 0 ? regular - pace.prev_full : null)}
						spendThan={isCurrent ? `do ${pace.day}. ${monthGenitive(previousMonthIso(pace.month))}` : `u ${monthGenitive(previousMonthIso(pace.month)).replace(/a$/, 'u')}`}
						incomeDelta={selectedSummary?.income_prev_month != null && selectedSummary.income_prev_month > 0 ? selectedSummary.income - selectedSummary.income_prev_month : null}
						incomeThan={`u ${monthGenitive(previousMonthIso(pace.month)).replace(/a$/, 'u')}`}
						loading={!ready}
					/>
					<!-- one line, always present: the block below must not move when the month changes -->
					<div class="small ink-2 pace-note">{#if isCurrent && pace.projected > 0}Ovim tempom: {money(pace.projected)} potrošnje do kraja mjeseca.{/if}{#if pace.one_off > 0}{' '}Od toga jednokratno {money(pace.one_off)}.{/if}{#if !(isCurrent && pace.projected > 0) && !(pace.one_off > 0)}&nbsp;{/if}</div>
				{/if}
			</section>

			{#if isCurrent && weekVerdict && isVerdictFresh && !failure}
				<p class="verdict small" role="status"><span class="strong">Prošli tjedan: {VERDICT_LABEL[weekVerdict.verdict]}.</span> {weekVerdict.sentence}</p>
			{/if}

			{#if pace && !failure && hasSettlements && pace.uncategorized_count === 0 && settleCount === 0}
				<div class="todo done"><span class="n">✓</span><span class="grow small ink-2">Sve je razvrstano.</span></div>
			{:else if pace && pace.uncategorized_count > 0}
				<a class="todo" href="/transactions?uncategorized=1&month={month.key}">
					<span class="n">{pace.uncategorized_count}</span>
					<span class="grow">
						<span class="strong">{transactionCount(pace.uncategorized_count)} bez kategorije</span>
						<span class="small ink-2 block">{money(pace.uncategorized_spend)} čeka da ga razvrstaš.</span>
					</span>
					<span class="muted">›</span>
				</a>
			{/if}

			{#if settleCount > 0}
				<button class="todo settle" onclick={() => (settling = true)}>
					<span class="n">{settleGroups.length}</span>
					<span class="grow">
						<span class="strong">Keks uplate: vraćeno za račun?</span>
						<span class="small ink-2 block">{settleGroups.length === 1 ? 'račun koji' : 'računa koja'} si platio za društvo · {plural(settleCount, 'uplata', 'uplate', 'uplata')}</span>
					</span>
					<span class="muted">›</span>
				</button>
			{/if}
			{#if settling}<SettleSheet bind:groups={settleGroups} onclose={closeSettle} onchanged={() => (hasSettled = true)} />{/if}

			{#if topGoal && goals}
				<section class="section">
					<div class="section-head"><h2>Cilj</h2><a href="/goals">{goals.goals.length > 1 ? 'svi' : 'ciljevi'} ›</a></div>
					<div class="list"><GoalRow goal={topGoal} pace={goals.pace} href="/goals" /></div>
				</section>
			{/if}

			<!-- no heading over a chart whose data failed to arrive; while it loads, the heading holds its place -->
			{#if app.summary || !failure}
			<section class="section">
				<div class="section-head"><h2>Zadnjih 6 mjeseci</h2><a href="/analysis">analiza ›</a></div>
				{#if app.summary}
					<MonthColumns rows={app.summary} selected={month.key} n={6} avg={selectedSummary?.outflow_avg_3m ?? null} onselect={(monthKey) => month.set(monthKey)} />
				{:else}
					<div class="cols-wrap"><div class="cols"></div></div>
				{/if}
			</section>
			{/if}
		</div>
		<div>
			{#if !failure}
			<section class="section ruled">
				<div class="section-head"><h2>Po kategorijama</h2><a href="/categories">sve ›</a></div>
				<!-- "Bez kategorije" has its own task block above; a bar for it would only repeat it, so it is a
				     line under the bars, where the rows add up to the headline -->
				<CategoryBars rows={categories} hidden={['other']} limit={8} {loading} />
				<div class="xs muted footnote"><span class="bar-tick legend-tick"></span> 3-mjesečni prosjek{#if pace}{' · '}± {baselineLabel(pace.prev_from, pace.prev_to)}{/if}</div>
			</section>

			<section class="section">
				<div class="section-head"><h2>Najveći trgovci</h2><a href={merchantsHref(month.key)}>svi ›</a></div>
				<div class="list">
					{#each merchants as merchant}
						<a class="item" href="/transactions?merchant={encodeURIComponent(merchant.merchant_key)}&month={month.key}">
							<div class="grow">
								<div class="title">{merchant.merchant_display}</div>
								<div class="sub">{#if categoryLabel(merchant.category_id) !== merchant.merchant_display}{categoryLabel(merchant.category_id)}{' · '}{/if}{merchant.txn_count}×{#if merchant.refunds > 0}{' · '}povrat {money(merchant.refunds)}{/if}{#if merchant.is_new_this_month && merchant.total >= 50}{' · '}prvi put{/if}</div>
							</div>
							<div class="amount">{money(merchant.total)}</div>
						</a>
					{/each}
					{#if !loading && merchants.length === 0}<div class="empty">Nema potrošnje u ovom mjesecu.</div>{/if}
				</div>
			</section>
			{/if}
		</div>
	</div>
</main>


<style>
	/* reads as a search field: one tap opens the "Pitaj" sheet with the keyboard up */
	.ask-open {
		display: block;
		width: 100%;
		min-height: 44px;
		margin-top: 8px;
		padding: 10px 12px;
		border: 1px solid var(--hair);
		border-radius: var(--radius);
		background: var(--surface);
		color: var(--muted);
		font: inherit;
		font-size: var(--fs-sm);
		text-align: left;
		cursor: text;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	/* a button that looks like the "bez kategorije" task above it */
	.todo.settle {
		width: 100%;
		margin-top: 8px;
		border: 0;
		font: inherit;
		text-align: left;
		cursor: pointer;
	}
	.stamp-row {
		gap: 6px;
	}
	.sync-failure {
		gap: 8px;
		margin-top: 2px;
	}
	.no-bank {
		text-align: center;
		padding: 28px 0;
	}
	.pace-month {
		font-weight: 600;
		margin-top: 4px;
	}
	.pace-note {
		min-height: 1.45em;
	}
	.verdict {
		margin: 8px 0 0;
		padding-left: 10px;
		border-left: 2px solid var(--hair);
	}
	.failed {
		display: grid;
		align-items: center;
	}
	.failed > :global(*) {
		grid-area: 1 / 1;
	}
	.ghost {
		visibility: hidden;
	}
	.legend-tick {
		position: static;
		display: inline-block;
		height: 10px;
		vertical-align: middle;
	}
</style>
