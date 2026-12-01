<script lang="ts">
	// One connection: the provider's mark, its name, what state it is in, one action. Bank logos
	// come from our own /api/brand/<bank> (proxied, so the bank never sees the device); a broker
	// without a logo endpoint gets a monogram in the same square.
	let { bankId = '', monogram = '', name = '', sub = '', dot = '' }: {
		bankId?: string;
		monogram?: string;
		name: string;
		sub?: string;
		dot?: string;
	} = $props();
	let failed = $state(false);
</script>

<div class="row provider">
	<span class="mark" aria-hidden="true">
		{#if bankId && !failed}
			<img src="/api/brand/{bankId}" alt="" onerror={() => (failed = true)} />
		{:else}
			<span class="mono">{monogram || name.slice(0, 3)}</span>
		{/if}
	</span>
	<div class="grow">
		<div class="title">{name}</div>
		{#if sub}<div class="sub">{#if dot}<span class="status-dot" style="background:{dot}"></span>{/if}{sub}</div>{/if}
	</div>
</div>

<style>
	.mark {
		flex: 0 0 auto;
		width: 44px;
		height: 30px;
		border-radius: 6px;
		margin-top: 2px;
		background: var(--surface-2);
		display: inline-flex;
		align-items: center;
		justify-content: center;
		overflow: hidden;
	}
	.mark img {
		width: 100%;
		height: 100%;
		object-fit: contain;
		padding: 3px;
		/* bank logos are drawn for a light ground: a dark mark on the dark page vanished (UX review 6) */
		background: var(--logo-tile);
	}
	.mono {
		font-size: var(--fs-xs);
		font-weight: 600;
		letter-spacing: -0.02em;
		color: var(--ink-2);
	}
	.provider {
		gap: 12px;
		align-items: flex-start;
	}
</style>
