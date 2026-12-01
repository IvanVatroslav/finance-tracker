<script lang="ts">
	// Više: the screens behind the fifth tab, grouped by what they are for (UX review 6), each with
	// a thin line icon drawn like the nav's. Neobično repeats the tab's badge count.
	import { app } from '$lib/app.svelte';
	import { plural } from '$lib/format';

	type Row = { href: string; title: string; sub: string; icon: string };
	const GROUPS: { title: string; rows: Row[] }[] = [
		{
			title: 'Potrošnja',
			rows: [
				{ href: '/categories', title: 'Kategorije', sub: 'Sve kategorije za odabrani mjesec', icon: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z' },
				{ href: '/anomalies', title: 'Neobično', sub: 'Velike transakcije, skokovi i pretplate', icon: 'M12 4l9 16H3zM12 10v4M12 17h.01' }
			]
		},
		{
			title: 'Planiranje',
			rows: [
				{ href: '/goals', title: 'Ciljevi', sub: 'Štednja do roka i stopa štednje po mjesecima', icon: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M7 12a5 5 0 1 0 10 0 5 5 0 1 0-10 0M12 12h.01' },
				{ href: '/events', title: 'Putovanja i projekti', sub: 'Koliko je nešto koštalo, od datuma do datuma', icon: 'M4 8h16v11H4zM9 8V5h6v3M9 12v3M15 12v3' },
				{ href: '/year', title: 'Godišnji pregled', sub: 'Tvoja godina u karticama', icon: 'M4 6h16v14H4zM4 10h16M8 3v5M16 3v5' }
			]
		},
		{
			title: 'Računi',
			rows: [
				{ href: '/investments', title: 'Ulaganja', sub: 'Trading 212: vrijednost i pozicije', icon: 'M3 17l6-6 4 4 8-8M15 7h6v6' },
				{ href: '/settings', title: 'Postavke', sub: 'Veze, pregledi, izgled, tvoji podaci', icon: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4' }
			]
		}
	];

	const soonest = $derived((app.accounts ?? []).map((account) => account.consent_valid_until).filter(Boolean).sort()[0] ?? null);
	const days = $derived(soonest ? Math.floor((new Date(soonest).getTime() - Date.now()) / 86400000) : null);
</script>

<main class="page">
	<header class="header"><h1>Više</h1></header>
	{#each GROUPS as group, i}
		<section class="section" class:flush={i === 0}>
			<div class="section-head"><h2>{group.title}</h2></div>
			<div class="list">
				{#each group.rows as row}
					<a class="item" href={row.href}>
						<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={row.icon} /></svg>
						<div class="grow">
							<div class="title">{row.title}</div>
							<div class="sub">
								{#if row.href === '/settings' && days !== null}<span class="status-dot" style="background:{days <= 7 ? 'var(--neg)' : days <= 30 ? 'var(--accent)' : 'var(--pos)'}"></span>{/if}{row.sub}
							</div>
						</div>
						<!-- the same count as the badge on the Više tab -->
						{#if row.href === '/anomalies' && app.openSignals > 0}
							<span class="badge">{app.openSignals > 99 ? '99+' : app.openSignals}<span class="sr-only"> {plural(app.openSignals, 'otvoren signal', 'otvorena signala', 'otvorenih signala')}</span></span>
						{/if}
						<span class="muted">›</span>
					</a>
				{/each}
			</div>
		</section>
	{/each}
</main>

<style>
	.icon {
		flex: 0 0 auto;
		width: 22px;
		height: 22px;
		color: var(--ink-2);
	}
	.badge {
		flex: 0 0 auto;
		min-width: 20px;
		height: 20px;
		padding: 0 6px;
		border-radius: 10px;
		background: var(--accent);
		color: var(--accent-ink);
		font-size: var(--fs-xs);
		font-weight: 600;
		font-variant-numeric: tabular-nums;
		display: flex;
		align-items: center;
		justify-content: center;
	}
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0 0 0 0);
		white-space: nowrap;
	}
</style>
