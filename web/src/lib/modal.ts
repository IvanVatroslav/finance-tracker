import { tick, untrack } from 'svelte';
import { pushState, replaceState } from '$app/navigation';
import { page } from '$app/state';
import { toast } from '$lib/toast.svelte';

// A sheet closed by tap gives its history entry back one tick later, so a sheet opened in the
// same tick (one Postavke sheet swapped for another) takes that entry over instead of stacking.
// Module-level on purpose: there is one history per tab, and at most one hand-over in flight.
let pendingBack: ReturnType<typeof setTimeout> | null = null;

/** A modal is open: the page behind it does not scroll, Escape closes it, and it owns a history
 * entry (UX review 6, top 5): back (the Android button, the iOS edge swipe) closes the sheet
 * instead of leaving the screen, and a close by tap takes the entry back, so the next back
 * leaves as usual. Call inside its own $effect and return the result, which undoes all of it.
 * A sheet that opens also takes the toast away: its Poništi belongs to the previous edit.
 * Pass `() => onclose()`: the effect must not re-run when a parent hands in a new function. */
export function holdModal(onclose: () => void): () => void {
	return untrack(() => {
		toast.hide();
		const overflow = document.body.style.overflow;
		document.body.style.overflow = 'hidden';
		const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onclose();
		const claimsEntry = pendingBack !== null;
		if (pendingBack !== null) {
			clearTimeout(pendingBack);
			pendingBack = null;
		}
		let depth = 0;
		let hasEntry = false;
		let isClosed = false;
		// after a tick: a sheet open from the first render (?add=1) would write history before the
		// router exists, which SvelteKit refuses
		tick().then(() => {
			if (isClosed) return;
			// sheets stack: each knows its depth and closes when back goes below it
			depth = (page.state.sheet ?? 0) + (claimsEntry ? 0 : 1);
			try {
				if (claimsEntry) replaceState('', { sheet: depth });
				else pushState('', { sheet: depth });
				hasEntry = true;
			} catch (failure) {
				// dev only: SvelteKit refuses until the router has started; the sheet then works without back
				if (!(failure instanceof Error && failure.message.includes('before router is initialized'))) throw failure;
			}
		});
		const onPop = () => {
			if (!hasEntry || (page.state.sheet ?? 0) >= depth) return;
			hasEntry = false;
			onclose();
		};
		window.addEventListener('keydown', onKey);
		window.addEventListener('popstate', onPop);
		return () => {
			isClosed = true;
			document.body.style.overflow = overflow;
			window.removeEventListener('keydown', onKey);
			window.removeEventListener('popstate', onPop);
			if (!hasEntry) return;
			pendingBack = setTimeout(() => {
				pendingBack = null;
				// a navigation from the sheet (goto with replaceState) already left this entry
				if (page.state.sheet === depth) history.back();
			}, 0);
		};
	});
}
