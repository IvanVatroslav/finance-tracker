<script lang="ts">
	// Drag down at the top of the screen to reload the numbers (BACKLOG "Native mobile app" 2).
	// It reloads what the app already has; the bank sync is a button in Postavke, not a gesture.
	import { bump } from '$lib/haptics';

	let { onrefresh }: { onrefresh: () => Promise<void> } = $props();

	const THRESHOLD = 72;
	const MAX = 110;

	let pulled = $state(0);
	let running = $state(false);
	let isArmed = false;
	let startY = 0;
	let hasBuzzed = false;

	const ready = $derived(pulled >= THRESHOLD);

	function start(event: TouchEvent) {
		isArmed = window.scrollY <= 0 && !running && event.touches.length === 1;
		startY = event.touches[0].clientY;
		hasBuzzed = false;
	}

	function move(event: TouchEvent) {
		if (!isArmed) return;
		const delta = event.touches[0].clientY - startY;
		if (delta <= 0 || window.scrollY > 0) {
			pulled = 0;
			return;
		}
		event.preventDefault(); // the page must not scroll while the gesture owns it
		// the further it goes the harder it pulls, so it stops at MAX instead of following the finger
		pulled = Math.min(MAX, delta * (1 - Math.min(0.75, delta / (MAX * 3))));
		if (pulled >= THRESHOLD && !hasBuzzed) {
			hasBuzzed = true;
			bump();
		}
	}

	async function end() {
		if (!isArmed) return;
		isArmed = false;
		if (pulled < THRESHOLD) {
			pulled = 0;
			return;
		}
		running = true;
		pulled = THRESHOLD;
		try {
			await onrefresh();
		} finally {
			running = false;
			pulled = 0;
		}
	}
</script>

<svelte:window
	ontouchstart={start}
	ontouchmove={move}
	ontouchend={end}
	ontouchcancel={end}
/>

{#if pulled > 0 || running}
	<div class="pull" style="height:{pulled}px" aria-hidden={!running}>
		<span class="mark" class:spin={running} class:ready style="opacity:{Math.min(1, pulled / THRESHOLD)}">
			{#if running}⟳{:else}↓{/if}
		</span>
		<span class="sr-only" role="status">{running ? 'Osvježavam' : ready ? 'Pusti za osvježavanje' : ''}</span>
	</div>
{/if}

<style>
	.pull {
		display: flex;
		align-items: center;
		justify-content: center;
		overflow: hidden;
		transition: height 0.18s ease;
		color: var(--muted);
	}
	.mark {
		font-size: 20px;
		line-height: 1;
		transition: transform 0.18s ease, color 0.18s ease;
	}
	.ready {
		color: var(--accent);
		transform: rotate(180deg);
	}
	.spin {
		color: var(--accent);
		animation: turn 0.9s linear infinite;
	}
	@keyframes turn {
		to {
			transform: rotate(360deg);
		}
	}
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0 0 0 0);
		white-space: nowrap;
	}
	@media (prefers-reduced-motion: reduce) {
		.spin {
			animation: none;
		}
	}
</style>
