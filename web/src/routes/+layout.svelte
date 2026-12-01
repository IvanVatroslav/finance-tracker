<script lang="ts">
	import '../app.css';
	import { page } from '$app/state';
	import { api, ApiError, holdReads } from '$lib/api';
	import { app } from "$lib/app.svelte";
	import { month, recapMonth } from "$lib/month.svelte";
	import { net } from "$lib/net.svelte";
	import { plural } from "$lib/format";
	import { beforeNavigate, onNavigate } from "$app/navigation";
	import Login from "$lib/components/Login.svelte";
	import MonthStrip from "$lib/components/MonthStrip.svelte";
	import ErrorLine from "$lib/components/ErrorLine.svelte";
	import Toast from "$lib/components/Toast.svelte";
	import { theme, applyTheme } from "$lib/theme/theme.svelte";
	let { children } = $props();

	let authenticated = $state<boolean | null>(null);
	$effect(() => applyTheme(theme.id));
	// the one loading indicator: a 2 px bar, and only when a request takes longer than a blink
	let isSlow = $state(false);
	$effect(() => {
		if (net.pending === 0) {
			isSlow = false;
			return;
		}
		const timer = setTimeout(() => (isSlow = true), 150);
		return () => clearTimeout(timer);
	});
	// the months next to the selected one are always one tap away
	$effect(() => {
		const monthKey = month.key;
		if (app.summary) app.prefetchAround(monthKey);
	});
	// a month opened from a recap link belongs to that one screen; before the next one renders
	beforeNavigate(({ to }) => {
		if (to) month.leave(to.url.pathname);
	});
	// tab switch: a crossfade instead of a blank swap
	onNavigate((navigation) => {
		if (!document.startViewTransition) return;
		return new Promise((resolve) => {
			const transition = document.startViewTransition(async () => {
				resolve();
				await navigation.complete;
			});
			// a screen that rewrites its URL on arrival (replaceState) aborts the crossfade; the page
			// itself is fine, only the animation is skipped
			const skipped = (error: unknown) => {
				if (!(error instanceof DOMException && ['InvalidStateError', 'AbortError'].includes(error.name))) throw error;
			};
			transition.ready.catch(skipped);
			transition.finished.catch(skipped);
		});
	});
	let authError = $state('');
	$effect(() => {
		// screens render at once but their reads wait until we know the user and restored the store
		const release = holdReads();
		api
			.me()
			.then((me) => {
				authenticated = true;
				app.load(me.user_id, release);
			})
			.catch((failure) => {
				release();
				app.connecting = false;
				authenticated = false;
				if (failure instanceof ApiError && failure.status === 403) authError = 'Ovaj Google račun nema pristup. Odaberi drugi račun na gumbu za prijavu.';
				// 401 is the expected "not signed in"; anything else is a failure behind the sign-in screen
				else if (!(failure instanceof ApiError && failure.status === 401)) console.error('sign-in check failed', failure);
			});
	});

	const tabs = [
		{ href: '/', label: 'Pregled', icon: 'M4 20V9l8-6 8 6v11H4z' },
		{ href: '/transactions', label: 'Transakcije', icon: 'M5 6h14M5 12h14M5 18h9' },
		{ href: '/analysis', label: 'Analiza', icon: 'M4 19h16M6 16V9M11 16V5M16 16v-6' },
		{ href: '/recap', label: 'Mjesečni', icon: 'M6 3h9l4 4v14H6zM9 12h6M9 16h6' },
		{ href: '/more', label: 'Više', icon: 'M6 12h.01M12 12h.01M18 12h.01' }
	];
	const MORE = ['/more', '/settings', '/anomalies', '/investments', '/goals', '/year', '/events'];
	const usesMonth = $derived(!['/analysis', ...MORE].some((prefix) => page.url.pathname.startsWith(prefix)));
	$effect(() => {
		document.body.classList.toggle('no-strip', !usesMonth);
	});
	const active = (href: string) =>
		href === '/'
			? page.url.pathname === '/'
			: page.url.pathname.startsWith(href) || (href === '/more' && [...MORE, '/categories'].some((prefix) => page.url.pathname.startsWith(prefix)));

	// the installed app has no browser back gesture on iOS: a swipe from the left edge on a
	// screen below the tabs goes back, as a native app would (BACKLOG Native 2)
	const EDGE = 24;
	let swipe = $state<{ x: number; y: number; distance: number } | null>(null);
	const isTab = () => tabs.some((tab) => tab.href === page.url.pathname);
	function swipeStart(event: TouchEvent) {
		const touch = event.touches[0];
		// an open sheet is closed by the same gesture, on a tab too (lib/modal.ts owns its history entry)
		swipe = touch.clientX <= EDGE && (!isTab() || !!page.state.sheet) && history.length > 1 ? { x: touch.clientX, y: touch.clientY, distance: 0 } : null;
	}
	function swipeMove(event: TouchEvent) {
		if (!swipe) return;
		const touch = event.touches[0];
		if (Math.abs(touch.clientY - swipe.y) > 40) swipe = null;
		else swipe.distance = Math.max(0, touch.clientX - swipe.x);
	}
	function swipeEnd() {
		if (swipe && swipe.distance > 80) history.back();
		swipe = null;
	}
