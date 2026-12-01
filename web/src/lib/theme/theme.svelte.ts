// Theme choice per device: a preset id from presets.json or 'auto' (follow the system). The
// inline script in app.html applies the stored choice before first paint; this store keeps the
// attribute and the browser chrome colour in step afterwards.
import presets from './presets.json';

const KEY = 'financier.theme';
export type ThemeId = keyof typeof presets.presets | 'auto';
export const themeOptions: { id: ThemeId; label: string }[] = [
	...Object.entries(presets.presets).map(([id, preset]) => ({ id: id as ThemeId, label: preset.label })),
	{ id: 'auto', label: 'Kao sustav' }
];
const DEFAULT_THEME: ThemeId = presets.default.light as ThemeId;

function stored(): ThemeId {
	try {
		const storedTheme = localStorage.getItem(KEY);
		if (storedTheme === 'auto' || (storedTheme && storedTheme in presets.presets)) return storedTheme as ThemeId;
	} catch (error) {
		// storage blocked (private mode): the default theme applies
		if (!(error instanceof DOMException)) throw error;
	}
	return DEFAULT_THEME;
}

export function applyTheme(id: ThemeId) {
	const root = document.documentElement;
	if (id === 'auto') root.removeAttribute('data-theme');
	else root.dataset.theme = id;
	const page = getComputedStyle(root).getPropertyValue('--page').trim();
	document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')?.setAttribute('content', page);
}

class ThemeState {
	id = $state<ThemeId>(stored());
	set(id: ThemeId) {
		this.id = id;
		try {
			localStorage.setItem(KEY, id);
		} catch (error) {
			// storage blocked (private mode): the theme holds for this visit only
			if (!(error instanceof DOMException)) throw error;
		}
		applyTheme(id);
	}
}

export const theme = new ThemeState();
