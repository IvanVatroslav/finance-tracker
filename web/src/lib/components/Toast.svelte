<script lang="ts">
	// The toast of lib/toast.svelte.ts; one instance, in the layout. While a sheet is open it sits above
	// the sheet's top edge, never over the buttons the user taps next (UX review 7, top 10).
	import { toast } from '$lib/toast.svelte';

	const GAP_PX = 8;
	let sheetTop = $state<number | null>(null);
	$effect(() => {
		if (!toast.message) return;
		// sheets open and close while the toast shows (a choice closes its sheet, then says so)
		const place = () => {
			const sheets = document.querySelectorAll('.sheet');
			sheetTop = sheets.length ? sheets[sheets.length - 1].getBoundingClientRect().top : null;
		};
		place();
		const observer = new MutationObserver(place);
		observer.observe(document.body, { childList: true, subtree: true });
		window.addEventListener('resize', place);
		return () => {
			observer.disconnect();
			window.removeEventListener('resize', place);
		};
	});
</script>

{#if toast.message}
	<div class="toast" role="status" style={sheetTop === null ? undefined : `bottom:${window.innerHeight - sheetTop + GAP_PX}px`}>
		<span class="message">{toast.message}</span>
		{#if toast.undo}<button class="undo" onclick={() => toast.runUndo()}>Poništi</button>{/if}
	</div>
{/if}

<style>
	.toast {
		display: flex;
		align-items: center;
		gap: 14px;
	}
	.message {
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.undo {
		flex: 0 0 auto;
		border: 0;
		background: none;
		color: var(--page);
		font: inherit;
		font-weight: 600;
		text-decoration: underline;
		min-height: 44px;
		padding: 0 4px;
		cursor: pointer;
	}
</style>