</script>

<svelte:window ontouchstart={swipeStart} ontouchmove={swipeMove} ontouchend={swipeEnd} ontouchcancel={() => (swipe = null)} />
{#if swipe && swipe.distance > 8}
	<div class="back-hint" style="opacity:{Math.min(swipe.distance / 80, 1)};transform:translate({Math.min(swipe.distance, 80) - 40}px,-50%)" aria-hidden="true">‹</div>
{/if}

{#if isSlow}<div class="loading-bar" role="progressbar" aria-label="Učitavam"></div>{/if}
{#if authenticated === false}
	<main class="page">
		<Login />
		{#if authError}<ErrorLine message={authError} />{/if}
	</main>
{:else}
	<!-- rendered before /api/me answers: the frame is on screen at once, numbers follow -->
	{@render children()}

	<!-- the month strip only where the month means something (UX review 3, top 2); on a desktop CSS
	     moves it from above the nav to a band above the page header -->
	{#if page.url.pathname.startsWith('/recap')}<MonthStrip months={app.months} selected={recapMonth.key} onselect={(key) => recapMonth.set(key)} />
	{:else if usesMonth}<MonthStrip months={app.months} />{/if}
	<nav class="nav" aria-label="Glavna navigacija">
		<div class="nav-inner">
			{#each tabs as tab}
				{@const signals = tab.href === '/more' ? app.openSignals : 0}
				<a href={tab.href} class:active={active(tab.href)} aria-current={active(tab.href) ? 'page' : undefined} aria-label={signals > 0 ? `${tab.label}, ${plural(signals, 'otvoren signal', 'otvorena signala', 'otvorenih signala')}` : undefined}>
					<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={tab.icon} /></svg>
					{tab.label}
					{#if tab.href === '/transactions' && app.needsLook > 0}<span class="badge" aria-label="{app.needsLook} bez kategorije">{app.needsLook > 99 ? '99+' : app.needsLook}</span>{/if}
					<!-- the running month's open Neobično signals (owner, 2026-09-24): nothing new hides behind Više -->
					{#if signals > 0}<span class="badge" aria-hidden="true">{signals > 99 ? '99+' : signals}</span>{/if}
				</a>
			{/each}
		</div>
	</nav>
	<Toast />
{/if}

<style>
	.back-hint {
		position: fixed;
		left: 0;
		top: 50%;
		z-index: 50;
		width: 40px;
		height: 40px;
		border-radius: 50%;
		display: grid;
		place-items: center;
		background: var(--ink);
		color: var(--page);
		font-size: 1.4rem;
		pointer-events: none;
	}
</style>
