import { test, expect, type Page } from '@playwright/test';
import fs from 'node:fs';

// Mechanical UI audit (after the owner's ui-test-loop skill): selectors cannot see jitter or
// clipped text, so every screen is measured: horizontal overflow, text clipped without an
// ellipsis, and bounding-box stability across the interactions a person makes (a month switch,
// a filter). Screenshots land in test-results/shots for a human look. Read-only.

const SHOTS = 'test-results/shots';
fs.mkdirSync(SHOTS, { recursive: true });

type Box = { x: number; y: number; w: number; h: number };
const boxes = (page: Page, selector: string) =>
	page.$$eval(selector, (els) =>
		els.slice(0, 40).map((e) => {
			const b = e.getBoundingClientRect();
			return { x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height) };
		})
	);

const clippedText = (page: Page) =>
	page.evaluate(() => {
		const out: string[] = [];
		for (const el of document.querySelectorAll<HTMLElement>('main *')) {
			if (el.classList.contains('sr-only')) continue; // screen-reader text is 1px on purpose
			if (!el.childElementCount && el.textContent?.trim() && el.scrollWidth > el.clientWidth + 1) {
				const cs = getComputedStyle(el);
				if (cs.textOverflow !== 'ellipsis' && cs.overflow !== 'visible' && cs.webkitLineClamp === 'none')
					out.push(`${el.tagName.toLowerCase()}.${[...el.classList].join('.')}: ${el.textContent.trim().slice(0, 40)}`);
			}
		}
		return out;
	});

const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

const stable = (before: Box[], after: Box[], what: string) => {
	expect(after.length, `${what}: element count changed`).toBe(before.length);
	before.forEach((b, i) => {
		const a = after[i];
		expect(Math.abs(a.y - b.y), `${what}: element ${i} moved vertically by ${a.y - b.y}px`).toBeLessThanOrEqual(1);
		expect(Math.abs(a.x - b.x), `${what}: element ${i} moved horizontally`).toBeLessThanOrEqual(1);
	});
};

const name = (page: Page) => ((page.viewportSize()?.width ?? 1000) < 700 ? 'phone' : 'desktop');

for (const path of ['/', '/transactions', '/analysis', '/analysis?cmp=prev', '/analysis?by=merchant', '/anomalies', '/investments', '/goals', '/events', '/anomalies#pretplate', '/year', '/more', '/recap', '/settings']) {
	test(`audit ${path}: no overflow, no clipped text, screenshot`, async ({ page }) => {
		await page.goto(path);
		await page.waitForLoadState('networkidle');
		await page.waitForTimeout(400);
		expect(await overflow(page), `${path} scrolls horizontally`).toBeLessThanOrEqual(1);
		const clipped = await clippedText(page);
		expect(clipped, `${path} clips text without an ellipsis`).toEqual([]);
		// a separator must breathe on both sides ("Zdravlje ·1×" reads as a typo)
		const tight = await page.evaluate(() => (document.querySelector('main')?.innerText ?? '').replace(/·{2,}\d*/g, '').match(/[^\s]·|·[^\s]/g) ?? []);
		expect(tight, `${path} has a "·" without a space`).toEqual([]);
		// a control outside <main> is leftover markup (UX review 4, top 1)
		expect(await page.$$eval('body > button, body > .chip, body > a', (els) => els.length), `${path} has a control outside the page`).toBe(0);
		await page.screenshot({ path: `${SHOTS}/${name(page)}${path.replace(/[^a-z0-9]+/gi, '_') || '_home'}.png`, fullPage: true });
	});
}

test('Pregled: switching the month moves nothing but the numbers', async ({ page }) => {
	await page.goto('/');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(400);
	const sel = 'main .section, main .totals, main .todo, nav, .strip';
	const before = await boxes(page, sel);
	// the previous month sits left of the active one in the strip
	const active = page.locator('.strip button.active');
	const prev = active.locator('xpath=preceding-sibling::button[1]');
	if ((await prev.count()) === 0) test.skip(true, 'only one month');
	await prev.click();
	await page.waitForTimeout(150);
	stable(before, await boxes(page, sel), 'while loading');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(400);
	stable(before, await boxes(page, sel), 'after loading');
	await expect(page.locator('.totals')).toBeVisible();
	await page.screenshot({ path: `${SHOTS}/${name(page)}_home_prev_month.png`, fullPage: true });
});

// every explanation in Postavke lives in a sheet now: open each one and measure it
test('Postavke: every sheet opens, fits and is readable', async ({ page }) => {
	await page.goto('/settings');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(400);
	const sheets: [string, () => Promise<void>][] = [
		['bank', async () => page.getByRole('button', { name: 'Još radnji' }).first().click()],
		['broker', async () => page.getByRole('button', { name: 'Još radnji' }).last().click()],
		['recap', async () => page.getByRole('button', { name: /Mjesečni pregled/ }).click()],
		['account', async () => page.locator('.accounts .item').first().click()]
	];
	for (const [what, open] of sheets) {
		await open();
		await page.waitForTimeout(200);
		await expect(page.locator('.sheet')).toBeVisible();
		expect(await overflow(page), `sheet ${what} scrolls horizontally`).toBeLessThanOrEqual(1);
		expect(await clippedText(page), `sheet ${what} clips text`).toEqual([]);
		await page.screenshot({ path: `${SHOTS}/${name(page)}_settings_sheet_${what}.png` });
		await page.locator('.sheet-backdrop').click();
		await page.waitForTimeout(150);
	}
	await expect(page.locator('.sheet')).toHaveCount(0);
});

