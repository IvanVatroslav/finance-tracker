<script lang="ts">
	// One thin line icon per seeded category, drawn like the nav's; the user's own categories get
	// the tag (owner 2026-09-23). Decorative: the name next to it carries the meaning.
	let { id, size = 18 }: { id: string; size?: number } = $props();

	const PATHS: Record<string, string> = {
		groceries: 'M3 4h2l2.4 11h10.2L20 8H6.2M9 20h.01M17 20h.01',
		dining: 'M5 3v5a2 2 0 0 0 4 0V3M7 11v10M17 21V3c-2 0-3 2-3 5v5h3',
		delivery: 'M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8',
		transport: 'M6 4h12a2 2 0 0 1 2 2v10H4V6a2 2 0 0 1 2-2zM4 11h16M7 19v-3M17 19v-3M7.5 13.5h.01M16.5 13.5h.01',
		fuel: 'M5 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16M4 21h12M8 8h4M15 10h2a1 1 0 0 1 1 1v5a2 2 0 0 0 4 0V9l-3-3',
		housing_utilities: 'M4 20V10l8-6 8 6v10zM13 10l-3 4h4l-3 4',
		subscriptions: 'M17 3l3 3-3 3M20 6H8a4 4 0 0 0-4 4M7 21l-3-3 3-3M4 18h12a4 4 0 0 0 4-4',
		health: 'M20 8.5a4.5 4.5 0 0 0-8-2.8A4.5 4.5 0 0 0 4 8.5C4 14 12 19 12 19s8-5 8-10.5zM8 11h2l1-2 2 4 1-2h2',
		shopping: 'M6 8h12l-1 12H7zM9 8V6a3 3 0 0 1 6 0v2',
		entertainment: 'M4 7h16v3a2 2 0 0 0 0 4v3H4v-3a2 2 0 0 0 0-4zM10.5 9.5l3.5 2.5-3.5 2.5z',
		travel: 'M4 8h16v11H4zM9 8V5h6v3M9 12v3M15 12v3',
		cash: 'M3 7h18v10H3zM9.5 12a2.5 2.5 0 1 0 5 0 2.5 2.5 0 1 0-5 0M6 10v4M18 10v4',
		fees: 'M19 5L5 19M5 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M15 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0',
		repairs: 'M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.5-2.5z',
		transfers: 'M7 7h13M16 3l4 4-4 4M17 17H4M8 13l-4 4 4 4',
		investments: 'M3 17l6-6 4 4 8-8M15 7h6v6',
		income: 'M12 3v12M7 10l5 5 5-5M4 17v3h16v-3',
		people: 'M6 8a3 3 0 1 0 6 0 3 3 0 1 0-6 0M3 20a6 6 0 0 1 12 0M16 5a3 3 0 0 1 0 6M18 14a5 5 0 0 1 3 6',
		other: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M12 8v5M12 16h.01'
	};
	const TAG = 'M3 12V4h8l10 10-8 8zM7.5 8.5h.01';
</script>

<svg class="category-icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
	<path d={PATHS[id] ?? TAG} />
</svg>

<style>
	.category-icon {
		flex: 0 0 auto;
		vertical-align: -0.2em;
		margin-right: 0.3em;
	}
</style>
