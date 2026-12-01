<script lang="ts">
	// What failed, in place of the content it stands for (UX review 6, top 1): never next to an empty
	// state or a dash, never in the task colour. With onretry it offers "Pokušaj ponovno"; a form
	// error has none, its own Spremi is the retry.
	let { message, onretry }: { message: string; onretry?: () => void } = $props();
</script>

<div class="error-line" role="alert">
	<span class="grow">{message}</span>
	{#if onretry}<button class="btn" onclick={onretry}>Pokušaj ponovno</button>{/if}
</div>

<style>
	.error-line {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 8px 12px;
		margin: 8px 0;
		padding: 4px 0 4px 12px;
		border-left: 3px solid var(--neg);
		color: var(--ink);
		font-size: var(--fs-sm);
	}
</style>
