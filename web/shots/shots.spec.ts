import { test, expect, type Page } from '@playwright/test';
import fs from 'node:fs';

// Screenshot harness for a UX review (ui-test-loop): every screen and the sheets people open, on the
// dev project's invented data, light and dark, with the mechanical audits (horizontal overflow,
// text clipped without an ellipsis). Writes PNGs and audit.json to test-results/review/.
// Run: cd web && npx playwright test -c playwright.shots.config.ts

const OUT = 'test-results/review';
fs.mkdirSync(OUT, { recursive: true });
const findings: Record<string, unknown> = {};

const clipped = (page: Page) =>
	page.evaluate(() => {
		const out: string[] = [];
		for (const el of document.querySelectorAll<HTMLElement>('main *, .sheet *')) {
			if (el.classList.contains('sr-only')) continue;
			if (!el.childElementCount && el.textContent?.trim() && el.scrollWidth > el.clientWidth + 1) {
				const cs = getComputedStyle(el);
				if (cs.textOverflow !== 'ellipsis' && cs.overflow !== 'visible') out.push(el.textContent.trim().slice(0, 50));
			}
		}
		return out;
	});

type Shot = { name: string; path: string; act?: (page: Page) => Promise<void> };
const SHOTS: Shot[] = [
	{ name: 'pregled', path: '/' },
	{ name: 'pregled-pitaj', path: '/', act: (p) => p.getByRole('button', { name: /^Pitaj:/ }).click() },
	{ name: 'pregled-keks', path: '/', act: (p) => p.getByRole('button', { name: /Keks uplate/ }).click() },
	{ name: 'transakcije', path: '/transactions' },
	{ name: 'transakcija-sheet', path: '/transactions', act: (p) => p.locator('main .list .item').first().click() },
	{ name: 'analiza', path: '/analysis' },
	{ name: 'analiza-stanje', path: '/analysis', act: (p) => p.getByRole('button', { name: 'Stanje', exact: true }).click() },
	{ name: 'mjesecni', path: '/recap' },
	{ name: 'vise', path: '/more' },
	{ name: 'kategorije', path: '/categories' },
	{ name: 'analiza-trgovci', path: '/analysis?by=merchant' },
	{ name: 'neobicno', path: '/anomalies' },
	{ name: 'ciljevi', path: '/goals' },
	{ name: 'ciljevi-sheet', path: '/goals', act: (p) => p.getByRole('button', { name: /Postavi cilj|Novi/ }).first().click() },
	{ name: 'godina', path: '/year' },
	{ name: 'ulaganja', path: '/investments' },
	{ name: 'putovanja', path: '/events' },
	{ name: 'putovanje-sheet', path: '/events', act: (p) => p.getByRole('button', { name: /Dodaj putovanje|Novo/ }).first().click() },
	{ name: 'postavke', path: '/settings' }
];

for (const theme of ['ocean-light', 'ocean-dark']) {
	for (const s of SHOTS) {
		test(`${s.name} ${theme}`, async ({ page }, info) => {
			await page.addInitScript((t) => localStorage.setItem('financier.theme', t), theme);
			await page.goto(s.path);
			await page.waitForLoadState('networkidle');
			if (s.act) {
				await s.act(page);
				await page.waitForTimeout(400);
			}
			const file = `${OUT}/${info.project.name}-${theme.replace('ocean-', '')}-${s.name}.png`;
			await page.screenshot({ path: file, fullPage: !s.act });
			const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
			findings[file] = { overflow, clipped: await clipped(page) };
			fs.writeFileSync(`${OUT}/audit-${info.project.name}.json`, JSON.stringify(findings, null, 1));
			expect(overflow, `${s.name}: horizontal overflow`).toBeLessThanOrEqual(1);
		});
	}
}
