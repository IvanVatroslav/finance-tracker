<script lang="ts">
	// "Pitaj svoje podatke": a question in Croatian, answered by one fixed query the app runs on
	// the user's own rows. The line above the number says what was answered, so a wrong reading
	// of the question is visible, and "ne znam" is an answer, never a guess (owner, 2026-09-22).
	import { api, ApiError, type AskResult } from '$lib/api';
	import { money, compare, dateFull, dateShort, monthLong, monthDative, currentMonthKey, previousMonthIso } from '$lib/format';
	import Sheet from './Sheet.svelte';
	import ErrorLine from './ErrorLine.svelte';

	let { onclose = () => {} }: { onclose?: () => void } = $props();

	// the running month and the last closed one, not a fixed month name (UX review 8, sitnice):
	// a hardcoded "kolovoz" would still say August next year
	const thisMonth = monthDative(currentMonthKey());
	const lastMonth = monthDative(previousMonthIso(currentMonthKey()));
	const EXAMPLES = [
		'Koliko sam dao na kafiće ove godine?',
		`Gdje najviše trošim u ${lastMonth}?`,
		`Jesam li u ${thisMonth} potrošio više nego u ${lastMonth}?`,
		`Koji mi je bio najskuplji račun u ${lastMonth}?`
	];

	let question = $state('');
	let asking = $state(false);
	let error = $state('');
	let result = $state<AskResult | null>(null);
	let input = $state<HTMLTextAreaElement | null>(null);
	$effect(() => {
		input?.focus();
	});

	async function ask(asked = question) {
		question = asked;
		if (asked.trim().length < 3) return;
		asking = true;
		error = '';
		try {
			result = await api.ask(asked.trim());
		} catch (caught) {
			result = null;
			error = caught instanceof ApiError && caught.status === 502 ? 'Model trenutno ne odgovara. Pokušaj ponovno za minutu.' : (caught as Error).message;
		} finally {
			asking = false;
		}
	}

	const lastDay = (iso: string) => {
		const [year, month] = iso.split('-').map(Number);
		return new Date(year, month, 0).getDate();
	};
	/** "kolovoz 2026", "2025.", or "1.1. – 22. 9. 2026." */
	const span = (from: string, to: string) => {
		const [fromYear, fromMonth, fromDay] = from.split('-').map(Number);
		const [toYear, toMonth, toDay] = to.split('-').map(Number);
		if (fromDay === 1 && fromYear === toYear && fromMonth === toMonth && toDay === lastDay(to)) return monthLong(from);
		if (fromDay === 1 && fromMonth === 1 && toYear === fromYear && toMonth === 12 && toDay === 31) return `${fromYear}.`;
		return `${fromYear === toYear ? dateShort(from) : dateFull(from)} – ${dateFull(to)}`;
	};
	const what = $derived(result?.plan ? (result.plan.subject ?? 'sva potrošnja') : '');
</script>

<Sheet title="Pitaj" {onclose}>
	<!-- two lines, so a long question stays readable instead of scrolling to its end; Enter asks -->
	<form class="row tight ask-form" onsubmit={(event) => (event.preventDefault(), ask())}>
		<textarea class="input grow question" rows="2" bind:this={input} bind:value={question} maxlength="200" enterkeyhint="search" placeholder="npr. Gdje najviše trošim?" aria-label="Pitanje" onkeydown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); ask(); } }}></textarea>
		<button class="btn primary" type="submit" disabled={asking || question.trim().length < 3}>{asking ? '…' : 'Pitaj'}</button>
	</form>

	<div class="answer">
		{#if error}
			<ErrorLine message={error} onretry={() => ask()} />
		{:else if asking}
			<div class="small ink-2">Tražim…</div>
		{:else if result && !result.plan}
			<p class="unknown">Ne znam odgovoriti na to. Znam pitanja o potrošnji: koliko, usporedba dva razdoblja, gdje najviše, najveći računi.</p>
		{:else if result?.plan && result.answer}
			{@const plan = result.plan}
			{@const answer = result.answer}
			<div class="small ink-2 about">{what} · {span(plan.date_from, plan.date_to)}{#if answer.kind === 'compare' && plan.compare_from && plan.compare_to}{' '}prema {span(plan.compare_from, plan.compare_to)}{/if}</div>
			{#if answer.kind === 'spend'}
				<div class="value num">{money(answer.total)}</div>
				<div class="small ink-2">{answer.count} {answer.count === 1 ? 'plaćanje' : 'plaćanja'}{#if answer.transactions.length < answer.count}, prikazano zadnjih {answer.transactions.length}{/if}</div>
			{:else if answer.kind === 'compare'}
				<div class="value num">{money(answer.total)}</div>
				<div class="small ink-2">{compare(answer.delta, 'u usporednom razdoblju')} ({money(answer.compare_total)})</div>
			{:else if answer.kind === 'largest'}
				{@const first = answer.transactions[0]}
				<div class="value num">{first ? money(first.spend, true) : money(0)}</div>
				<div class="small ink-2">{first ? `${first.merchant_display ?? first.counterparty_name ?? '—'}, ${dateShort(first.booking_date)}` : 'nema plaćanja u tom razdoblju'}</div>
			{:else}
				<div class="value num">{money(answer.total)}</div>
				<div class="small ink-2">ukupno u razdoblju</div>
			{/if}

			{#if answer.kind === 'top'}
				<div class="list">
					{#each answer.rows as row, i}
						<div class="item plain"><div class="grow"><div class="title">{i + 1}. {row.label}</div><div class="sub">{row.count}×</div></div><div class="amount">{money(row.total)}</div></div>
					{/each}
				</div>
			{:else if answer.kind === 'spend' || (answer.kind === 'largest' && answer.transactions.length > 1)}
				<div class="list">
					<!-- the largest payment is already the big number above -->
					{#each answer.kind === 'largest' ? answer.transactions.slice(1) : answer.transactions as transaction (transaction.transaction_id)}
						<div class="item plain">
							<div class="grow"><div class="title">{transaction.merchant_display ?? transaction.counterparty_name ?? '—'}</div><div class="sub">{dateShort(transaction.booking_date)}{#if transaction.status === 'pending'}{' · '}na čekanju{/if}</div></div>
							<div class="amount" class:pos={transaction.spend_net < 0}>{money(transaction.spend_net < 0 ? -transaction.spend_net : transaction.spend, true)}</div>
						</div>
					{/each}
				</div>
			{/if}
		{/if}

		{#if !asking && (!result || !result.plan)}
			<div class="examples">
				<!-- after "ne znam": three questions it does know (owner, 2026-09-22) -->
				{#each result ? EXAMPLES.slice(0, 3) : EXAMPLES as example}<button class="chip" onclick={() => ask(example)}>{example}</button>{/each}
			</div>
		{/if}
	</div>
</Sheet>

<style>
	.ask-form {
		align-items: flex-end;
	}
	.question {
		padding: 10px 12px;
		line-height: 1.35;
		resize: none;
	}
	.answer {
		margin-top: 12px;
		min-height: 3em;
	}
	.about {
		margin-bottom: 2px;
	}
	.value {
		font-size: var(--fs-xl);
		font-weight: 600;
		line-height: 1.2;
	}
	.list {
		margin-top: 10px;
	}
	.examples {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
		margin-top: 8px;
	}
	.examples .chip {
		white-space: normal;
		text-align: left;
		height: auto;
		padding-top: 10px;
		padding-bottom: 10px;
	}
	.unknown {
		margin-top: 0;
	}
</style>
