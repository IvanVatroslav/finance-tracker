<script lang="ts">
	// Godišnji pregled: a year as a story, one card at a time (owner, 2026-09-23). Tap the right
	// side or swipe left for the next card, the left side for the previous. The figures on a card
	// come from the data; the model wrote only the sentence under them. A year without a story
	// offers to write one, which takes the recap job about a minute.
	import { api, ApiError, type YearStory } from '$lib/api';
	import { stamp } from '$lib/format';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	let years = $state<{ year: number; written: boolean }[]>([]);
	let year = $state<number | null>(null);
	let story = $state<YearStory | null>(null);
	let loading = $state(false);
	let writing = $state(false);
	let error = $state('');
	let cardIndex = $state(0);
	let retries = $state(0);

	$effect(() => {
		void retries;
		error = '';
		api.years().then((loadedYears) => {
			years = loadedYears;
			// last year is the finished one; the running year while January is still empty
			year = loadedYears.find((yearEntry) => yearEntry.written)?.year ?? loadedYears[1]?.year ?? loadedYears[0]?.year ?? null;
		}).catch((failure) => (error = failure.message));
	});
	$effect(() => {
		void retries;
		if (year === null) return;
		const requestedYear = year;
		loading = true;
		story = null;
		cardIndex = 0;
		api.yearStory(requestedYear).then((response) => year === requestedYear && (story = response.story)).catch((failure) => (error = failure.message)).finally(() => (loading = false));
	});

	async function writeStory() {
		if (year === null) return;
		const targetYear = year;
		writing = true;
		error = '';
		try {
			const before = story?.created_at ?? null;
			await api.writeYearStory(targetYear);
			for (let attempt = 0; attempt < 36; attempt++) {
				await new Promise((resolve) => setTimeout(resolve, 5000));
				const freshStory = (await api.yearStory(targetYear)).story;
				if (freshStory && freshStory.created_at !== before) {
					story = freshStory;
					cardIndex = 0;
					years = years.map((yearEntry) => (yearEntry.year === targetYear ? { ...yearEntry, written: true } : yearEntry));
					return;
				}
			}
			error = 'Još se piše. Pogledaj za minutu.';
		} catch (failure) {
			error = failure instanceof ApiError && failure.status === 502 ? 'Model trenutno ne odgovara.' : (failure as Error).message;
		} finally {
			writing = false;
		}
	}

	const card = $derived(story?.cards[cardIndex] ?? null);
	const next = () => story && (cardIndex = Math.min(cardIndex + 1, story.cards.length - 1));
	const previous = () => (cardIndex = Math.max(cardIndex - 1, 0));
	let touchStartX = 0;
	// the model writes "8.553 €" with a plain space; the amount and its unit stay on one line
	const keep = (text: string) => text.replace(/ (€|%)/g, ' $1');
</script>

<svelte:window onkeydown={(event) => { if (event.key === 'ArrowRight') next(); else if (event.key === 'ArrowLeft') previous(); }} />

<main class="page">
	<header class="header row"><a href="/more" class="btn quiet back" aria-label="Natrag">‹</a><h1 class="grow">Godišnji pregled</h1></header>
	{#if error}<ErrorLine message={error} onretry={writing ? undefined : () => retries++} />{/if}

	<div class="row years" role="tablist">
		{#each years as yearEntry}
			<button class="chip" class:active={yearEntry.year === year} role="tab" aria-selected={yearEntry.year === year} onclick={() => (year = yearEntry.year)}>{yearEntry.year}.</button>
		{/each}
	</div>

	{#if story && card}
		<div class="dots" aria-hidden="true">{#each story.cards as _, index}<span class:on={index <= cardIndex}></span>{/each}</div>
		<section
			class="card"
			aria-label="Kartica {cardIndex + 1} od {story.cards.length}: {card.title}"
			ontouchstart={(event) => (touchStartX = event.touches[0].clientX)}
			ontouchend={(event) => {
				const swipeDistance = event.changedTouches[0].clientX - touchStartX;
				if (Math.abs(swipeDistance) > 40) swipeDistance < 0 ? next() : previous();
			}}
		>
			<button class="half left" aria-hidden="true" tabindex="-1" onclick={previous}></button>
			<button class="half right" aria-hidden="true" tabindex="-1" onclick={next}></button>
			<div class="kicker">{card.title}</div>
			{#if card.figure}<div class="figure num">{card.figure}</div>{/if}
			{#if card.rows.length}
				<div class="rows">
					{#each card.rows as [label, value]}<div class="row"><span class="grow">{label}</span><span class="num">{value}</span></div>{/each}
				</div>
			{/if}
			<p class="text">{keep(card.text)}</p>
			{#if cardIndex === story.cards.length - 1}<div class="small ink-2 foot">napisano {stamp(story.created_at)}</div>{/if}
		</section>
		<div class="row pager">
			<button class="btn quiet" aria-label="Prethodna kartica" disabled={cardIndex === 0} onclick={previous}>‹</button>
			<span class="small ink-2 num">{cardIndex + 1} / {story.cards.length}</span>
			<button class="btn quiet" aria-label="Sljedeća kartica" disabled={cardIndex === story.cards.length - 1} onclick={next}>›</button>
		</div>
		{#if cardIndex === story.cards.length - 1}
			<button class="btn quiet" onclick={writeStory} disabled={writing}>{writing ? 'Pišem… (oko minutu)' : 'Napiši ponovno'}</button>
		{/if}
	{:else if !loading && year !== null && !error}
		<section class="section flush intro">
			<p class="ink-2">Za {year}. još nema pregleda. Brojke su iz tvojih podataka, model napiše samo rečenice oko njih.</p>
			<button class="btn primary" onclick={writeStory} disabled={writing}>{writing ? 'Pišem… (oko minutu)' : `Napiši pregled za ${year}.`}</button>
		</section>
	{/if}
</main>

<style>
	.years {
		gap: 8px;
		flex-wrap: wrap;
		margin-bottom: 12px;
	}
	.dots {
		display: flex;
		gap: 4px;
		margin-bottom: 10px;
	}
	.dots span {
		flex: 1;
		height: 3px;
		border-radius: 2px;
		background: var(--hair);
	}
	.dots span.on {
		background: var(--accent);
	}
	.card {
		position: relative;
		padding: 20px 0;
		border-top: 1px solid var(--hair);
		border-bottom: 1px solid var(--hair);
		display: flex;
		flex-direction: column;
		gap: 12px;
		user-select: none;
	}
	.half {
		position: absolute;
		top: 0;
		bottom: 0;
		width: 50%;
		background: none;
		border: 0;
		padding: 0;
		cursor: pointer;
		z-index: 1;
	}
	.half.left {
		left: 0;
	}
	.half.right {
		right: 0;
	}
	.kicker {
		font-size: var(--fs-sm);
		font-weight: 600;
		letter-spacing: 0.04em;
		text-transform: uppercase;
		color: var(--ink-2);
	}
	.figure {
		font-size: var(--fs-xl);
		font-weight: 700;
		line-height: 1.2;
	}
	.rows .row {
		padding: 6px 0;
		border-top: 1px solid var(--hair);
		gap: 12px;
	}
	.text {
		font-size: var(--fs-lg);
		line-height: 1.4;
		margin: 8px 0 0;
	}
	.pager {
		justify-content: space-between;
		margin: 8px 0 12px;
	}
	.pager .btn {
		min-width: 44px;
		min-height: 44px;
		font-size: 1.4rem;
	}
	.intro {
		padding-top: 16px;
	}
</style>
