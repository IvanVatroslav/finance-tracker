<script lang="ts">
	// Strip of months, above the nav on a phone and above the page header on a desktop (app.css);
	// newest on the right, auto-scrolled to the selection.
	// Touch scrolls; a mouse gets arrows at both ends, the wheel, and drag. It shows and sets the
	// shared month unless a tab hands in its own (Mjesečni).
	import { month } from '$lib/month.svelte';
	import { monthShort, monthLong } from '$lib/format';

	let { months = [], selected, onselect }: { months?: string[]; selected?: string; onselect?: (key: string) => void } = $props();
	const selectedKey = $derived(selected ?? month.key);
	const choose = (key: string) => (onselect ? onselect(key) : month.set(key));
	const keys = $derived([...months].map((monthEntry) => monthEntry.slice(0, 7)).sort());
	let stripElement = $state<HTMLDivElement | null>(null);
	let dragX: number | null = null;
	let dragLeft = 0;
	let hasDragged = false;

	$effect(() => {
		const shownKey = selectedKey;
		void keys.length;
		// two frames: the chosen pill widens ("svib 26") and the strip re-snaps before it is measured
		requestAnimationFrame(() => requestAnimationFrame(() => {
			// scroll only the strip, never the document (scrollIntoView would drag the page sideways)
			const button = stripElement?.querySelector<HTMLButtonElement>(`[data-k="${shownKey}"]`);
			if (!stripElement || !button) return;
			// centre only when the pill is not already fully in view (a tap on a visible month must not scroll);
			// the sticky year label counts as out of view: it covered "tra 26" (UX review 7, top 6)
			const buttonBox = button.getBoundingClientRect();
			const stripBox = stripElement.getBoundingClientRect();
			const isUnderYear = [...stripElement.querySelectorAll('.year')].some((year) => {
				const yearBox = year.getBoundingClientRect();
				return yearBox.right > buttonBox.left && yearBox.left < buttonBox.right;
			});
			const isClipped = buttonBox.left < stripBox.left + 8 || buttonBox.right > stripBox.right - 8;
			if (isUnderYear || isClipped) stripElement.scrollLeft += buttonBox.left + buttonBox.width / 2 - (stripBox.left + stripBox.width / 2);
		}));
	});
	const by = (distance: number) => stripElement?.scrollBy({ left: distance, behavior: 'smooth' });
	const step = () => (stripElement ? stripElement.clientWidth * 0.6 : 200);
</script>

<div class="strip" role="group" aria-label="Odabir mjeseca"><div class="strip-wrap">
	<button class="arrow left" aria-label="Raniji mjeseci" onclick={() => by(-step())}>‹</button>
	<div
		class="strip-inner"
		role="presentation"
		bind:this={stripElement}
		onwheel={(event) => {
			if (stripElement && Math.abs(event.deltaY) > Math.abs(event.deltaX)) stripElement.scrollLeft += event.deltaY;
		}}
		onpointerdown={(event) => {
			if (event.pointerType !== 'mouse') return;
			dragX = event.clientX;
			dragLeft = stripElement?.scrollLeft ?? 0;
			hasDragged = false;
		}}
		onpointermove={(event) => {
			if (dragX === null || !stripElement) return;
			const distance = event.clientX - dragX;
			if (Math.abs(distance) > 3) hasDragged = true;
			stripElement.scrollLeft = dragLeft - distance;
		}}
		onpointerup={() => (dragX = null)}
		onpointerleave={() => (dragX = null)}
	>
		{#each keys as key, i}
			{#if i === 0 || key.slice(0, 4) !== keys[i - 1].slice(0, 4)}<span class="year">{key.slice(0, 4)}</span>{/if}
			<button data-k={key} class:active={key === selectedKey} onclick={() => { if (!hasDragged) choose(key); }} aria-pressed={key === selectedKey} aria-label={monthLong(key + '-01')}>{key === selectedKey ? monthShort(key + '-01') : monthShort(key + '-01').split(' ')[0]}</button>
		{/each}
	</div>
	<button class="arrow right" aria-label="Kasniji mjeseci" onclick={() => by(step())}>›</button>
</div></div>