test('Transakcije: a filter does not move the header or the search', async ({ page }) => {
	await page.goto('/transactions');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(400);
	const sel = 'main header, main input[type=search], main .chips';
	const before = await boxes(page, sel);
	await page.getByRole('button', { name: /Treba pogledati/ }).click();
	await page.waitForTimeout(150);
	stable(before, await boxes(page, sel), 'while loading');
	await page.waitForLoadState('networkidle');
	stable(before, await boxes(page, sel), 'after loading');
});

// one screenshot per theme preset, so a palette change is reviewed from pictures, not from CSS
import presets from '../src/lib/theme/presets.json' with { type: 'json' };
for (const id of Object.keys(presets.presets)) {
	test(`theme ${id}: Pregled and Transakcije screenshots`, async ({ page }) => {
		await page.addInitScript((t) => localStorage.setItem('financier.theme', t), id);
		for (const path of ['/', '/transactions']) {
			await page.goto(path);
			await page.waitForLoadState('networkidle');
			await page.waitForTimeout(400);
			expect(await page.evaluate(() => document.documentElement.dataset.theme)).toBe(id);
			await page.screenshot({ path: `${SHOTS}/${name(page)}${path.replace(/\//g, '_') || '_home'}.${id}.png`, fullPage: true });
		}
	});
}

// snappy: on a warm app every tab switch shows its numbers within 100 ms and never a placeholder
test('tab switch: numbers within 100 ms, no placeholder, no loading bar', async ({ page }) => {
	await page.goto('/');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(1500); // bootstrap + idle prefetch done
	const tabs: [string, string][] = [
		['Transakcije', 'main .meta'],
		['Analiza', '.totals .num.big'],
		['Mjesečni', 'main h2'],
		['Pregled', '.totals .num.big']
	];
	const times: Record<string, number> = {};
	for (const [label, sel] of tabs) {
		await page.locator('nav a', { hasText: label }).click();
		// measured inside the page: from the click's first frame until the selector carries digits
		times[label] = await page.evaluate(
			([sel]) =>
				new Promise<number>((resolve) => {
					const t0 = performance.now();
					const tick = () => {
						const el = document.querySelector(sel);
						if (el && /\d/.test(el.textContent ?? '')) return resolve(performance.now() - t0);
						if (performance.now() - t0 > 3000) return resolve(9999);
						requestAnimationFrame(tick);
					};
					tick();
				}),
			[sel]
		);
		expect(await page.locator('.skeleton').count(), `${label}: placeholder block`).toBe(0);
		expect(await page.locator('.loading-bar').count(), `${label}: loading bar on a warm switch`).toBe(0);
	}
	console.log('time to numbers (ms):', JSON.stringify(times));
	for (const [label, ms] of Object.entries(times)) expect(ms, `${label}: ${ms} ms to numbers`).toBeLessThan(100);
});

test('Pregled: previous month is prefetched, so the switch is instant', async ({ page }) => {
	await page.goto('/');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(1500);
	const active = page.locator('.strip button.active');
	const prev = active.locator('xpath=preceding-sibling::button[1]');
	if ((await prev.count()) === 0) test.skip(true, 'only one month');
	const before = await page.locator('.totals .num.big').textContent();
	const key = await prev.getAttribute('data-k');
	// the month itself is cached; a request for its own neighbour is the prefetch moving along
	const requests: string[] = [];
	page.on('request', (r) => r.url().includes(`/api/months/${key}/`) && requests.push(r.url()));
	await prev.click();
	await page.waitForTimeout(120);
	expect(await page.locator('.totals .num.big').textContent(), 'numbers changed within 120 ms').not.toBe(before);
	expect(requests, 'no request for a prefetched month').toEqual([]);
});

// taps that must not move the frame: a column on Pregled, the measure on Analiza, the Osvježi slot
test('taps on Pregled and Analiza move nothing above the fold', async ({ page }) => {
	await page.goto('/');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(600);
	const sel = 'main header, main .section-head, main .totals, main .cols-wrap, nav, .strip';
	const before = await boxes(page, sel);
	await page.locator('main .cols .col').first().click();
	await page.waitForTimeout(400);
	stable(before, await boxes(page, sel), 'after tapping a month column');
	await page.goto('/analysis');
	await page.waitForLoadState('networkidle');
	await page.waitForTimeout(600);
	const asel = 'main header, main .seg[role=tablist], main .totals';
	const abefore = await boxes(page, asel);
	for (const label of ['Prihodi', 'Ostaje', 'Stanje', 'Potrošnja']) {
		await page.locator('main .seg button', { hasText: label }).click();
		await page.waitForTimeout(300);
		stable(abefore, await boxes(page, asel), `after choosing ${label}`);
	}
});
