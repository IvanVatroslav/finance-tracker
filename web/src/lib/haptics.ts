/**
 * A short buzz where a phone would buzz: a choice landing, a pull crossing its threshold.
 *
 * `navigator.vibrate` is Android only - iOS Safari has no vibration API at all, so on an iPhone
 * these are silent. That is fine: they are a nicety, never the feedback itself (a state change is
 * always visible too).
 */
const canVibrate = () => typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function';

/** A choice landed: a category picked, a switch flipped. */
export function tap() {
	if (canVibrate()) navigator.vibrate(8);
}

/** A gesture reached the point where letting go does something. */
export function bump() {
	if (canVibrate()) navigator.vibrate(14);
}
