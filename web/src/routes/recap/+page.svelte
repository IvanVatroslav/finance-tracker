<script lang="ts">
	// The recap of its own month (lib/month.svelte.ts: the latest with a recap until one is picked), read like a letter.
	// Every version stays: ‹ › browse them, "Novi pregled" writes another one (the recap job,
	// one user, one month; a minute or two).
	import { api, storedRecaps, type Recap, ApiError } from '$lib/api';
	import { app } from '$lib/app.svelte';
	import { recapMonth } from '$lib/month.svelte';
	import { monthLong, transactionCount, stamp, currentMonthKey, categoryLabel } from '$lib/format';
	import ErrorLine from '$lib/components/ErrorLine.svelte';

	// what this device read last time is on screen at once; the server's answer replaces it
	let recaps = $state<Recap[] | null>(storedRecaps());
	let error = $state('');
	let version = $state(0);
	let busy = $state(false);
	let note = $state('');
	let retries = $state(0);
	$effect(() => {
		void retries;
		error = '';
		api
			.recaps()
			.then((loadedRecaps) => (recaps = loadedRecaps))
			.catch((failure) => {
				// no recap table yet: the empty state is true
				if (failure instanceof ApiError && failure.status === 404) {
					if (recaps === null) recaps = [];
				} else if (recaps !== null) console.error('recaps refresh failed; the ones stored on this device stay on screen', failure);
				else error = failure.message;
			});
	});
	$effect(() => {
		if (recaps) recapMonth.settle(recaps.map((recap) => recap.month.slice(0, 7)));
	});
	// newest first, as the API orders them
	const versions = $derived((recaps ?? []).filter((recap) => recap.month.slice(0, 7) === recapMonth.key));
	const current = $derived(versions[Math.min(version, Math.max(0, versions.length - 1))]);
	$effect(() => {
		void recapMonth.key;
		version = 0;
	});

	// a merchant or a category named in "3 konkretne akcije" opens what it names (UX review 6, top 7),
	// for this recap's month without moving the other tabs' month (visit=1, lib/month.svelte.ts)
	type NameLink = { name: string; href: string };
	let merchantLinks = $state<NameLink[]>([]);
	$effect(() => {
		const monthKey = current?.month.slice(0, 7);
		if (!monthKey) return;
		api.monthMerchants(monthKey, 60).then((merchants) => (merchantLinks = merchants.map((merchant) => ({ name: merchant.merchant_display, href: `/transactions?merchant=${encodeURIComponent(merchant.merchant_key)}&month=${monthKey}&visit=1` })))).catch((failure) => {
			merchantLinks = [];
			console.error('month merchants load failed; recap actions stay plain text', failure);
		});
	});
	let categoryLinks = $state<NameLink[]>([]);
	$effect(() => {
		const monthKey = current?.month.slice(0, 7);
		if (!monthKey) return;
		api.categories().then((categories) => (categoryLinks = categories.filter((category) => category.category_id !== 'other').map((category) => ({ name: categoryLabel(category.category_id), href: `/categories/${category.category_id}?month=${monthKey}&visit=1` })))).catch((failure) => {
			categoryLinks = [];
			console.error('categories load failed; recap actions stay plain text', failure);
		});
	});
	// longest first, so "Restorani i kafići" wins over a shorter name inside it
	const actionLinks = $derived([...merchantLinks, ...categoryLinks].filter((link) => link.name.length >= 3).sort((a, b) => b.name.length - a.name.length));
	const hasMonths = $derived((app.summary ?? []).some((monthSummary) => monthSummary.month.slice(0, 7) === recapMonth.key));
	const isCurrent = $derived(recapMonth.key === currentMonthKey());
	const today = new Date();

	// the words match Postavke: the 1st, the first working day, or the user's day
	let when = $state('1. u mjesecu');
	$effect(() => {
		api.settings().then((settings) => (when = settings.recap_rule === 'first_workday' ? 'prvi radni dan u mjesecu' : settings.recap_rule === 'day' ? `${settings.recap_day}. u mjesecu` : '1. u mjesecu')).catch((failure) => {
			console.error('settings load failed; the recap day reads as the default rule', failure);
		});
	});
	const next = (() => {
		const now = new Date();
		const first = new Date(now.getFullYear(), now.getMonth() + 1, 1);
		return `1. ${['siječnja', 'veljače', 'ožujka', 'travnja', 'svibnja', 'lipnja', 'srpnja', 'kolovoza', 'rujna', 'listopada', 'studenoga', 'prosinca'][first.getMonth()]}`;
	})();

	async function regenerate() {
		busy = true;
		error = '';
		const versionCountBefore = versions.length;
		const startedAt = Date.now();
		const tick = () => (note = `Pišem novi pregled… ${Math.round((Date.now() - startedAt) / 1000)} s (obično minutu-dvije)`);
		tick();
		try {
			await api.recapRegenerate(recapMonth.key);
			for (let i = 0; i < 36; i++) {
				for (let j = 0; j < 5; j++) {
					await new Promise((resolve) => setTimeout(resolve, 1000));
					tick();
				}
				const freshRecaps = await api.recaps(true);
				if (freshRecaps.filter((recap) => recap.month.slice(0, 7) === recapMonth.key).length > versionCountBefore) {
					recaps = freshRecaps;
					version = 0;
					note = '';
					return;
				}
			}
			note = 'Još traje. Vrati se za minutu.';
		} catch (failure) {
			error = (failure as Error).message;
			note = '';
		} finally {
			busy = false;
		}
	}

	// what is stored is not always what is shown: a "Treba pogledati" section that only says all is
	// sorted is a heading without content, and versions written before prompt v4 name private
	// persons in "Osobe" anomaly lines
	function clean(markdown: string): string {
		const lines = markdown.split('\n');
		const kept: string[] = [];
		for (let i = 0; i < lines.length; i++) {
			const line = lines[i];
			if (/^##\s+Treba pogledati/i.test(line)) {
				const body: string[] = [];
				let j = i + 1;
				while (j < lines.length && !/^##\s/.test(lines[j])) body.push(lines[j++]);
				const text = body.join(' ').trim();
				if (text.length < 80 && /razvrstan|nema|sve je/i.test(text)) {
					i = j - 1;
					continue;
				}
			}
			kept.push(/kategoriji Osobe/i.test(line) && /^\s*[-*]\s/.test(line) ? line.replace(/^(\s*[-*]\s*(?:\d+\.\s*\d+\.,?\s*)?)[^:,]+([:,])/, '$1osoba$2') : line);
		}
		return kept.join('\n');
	}

	// tiny markdown: ## -> h2, ### -> h3, "- " and "1. " lists, **bold**; in the actions section the
	// known names become links. The model's "Anomalije" is the screen the app calls "Neobično".
	function render(markdown: string, links: NameLink[] = []): string {
		markdown = clean(markdown);
		const escapeHtml = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
		const inline = (text: string) => escapeHtml(text).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
		const escapeRegex = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
		// a name starts at a word start; "Lidlu" still links its "Lidl"
		const namePattern = links.length ? new RegExp(`(?<!\\p{L})(?:${links.map((link) => escapeRegex(escapeHtml(link.name))).join('|')})`, 'giu') : null;
		const linked = (text: string) =>
			namePattern
				? text.replace(namePattern, (found) => {
						const link = links.find((candidate) => escapeHtml(candidate.name).toLowerCase() === found.toLowerCase());
						return link ? `<a href="${escapeHtml(link.href)}">${found}</a>` : found;
					})
				: text;
		let isActions = false;
		const html: string[] = [];
		let list: 'ul' | 'ol' | null = null;
		const closeList = () => { if (list) { html.push(`</${list}>`); list = null; } };
		for (const rawLine of markdown.split('\n')) {
			const line = rawLine.trimEnd();
			const listItem = line.match(/^\s*(?:[-*]|\d+[.)])\s+(.*)$/);
			if (listItem) {
				const kind = /^\s*\d/.test(line) ? 'ol' : 'ul';
				if (list !== kind) { closeList(); html.push(`<${kind}>`); list = kind; }
				html.push(`<li>${isActions ? linked(inline(listItem[1])) : inline(listItem[1])}</li>`);
				continue;
			}
			closeList();
			const heading = line.match(/^(#{1,3})\s+(.*)$/);
			if (heading) {
				const level = Math.min(3, Math.max(2, heading[1].length));
				isActions = /akcij/i.test(heading[2]);
				html.push(`<h${level}>${escapeHtml(heading[2].replace(/^Anomalije\b/i, 'Neobično'))}</h${level}>`);
			} else if (line.trim()) html.push(`<p>${isActions ? linked(inline(line)) : inline(line)}</p>`);
		}
		closeList();
		return html.join('');
	}
</script>

<main class="page">
	<header class="header row">
		<h1 class="grow">Mjesečni pregled</h1>
		<button class="btn quiet sync" onclick={regenerate} disabled={busy || !hasMonths} aria-label="Napiši novi pregled za {monthLong(recapMonth.iso)}">{busy ? 'Pišem…' : 'Novi pregled'}</button>
	</header>
	{#if note}<div class="small ink-2">{note}</div>{/if}
	{#if error}<ErrorLine message={error} onretry={recaps === null ? () => retries++ : undefined} />{/if}
	{#if recaps === null}
		{#if !error}<section class="section flush recap"><h2 class="month-title">{monthLong(recapMonth.iso)}</h2><p class="small ink-2">Učitavam pregled…</p></section>{/if}
	{:else if !current}
		<section class="section flush empty-month">
			<h2 class="month-heading">{monthLong(recapMonth.iso)}</h2>
			{#if recaps.length === 0}
				<p><b>Prvi pregled: {next}</b>, za prethodni mjesec. Sažetak, što se pomaknulo, ponavljajući troškovi, neobične stavke i tri konkretne akcije s iznosima.</p>
			{:else}
				<p class="ink-2">Za ovaj mjesec još nema pregleda. „Novi pregled“ ga napiše sada; inače stiže {when}.</p>
			{/if}
			{#if app.needsLook > 0}
				<p class="ink-2">Do tada: {transactionCount(app.needsLook)} bez kategorije smanjuje kvalitetu pregleda.</p>
				<a class="btn primary" href="/transactions?uncategorized=1">Razvrstaj ih</a>
			{/if}
		</section>
	{:else}
		<section class="section flush recap">
			<h2 class="month-title">{monthLong(current.month)}{#if isCurrent}, do {today.getDate()}. {today.getMonth() + 1}.{/if}</h2>
			{#if isCurrent}<p class="small ink-2 provisional">Privremeni pregled za mjesec u tijeku; konačni stiže {when}.</p>{/if}
			{@html render(current.markdown, actionLinks)}
			<div class="row xs muted tight written-line">
				<span class="grow" title="{current.model} · prompt {current.prompt_version}">Napisano {stamp(current.created_at)}</span>
				{#if versions.length > 1}
					<button class="btn quiet sync" onclick={() => (version = Math.min(versions.length - 1, version + 1))} disabled={version >= versions.length - 1} aria-label="Starija verzija">‹</button>
					<span>verzija {versions.length - version} od {versions.length}</span>
					<button class="btn quiet sync" onclick={() => (version = Math.max(0, version - 1))} disabled={version === 0} aria-label="Novija verzija">›</button>
				{/if}
			</div>
		</section>
	{/if}
</main>

<style>
	.recap .month-title {
		border-top: 0;
		padding-top: 0;
		margin-top: 4px;
		font-size: var(--fs-lg);
	}
	.empty-month {
		padding-top: 24px;
	}
	.month-heading {
		text-transform: none;
		letter-spacing: 0;
		font-size: var(--fs-lg);
		color: var(--ink);
	}
	.provisional {
		margin: 2px 0 8px;
	}
	.written-line {
		margin-top: 16px;
	}
	.recap :global(a) {
		color: var(--accent);
		text-decoration: underline;
		/* 44 px to tap inside a 20 px line: inline padding widens the target, not the line (UX review 6) */
		padding-block: 12px;
	}
</style>
