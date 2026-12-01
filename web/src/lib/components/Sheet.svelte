<script lang="ts">
	// Bottom sheet with a title: everything that used to be five lines of prose under a control
	// lives behind one of these (Postavke redesign, BACKLOG "Postavke: full redesign" 5).
	import type { Snippet } from 'svelte';
	import { holdModal } from '$lib/modal';

	// label names the sheet for a screen reader when it shows no title of its own
	let { title = '', label = '', onclose = () => {}, children }: { title?: string; label?: string; onclose?: () => void; children?: Snippet } = $props();

	$effect(() => holdModal(() => onclose()));
</script>

<button class="sheet-backdrop" aria-label="Zatvori" onclick={onclose}></button>
<div class="sheet" role="dialog" aria-modal="true" aria-label={label || title}>
	<div class="handle"></div>
	{#if title}<div class="sheet-title">{title}</div>{/if}
	{@render children?.()}
</div>

<style>
	.sheet-title {
		font-weight: 600;
		margin-bottom: 10px;
	}
</style>
