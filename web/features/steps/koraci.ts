import { readFile } from 'node:fs/promises';
import { expect, type APIRequestContext, type Download, type Page } from '@playwright/test';
import { createBdd } from 'playwright-bdd';

// Steps for the Croatian journeys. Amounts are matched loosely on spaces: money() prints a
// no-break space before € and a thousands dot, the feature files are written with plain spaces.
const { Given, When, Then } = createBdd();

const loose = (text: string) => new RegExp(text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/ /g, '[\\s\\u00a0\\u202f]'), 'i');
const monthBack = (n: number) => {
	const d = new Date();
	const m = new Date(d.getFullYear(), d.getMonth() - n, 1);
	return `${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, '0')}`;
};
const firstRow = (page: Page) => page.locator('main .list .item').first();

Given('otvorim {string}', async ({ page }, path: string) => {
	await page.goto(path);
});

Given('otvorim transakcije s pretragom {string} za ovaj mjesec', async ({ page }, q: string) => {
	await page.goto(`/transactions?q=${encodeURIComponent(q)}&month=${monthBack(0)}`);
	await expect(firstRow(page)).toBeVisible();
});

Given('otvorim transakcije s pretragom {string} za mjesec od prije {int} mjeseca', async ({ page }, q: string, n: number) => {
	await page.goto(`/transactions?q=${encodeURIComponent(q)}&month=${monthBack(n)}`);
	await expect(firstRow(page)).toBeVisible();
});

Given('otvorim transakcije koje treba pogledati za mjesec od prije {int} mjeseca', async ({ page }, n: number) => {
	await page.goto(`/transactions?uncategorized=1&month=${monthBack(n)}`);
	await expect(firstRow(page)).toBeVisible();
});

const MONTHS = ['siječanj', 'veljača', 'ožujak', 'travanj', 'svibanj', 'lipanj', 'srpanj', 'kolovoz', 'rujan', 'listopad', 'studeni', 'prosinac'];

// Pregled has no month in its address: the month is picked on the strip, as a person does
When('otvorim Pregled za mjesec od prije {int} mjeseca', async ({ page }, n: number) => {
	await page.goto('/');
	const [y, m] = monthBack(n).split('-').map(Number);
	await page.getByRole('button', { name: `${MONTHS[m - 1]} ${y}` }).click();
	await expect(page.locator('main').getByText(new RegExp(`${MONTHS[m - 1]} ${y}`, 'i')).first()).toBeVisible();
});

// every read fails as a 500 would; sign-in still works, so the app gets as far as its screens
Given('poslužitelj ne odgovara', async ({ page }) => {
	await page.route(/\/api\/(?!me$)/, (route) => route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"test"}' }));
});

When('poslužitelj opet radi', async ({ page }) => {
	await page.unrouteAll();
});

Then('vidim grešku s gumbom {string}', async ({ page }, name: string) => {
	const line = page.locator('main').getByRole('alert');
	await expect(line).toBeVisible();
	await expect(line.getByRole('button', { name, exact: true })).toBeVisible();
});

Then('ne vidim grešku', async ({ page }) => {
	await expect(page.locator('main').getByRole('alert')).toHaveCount(0);
});

// the browser's back (Android button): same-document entries included, so no wait for a load
When('se vratim natrag', async ({ page }) => {
	await page.evaluate(() => history.back());
});

When('dodirnem pokraj sheeta', async ({ page }) => {
	await page.getByRole('button', { name: 'Zatvori' }).click({ position: { x: 20, y: 20 } });
});

When('otvorim prvu transakciju', async ({ page }) => {
	await firstRow(page).click();
	await expect(page.getByRole('dialog', { name: 'Odaberi kategoriju' })).toBeVisible();
});

When('odaberem kategoriju {string}', async ({ page }, name: string) => {
	await page.getByRole('dialog', { name: 'Odaberi kategoriju' }).getByRole('button', { name, exact: true }).click();
	await expect(page.getByRole('dialog', { name: 'Odaberi kategoriju' })).toBeHidden();
});

When('uključim {string}', async ({ page }, label: string) => {
	const toggle = page.getByRole('switch', { name: loose(label) });
	await toggle.click();
	await expect(toggle).toHaveAttribute('aria-checked', 'true');
	// a switch saves at once and says so in the toast, with Poništi
	const toast = page.getByRole('status').filter({ hasText: loose(label) });
	await expect(toast).toBeVisible();
	await expect(toast.getByRole('button', { name: 'Poništi', exact: true })).toBeVisible();
});

When('isključim {string}', async ({ page }, label: string) => {
	const toggle = page.getByRole('switch', { name: loose(label) });
	await toggle.click();
	await expect(toggle).toHaveAttribute('aria-checked', 'false');
});

Then('poruka stoji iznad sheeta', async ({ page }) => {
	const toast = (await page.locator('.toast').boundingBox())!;
	const sheet = (await page.getByRole('dialog').boundingBox())!;
	expect(toast.y + toast.height).toBeLessThanOrEqual(sheet.y);
});

Then('nema poruke', async ({ page }) => {
	await expect(page.locator('.toast')).toHaveCount(0);
});

Then('prekidač {string} je isključen', async ({ page }, label: string) => {
	await expect(page.getByRole('switch', { name: loose(label) })).toHaveAttribute('aria-checked', 'false');
});

Then('prva transakcija nema oznaku {string}', async ({ page }, label: string) => {
	await expect(firstRow(page).locator('.sub')).not.toContainText(loose(label));
});

// a sheet closed by a tap or Escape gives its history entry back a tick later (lib/modal.ts); wait
// for it, or the next back or goto races that history.back() and one of them is lost
const expectSheetClosed = async (page: Page) => {
	await expect(page.getByRole('dialog')).toBeHidden();
	await expect.poll(() => page.evaluate(() => history.state?.['sveltekit:states']?.sheet ?? 0)).toBe(0);
};

When('zatvorim sheet', async ({ page }) => {
	await page.keyboard.press('Escape');
	await expectSheetClosed(page);
});

When('kliknem {string}', async ({ page }, name: string) => {
	// a link in Više carries its subtitle in its name: match its start
	const starts = new RegExp(`^${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`);
	await page.getByRole('button', { name, exact: true }).or(page.getByRole('link', { name: starts })).first().click();
});

When('potvrdim i kliknem {string}', async ({ page }, name: string) => {
	page.once('dialog', (d) => d.accept());
	await page.getByRole('button', { name, exact: true }).click();
});

When('upišem {string} u {string}', async ({ page }, text: string, field: string) => {
	await page.getByRole('textbox', { name: field, exact: true }).fill(text);
});

When('odaberem dane putovanja od {int}. do {int}. prošlog mjeseca', async ({ page }, a: number, b: number) => {
	const m = monthBack(1);
	await page.getByLabel('Od', { exact: true }).fill(`${m}-${String(a).padStart(2, '0')}`);
	await page.getByLabel('Do', { exact: true }).fill(`${m}-${String(b).padStart(2, '0')}`);
});

When('odznačim {string}', async ({ page }, name: string) => {
	const box = page.getByRole('checkbox', { name: loose(`Pripada: ${name}`) });
	await box.uncheck();
	await expect(box).not.toBeChecked();
});

When('otvorim cilj {string}', async ({ page }, name: string) => {
	await page.locator('main').getByText(name, { exact: true }).click();
});

Then('prva transakcija ima oznaku {string}', async ({ page }, label: string) => {
	await expect(firstRow(page).locator('.sub')).toContainText(loose(label));
});

Then('vidim tekst {string}', async ({ page }, text: string) => {
	await expect(page.locator('main').getByText(loose(text)).first()).toBeVisible();
});

Then('ne vidim tekst {string}', async ({ page }, text: string) => {
	await expect(page.locator('main').getByText(loose(text))).toHaveCount(0);
});

Then('vidim naslov {string}', async ({ page }, name: string) => {
	await expect(page.getByRole('heading', { name, exact: true })).toBeVisible();
});

// touch targets: every element the selector finds, at least `px` tall (and wide, when asked)
const expectTargets = async (page: Page, path: string, selector: string, px: number, isWideToo: boolean) => {
	await page.goto(path);
	const targets = page.locator(selector);
	await expect(targets.first()).toBeVisible();
	for (const box of await targets.evaluateAll((elements) => elements.map((element) => element.getBoundingClientRect().toJSON()))) {
		expect(box.height, `${selector} on ${path} is ${box.height}px tall`).toBeGreaterThanOrEqual(px);
		if (isWideToo) expect(box.width, `${selector} on ${path} is ${box.width}px wide`).toBeGreaterThanOrEqual(px);
	}
};

Then('na {string} je svaki {string} barem {int} px u oba smjera', async ({ page }, path: string, selector: string, px: number) => {
	await expectTargets(page, path, selector, px, true);
});

Then('na {string} je svaki {string} visok barem {int} px', async ({ page }, path: string, selector: string, px: number) => {
	await expectTargets(page, path, selector, px, false);
});

When('u polju {string} odaberem {string}', async ({ page }, field: string, label: string) => {
	await page.getByRole('combobox', { name: field, exact: true }).selectOption({ label });
});

When('u sheetu kliknem {string}', async ({ page }, name: string) => {
	await page.getByRole('dialog').getByRole('button', { name, exact: true }).click();
});

Then('sheet nema gumb {string}', async ({ page }, name: string) => {
	await expect(page.getByRole('dialog')).toBeVisible();
	await expect(page.getByRole('dialog').getByRole('button', { name, exact: true })).toHaveCount(0);
});

Then('polje {string} ima {string}', async ({ page }, name: string, value: string) => {
	await expect(page.getByRole('textbox', { name, exact: true })).toHaveValue(value);
});

Then('ne vidim naslov {string}', async ({ page }, name: string) => {
	await expect(page.getByRole('heading', { name, exact: true })).toHaveCount(0);
});

Then('ukupno je {string}', async ({ page }, amount: string) => {
	await expect(page.locator('main .big')).toHaveText(loose(amount));
});

const list = (text: string) => text.split(',').map((x) => x.trim());
const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

Then('vidim iznos u eurima', async ({ page }) => {
	await expect(page.locator('main').getByText(/€/).first()).toBeVisible();
});

Then('navigacija ima {string}', async ({ page }, names: string) => {
	for (const name of list(names)) {
		// the accessible name may carry a badge ("Transakcije 5")
		await expect(page.locator('nav').getByRole('link', { name: new RegExp(`^${name}`) }).first()).toBeVisible();
	}
});

When('kliknem zadatak bez kategorije', async ({ page }) => {
	await page.locator('a.todo').first().click();
});

Then('adresa sadrži {string}', async ({ page }, part: string) => {
	await expect(page).toHaveURL(new RegExp(escape(part)));
});

Then('adresa završava s {string}', async ({ page }, end: string) => {
	await expect(page).toHaveURL(new RegExp(`${escape(end)}$`));
});

Then('filter {string} je uključen', async ({ page }, name: string) => {
	await expect(page.getByRole('button', { name: new RegExp(escape(name)) })).toHaveClass(/active/);
});

Then('vidim polje {string}', async ({ page }, name: string) => {
	await expect(page.getByRole('searchbox', { name }).or(page.getByRole('textbox', { name }))).toBeVisible();
});

Then('vidim gumb {string}', async ({ page }, name: string) => {
	await expect(page.getByRole('button', { name: new RegExp(`^${escape(name)}`) }).first()).toBeVisible();
});

Then('gumb {string} je isključen', async ({ page }, name: string) => {
	await expect(page.getByRole('dialog').getByRole('button', { name, exact: true })).toBeDisabled();
});

Then('sheet nudi kategorije {string}', async ({ page }, names: string) => {
	const sheet = page.getByRole('dialog', { name: 'Odaberi kategoriju' });
	for (const name of list(names)) await expect(sheet.getByRole('button', { name, exact: true })).toBeVisible();
});

Then('gumb {string} je visok barem {int} px', async ({ page }, name: string, px: number) => {
	const box = await page.getByRole('dialog').getByRole('button', { name, exact: true }).boundingBox();
	expect(box?.height ?? 0).toBeGreaterThanOrEqual(px);
});

Then('sheet nudi {string} bez kvačice', async ({ page }, label: string) => {
	await expect(page.getByRole('dialog').getByRole('checkbox', { name: loose(label) })).not.toBeChecked();
});

Then('sheet je zatvoren', async ({ page }) => {
	await expectSheetClosed(page);
});

When('zapamtim tablicu', async ({ page, $testInfo }) => {
	await expect(page.locator('table').first()).toBeVisible();
	($testInfo as unknown as { table: string }).table = await page.locator('table').first().innerText();
});

When('odaberem razdoblje {string}', async ({ page }, name: string) => {
	await page.getByRole('button', { name: /Ovaj mjesec/ }).click();
	await page.getByRole('dialog', { name: 'Razdoblje' }).getByRole('button', { name }).click();
});

Then('tablica se promijenila', async ({ page, $testInfo }) => {
	const before = ($testInfo as unknown as { table: string }).table;
	await expect.poll(async () => page.locator('table').first().innerText()).not.toBe(before);
});

// the Keks refunds land on the dinner's day or the day after; dev_data keeps both in this month
type DayTotal = { period: string; spend: number; refunds: number };
const lastDay = (monthKey: string) => {
	const [y, m] = monthKey.split('-').map(Number);
	return `${monthKey}-${String(new Date(y, m, 0).getDate()).padStart(2, '0')}`;
};
Then('u kalendaru Analize dan s povratom pokazuje potrošnju, ne neto', async ({ page, request }) => {
	for (const [n, preset] of [[0, 'month'], [1, 'prev']] as const) {
		const monthKey = monthBack(n);
		const response = await request.get(`/api/analysis?from=${monthKey}-01&to=${lastDay(monthKey)}&granularity=day`);
		expect(response.ok()).toBe(true);
		const refundDay = ((await response.json()).period_totals as DayTotal[]).find((day) => day.refunds > 0);
		if (!refundDay) continue;
		await page.goto(`/analysis?preset=${preset}`);
		const [, m, d] = refundDay.period.split('-').map(Number);
		const cell = page.getByRole('grid', { name: 'Potrošnja po danu' }).getByRole('button', { name: new RegExp(`^${d}\\.${m}\\.,`) });
		const gross = new Intl.NumberFormat('hr-HR', { maximumFractionDigits: 0 }).format(refundDay.spend + refundDay.refunds);
		await expect(cell).toHaveAccessibleName(loose(`${d}.${m}., ${gross} €, povrat`));
		await expect(cell.locator('.refund')).toHaveText('+');
		return;
	}
	throw new Error('dev data has no refund this month or last month');
});

When('kliknem poveznicu odjeljka {string}', async ({ page }, heading: string) => {
	await page.locator('main .section-head').filter({ has: page.getByRole('heading', { name: heading, exact: true }) }).getByRole('link').click();
});

// Trgovci lives in Analiza (2026-09-24): the month's merchant table, scrolled to, with the recurring mark
Then('Analiza pokazuje trgovce mjeseca od prije {int} mjeseca', async ({ page }, n: number) => {
	const monthKey = monthBack(n);
	const [, m] = monthKey.split('-').map(Number);
	await expect(page).toHaveURL(/\/analysis\?.*by=merchant#trgovci$/);
	await expect(page.locator('main .range')).toHaveText(new RegExp(`^1\\.${m}\\. do ${Number(lastDay(monthKey).slice(8))}\\.${m}\\.`));
	await expect(page.getByRole('tab', { name: 'po trgovcu' })).toHaveAttribute('aria-selected', 'true');
	// the table ends the page since the recurring list went to Neobično: scrolled as far as it goes
	await expect(page.locator('#trgovci .tabs')).toBeInViewport();
	await expect(page.locator('main h1')).not.toBeInViewport();
	await expect(page.locator('#trgovci tbody').getByText('ponavljajuće').first()).toBeVisible();
});

// Pretplate lives in Neobično (2026-09-25): one section, found by its own heading
const sectionNamed = (page: Page, name: string) => page.locator('main section').filter({ has: page.getByRole('heading', { name, exact: true, level: 2 }) });

Then('odjeljak {string} pokazuje {string}', async ({ page }, name: string, texts: string) => {
	for (const text of list(texts)) await expect(sectionNamed(page, name).getByText(loose(text)).first()).toBeVisible();
});

Then('odjeljak {string} navodi svakog trgovca jednom', async ({ page }, name: string) => {
	const titles = sectionNamed(page, name).locator('.item .title');
	await expect(titles.first()).toBeVisible();
	const names = (await titles.allTextContents()).map((title) => title.trim().toLowerCase());
	expect(names.filter((title, i) => names.indexOf(title) !== i)).toEqual([]);
});

// a Pretplate sub-list (h3 in a day head, the list right after it): its rows, and its head's total
Then('pod {string} su samo {string} i zbrajaju se u iznos uz naslov', async ({ page }, head: string, names: string) => {
	const headSelector = `.day-head:has(h3:text-is("${head}"))`;
	const block = sectionNamed(page, 'Pretplate').locator(headSelector);
	const rows = sectionNamed(page, 'Pretplate').locator(`${headSelector} + .list .item`);
	await expect(rows.locator('.title')).toHaveText(list(names));
	const headTotal = (await block.locator('.num').innerText()).split('·').map(euros).reduce((sum, amount) => sum + amount, 0);
	const rowTotal = (await rows.locator('.amount').allInnerTexts()).map(euros).reduce((sum, amount) => sum + amount, 0);
	// every figure is rounded to the euro on screen
	expect(Math.abs(rowTotal - headTotal)).toBeLessThanOrEqual((await rows.count()) / 2 + 0.5);
});

Then('odjeljak {string} je na ekranu, spušten do njega', async ({ page }, name: string) => {
	await expect(sectionNamed(page, name).getByRole('heading', { name, exact: true })).toBeInViewport();
	// the page title is scrolled away, or a short page (few signals early in a month) is at its end
	const isScrolledToSection = () =>
		page.evaluate(() => {
			const scroller = document.scrollingElement!;
			const isAtEnd = scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 1;
			return document.querySelector('main h1')!.getBoundingClientRect().bottom <= 0 || isAtEnd;
		});
	await expect.poll(isScrolledToSection).toBe(true);
});

When('kliknem karticu {string}', async ({ page }, name: string) => {
	await page.getByRole('tab', { name }).click();
});

Then('prvi stupac tablice je {string}', async ({ page }, name: string) => {
	await expect(page.locator('th').first()).toHaveText(name);
});

Then('akcija {string} vodi na tog trgovca', async ({ page }, name: string) => {
	await expect(page.locator('main ol').getByRole('link', { name, exact: true })).toHaveAttribute('href', /^\/transactions\?merchant=/);
});

When('kliknem akciju {string}', async ({ page }, name: string) => {
	await page.locator('main ol').getByRole('link', { name, exact: true }).click();
	await expect(page).toHaveURL(/\/transactions\?/);
	await expect(firstRow(page)).toBeVisible();
});

When('osvježim stranicu', async ({ page }) => {
	await page.reload();
	await expect(page.locator('nav')).toBeVisible();
});

const monthName = (n: number) => {
	const [y, m] = monthBack(n).split('-').map(Number);
	return `${MONTHS[m - 1]} ${y}`;
};

When('u traci odaberem mjesec od prije {int} mjeseca', async ({ page }, n: number) => {
	await page.locator('.strip').getByRole('button', { name: monthName(n), exact: true }).click();
});

Then('u traci je odabran mjesec od prije {int} mjeseca', async ({ page }, n: number) => {
	await expect(page.locator('.strip').getByRole('button', { pressed: true })).toHaveAccessibleName(monthName(n));
});

// the strip scrolled so a month hides half under the sticky year label, as a thumb leaves it
When('u traci odaberem mjesec koji je napola pod oznakom godine', async ({ page }) => {
	const strip = page.locator('.strip-inner');
	await expect(strip.getByRole('button').first()).toBeVisible();
	const label = await strip.evaluate(async (inner) => {
		const overlaps = (button: Element) => {
			const box = button.getBoundingClientRect();
			return [...inner.querySelectorAll('.year')].some((year) => {
				const yearBox = year.getBoundingClientRect();
				return yearBox.right > box.left + 8 && yearBox.right < box.right - 8;
			});
		};
		for (let left = inner.scrollWidth; left >= 0; left -= 4) {
			inner.scrollLeft = left;
			await new Promise((resolve) => setTimeout(resolve, 60));
			const hidden = [...inner.querySelectorAll('button')].find(overlaps);
			if (hidden) return hidden.getAttribute('aria-label');
		}
		return null;
	});
	expect(label, 'no scroll position puts a month under the year label').not.toBeNull();
	// a tap on the part still showing, right of the label
	const box = (await strip.getByRole('button', { name: label!, exact: true }).boundingBox())!;
	await page.mouse.click(box.x + box.width - 6, box.y + box.height / 2);
	await expect(strip.getByRole('button', { name: label!, exact: true })).toHaveAttribute('aria-pressed', 'true');
});

Then('odabrani mjesec u traci nije pod oznakom godine', async ({ page }) => {
	const overlap = () =>
		page.locator('.strip-inner').evaluate((inner) => {
			const box = inner.querySelector('button[aria-pressed="true"]')!.getBoundingClientRect();
			return Math.max(0, ...[...inner.querySelectorAll('.year')].map((year) => {
				const yearBox = year.getBoundingClientRect();
				return yearBox.left < box.right ? yearBox.right - box.left : 0;
			}));
		});
	await expect.poll(overlap).toBeLessThanOrEqual(0);
});

Given('ekran je širok {int} px', async ({ page }, width: number) => {
	await page.setViewportSize({ width, height: 800 });
});

Then('traka mjeseci je iznad zaglavlja', async ({ page }) => {
	const strip = (await page.locator('.strip').boundingBox())!;
	const title = (await page.locator('main h1').boundingBox())!;
	expect(strip.y).toBe(0);
	expect(strip.y + strip.height).toBeLessThanOrEqual(title.y);
});

// desktop Transakcije (owner, 2026-09-24): a row opens in a pane beside the list, not in a sheet
const pane = (page: Page) => page.getByRole('region', { name: 'Odaberi kategoriju' });

When('otvorim prvu transakciju u oknu', async ({ page }) => {
	await firstRow(page).click();
	await expect(pane(page)).toBeVisible();
});

Then('okno stoji desno od liste, bez sheeta', async ({ page }) => {
	const row = (await firstRow(page).boundingBox())!;
	const box = (await pane(page).boundingBox())!;
	expect(box.x).toBeGreaterThanOrEqual(row.x + row.width);
	expect(box.y).toBeLessThan(page.viewportSize()!.height);
	await expect(page.getByRole('dialog')).toHaveCount(0);
});

When('u oknu odaberem kategoriju {string}', async ({ page }, name: string) => {
	await pane(page).getByRole('button', { name, exact: true }).click();
	await expect(pane(page)).toBeHidden();
});

Then('poruka nudi {string}', async ({ page }, name: string) => {
	await expect(page.getByRole('status').getByRole('button', { name, exact: true })).toBeVisible();
});

When('pritisnem Escape', async ({ page }) => {
	await page.keyboard.press('Escape');
});

Then('okno je zatvoreno', async ({ page }) => {
	await expect(pane(page)).toBeHidden();
});

Then('fokus je na prvoj transakciji', async ({ page }) => {
	await expect(firstRow(page)).toBeFocused();
});

Then('sheet je dijalog na sredini ekrana', async ({ page }) => {
	const viewport = page.viewportSize()!;
	const box = (await page.getByRole('dialog').boundingBox())!;
	expect(box.y).toBeGreaterThan(0);
	expect(box.y + box.height).toBeLessThan(viewport.height);
	await expect(page.getByRole('dialog').locator('.handle')).toBeHidden();
});

// "1.046 €", "−64 €", "154 € +32 €" -> the first amount as a number
const euros = (text: string) => {
	const match = text.replace(/−/g, '-').match(/-?\+?[\d.]+(,\d+)?/);
	if (!match) throw new Error(`no amount in "${text}"`);
	return Number(match[0].replace('+', '').replace(/\./g, '').replace(',', '.'));
};

Then('redovi po kategorijama zbrajaju se u veliki broj', async ({ page }) => {
	await expect(page.locator('main .bars .bar-row').first()).toBeVisible();
	const headline = euros(await page.locator('main .big').first().innerText());
	const rows = [
		...(await page.locator('main .bars .bar-row .amount').allInnerTexts()),
		...(await page.locator('main .bars .line:not(.total) .amount').allInnerTexts())
	].map(euros);
	// every row is rounded to the euro on screen
	expect(Math.abs(rows.reduce((sum, amount) => sum + amount, 0) - headline)).toBeLessThanOrEqual(rows.length / 2);
	const total = page.locator('main .bars .line.total .amount');
	if (await total.count()) expect(euros(await total.innerText())).toBe(headline);
});

Then('promjena za {string} ista je na Pregledu i u Analizi', async ({ page }, name: string) => {
	await page.goto('/');
	const bar = page.locator('main .bars .bar-row').filter({ hasText: name });
	await expect(bar).toBeVisible();
	const delta = bar.locator('.delta');
	const pregled = (await delta.count()) ? euros(await delta.innerText()) : null;
	await page.goto('/analysis');
	const cell = page.locator('main table tr').filter({ hasText: name }).locator('td').nth(3);
	await expect(cell).toBeVisible();
	const change = (await cell.innerText()).trim();
	// nothing to compare with in the earlier period: no change on Pregled, "novo" in Analiza
	if (change === 'novo') {
		expect(pregled).toBeNull();
		return;
	}
	const analiza = euros(change);
	// Pregled leaves out a change under 5 €
	if (pregled === null) expect(Math.abs(analiza)).toBeLessThan(5);
	else expect(analiza).toBe(pregled);
});

Then('vidim naslove {string}', async ({ page }, names: string) => {
	for (const name of list(names)) await expect(page.getByRole('heading', { name })).toBeVisible();
});

Then('ekrani {string} nemaju vodoravni skrol', async ({ page }, paths: string) => {
	for (const path of list(paths)) {
		await page.goto(path);
		await page.waitForLoadState('networkidle');
		const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
		expect(overflow, `${path} scrolls horizontally by ${overflow}px`).toBeLessThanOrEqual(1);
	}
});

When('povučem prstom s lijevog ruba', async ({ page }) => {
	await expect(page.locator('main h1')).toBeVisible();
	await page.evaluate(() => {
		const at = (x: number) => [new Touch({ identifier: 1, target: document.body, clientX: x, clientY: 400 })];
		const fire = (type: string, x: number) =>
			window.dispatchEvent(new TouchEvent(type, { touches: type === 'touchend' ? [] : at(x), bubbles: true }));
		fire('touchstart', 5);
		fire('touchmove', 60);
		fire('touchmove', 140);
		fire('touchend', 140);
	});
});

Then('stopa štednje ima {int} mjeseci', async ({ page }, n: number) => {
	await expect(page.getByRole('button', { name: /stopa štednje/ })).toHaveCount(n);
});

Then('sheet traži barem {int} € mjesečno', async ({ page }, least: number) => {
	const line = page.getByRole('dialog').getByText(/Treba .*€ mjesečno/);
	await expect(line).toBeVisible();
	const text = await line.innerText();
	expect(Number(text.match(/Treba ([\d.]+)/)?.[1].replace(/\./g, ''))).toBeGreaterThanOrEqual(least);
});

Then('vidim karticu {int}', async ({ page }, n: number) => {
	await expect(page.getByRole('region', { name: new RegExp(`Kartica ${n} od`) })).toBeVisible();
});

When('kliknem zadatak {string}', async ({ page }, name: string) => {
	await page.getByRole('button', { name: new RegExp(escape(name)) }).click();
});

Then('sheet {string} ima gumbe {string}', async ({ page }, sheetName: string, names: string) => {
	const sheet = page.getByRole('dialog', { name: new RegExp(escape(sheetName)) });
	for (const name of list(names)) await expect(sheet.getByRole('button', { name, exact: true })).toBeVisible();
});

Then('prva kvačica u sheetu je uključena', async ({ page }) => {
	await expect(page.getByRole('dialog').getByRole('checkbox').first()).toBeChecked();
});

When('kliknem polje Pitaj', async ({ page }) => {
	await page.getByRole('button', { name: /^Pitaj:/ }).click();
});

Then('polje {string} je u fokusu', async ({ page }, name: string) => {
	await expect(page.getByRole('textbox', { name })).toBeFocused();
});

Then('otvoren je sheet {string}', async ({ page }, name: string) => {
	await expect(page.getByRole('dialog', { name })).toBeVisible();
});

Then('manifest nudi prečace {string}', async ({ request }, urls: string) => {
	const manifest = await (await request.get('/manifest.webmanifest')).json();
	expect(manifest.shortcuts.map((s: { url: string }) => s.url)).toEqual(list(urls));
});

Then('pitanje {string} API odbija s {int}', async ({ request }, question: string, status: number) => {
	expect((await request.post('/api/ask', { data: { question } })).status()).toBe(status);
});

Then('kategorije iz API-ja uključuju {string}', async ({ request }, id: string) => {
	const cats = await (await request.get('/api/categories')).json();
	expect(cats.map((c: { category_id: string }) => c.category_id)).toContain(id);
});

Then('transakcije iz API-ja nose {string}', async ({ request }, fields: string) => {
	const txns = await (await request.get('/api/transactions?limit=5')).json();
	expect(txns.length).toBeGreaterThan(0);
	for (const f of list(fields)) expect(txns[0]).toHaveProperty(f);
});

// Postavke: provider blocks (hairline, not cards), rows with a subtitle, the theme, export and the guarded erase
const card = (page: Page, name: string) => page.locator('main .connection').filter({ hasText: name });
const startsWith = (name: string) => new RegExp(`^${escape(name)}`);
type Tracked = { writes: string[]; erases: number; download?: Download };
const tracked = (testInfo: unknown) => testInfo as Tracked;

Then('kartica banke pokazuje račune i suglasnost iz API-ja', async ({ page, request }) => {
	const response = await request.get('/api/accounts');
	expect(response.ok()).toBe(true);
	const accounts: { product: string | null; nickname: string | null; consent_valid_until: string | null; bank_id: string }[] = await response.json();
	expect(accounts.length).toBeGreaterThan(0);
	const bank = card(page, accounts[0].bank_id);
	for (const account of accounts) await expect(bank).toContainText(account.nickname || account.product || '');
	const [year, month, day] = accounts.map((account) => account.consent_valid_until).filter(Boolean).sort()[0]!.slice(0, 10).split('-');
	const count = accounts.length === 1 ? '1 račun' : `${accounts.length} računa`;
	await expect(bank).toContainText(`${count} · suglasnost do ${Number(day)}. ${Number(month)}. ${year}.`);
});

Then('kartica {string} kaže {string}', async ({ page }, name: string, text: string) => {
	await expect(card(page, name)).toContainText(loose(text));
});

// connecting a bank: no journey may call a bank, so the consent start answers with the address
// /callback sends the browser to once the bank's sign-in is done
type ConsentStarts = { consentBanks: string[] };
Given('prijava u banku je zamijenjena povratkom u aplikaciju', async ({ page, $testInfo }) => {
	const state = $testInfo as unknown as ConsentStarts;
	state.consentBanks = [];
	await page.route(/\/api\/consent\/start/, (route) => {
		state.consentBanks.push(new URL(route.request().url()).searchParams.get('bank') ?? '');
		return route.fulfill({ json: { url: '/settings?consent=ok&skipped=1&pull=1' } });
	});
});

When('u kartici {string} kliknem {string}', async ({ page }, name: string, label: string) => {
	await card(page, name).getByRole('button', { name: label, exact: true }).click();
});

Then('prijava je tražena samo za banku {string}', async ({ $testInfo }, bankId: string) => {
	expect(($testInfo as unknown as ConsentStarts).consentBanks).toEqual([bankId]);
});

When('otvorim red {string}', async ({ page }, name: string) => {
	await page.locator('main').getByRole('button', { name: startsWith(name) }).first().click();
	await expect(page.getByRole('dialog')).toBeVisible();
});

When('označim kvačicu {string}', async ({ page }, name: string) => {
	const box = page.getByRole('dialog').getByRole('checkbox', { name: startsWith(name) });
	await box.check();
	await expect(box).toBeChecked();
});

When('odznačim kvačicu {string}', async ({ page }, name: string) => {
	const box = page.getByRole('dialog').getByRole('checkbox', { name: startsWith(name) });
	await box.uncheck();
	await expect(box).not.toBeChecked();
});

When('ispraznim polje {string}', async ({ page }, field: string) => {
	await page.getByRole('textbox', { name: field, exact: true }).fill('');
});

Then('račun {string} je skriven', async ({ page }, name: string) => {
	await expectSheetClosed(page);
	await expect(page.locator('main .accounts .item').filter({ hasText: name })).toContainText('skriven');
});

Then('račun {string} nije skriven', async ({ page }, name: string) => {
	await expectSheetClosed(page);
	const row = page.locator('main .accounts .item').filter({ hasText: name });
	await expect(row).toBeVisible();
	await expect(row).not.toContainText('skriven');
});

Then('red {string} kaže {string}', async ({ page }, name: string, text: string) => {
	await expect(page.locator('main').getByRole('button', { name: startsWith(name) }).first()).toContainText(loose(text));
});

// a choice in the sheet only marks itself; Spremi writes it
When('u sheetu odaberem {string}', async ({ page }, name: string) => {
	await page.getByRole('dialog').getByRole('button', { name, exact: true }).click();
	await expect(page.getByRole('dialog').getByRole('button', { name, exact: true })).toHaveClass(/active/);
});

Then('sheet kaže {string}', async ({ page }, text: string) => {
	await expect(page.getByRole('dialog')).toContainText(loose(text));
});

When('odaberem temu {string}', async ({ page }, name: string) => {
	const option = page.getByRole('radiogroup', { name: 'Tema' }).getByRole('radio', { name, exact: true });
	await option.click();
	await expect(option).toHaveAttribute('aria-checked', 'true');
});

Then('tema {string} je odabrana', async ({ page }, name: string) => {
	await expect(page.getByRole('radiogroup', { name: 'Tema' }).getByRole('radio', { name, exact: true })).toHaveAttribute('aria-checked', 'true');
});

// the page background as the browser computed it, averaged to one brightness (0 black, 255 white)
const brightness = (page: Page) =>
	page.evaluate(() => {
		const [red, green, blue] = getComputedStyle(document.body).backgroundColor.match(/\d+/g)!.map(Number);
		return (red + green + blue) / 3;
	});

Then('stranica je tamna', async ({ page }) => {
	await expect.poll(() => brightness(page)).toBeLessThan(80);
});

Then('stranica je svijetla', async ({ page }) => {
	await expect.poll(() => brightness(page)).toBeGreaterThan(200);
});

Then('stranica nema svoju temu', async ({ page }) => {
	await expect.poll(() => page.evaluate(() => document.documentElement.hasAttribute('data-theme'))).toBe(false);
});

When('uređaj prijeđe u tamni način', async ({ page }) => {
	await page.emulateMedia({ colorScheme: 'dark' });
});

When('uređaj prijeđe u svijetli način', async ({ page }) => {
	await page.emulateMedia({ colorScheme: 'light' });
});

Given('pratim zahtjeve koji mijenjaju podatke', async ({ page, $testInfo }) => {
	const state = tracked($testInfo);
	state.writes = [];
	page.on('request', (request) => {
		if (request.url().includes('/api/') && !['GET', 'HEAD'].includes(request.method())) state.writes.push(`${request.method()} ${request.url()}`);
	});
});

Then('nijedan zahtjev nije mijenjao podatke', async ({ $testInfo }) => {
	expect(tracked($testInfo).writes).toEqual([]);
});

When('preuzmem sve svoje podatke', async ({ page, $testInfo }) => {
	const download = page.waitForEvent('download');
	await page.locator('main').getByRole('link', { name: startsWith('Preuzmi sve svoje podatke') }).click();
	tracked($testInfo).download = await download;
});

Then('preuzeta datoteka {string} nosi moje račune i transakcije', async ({ $testInfo }, name: string) => {
	const download = tracked($testInfo).download!;
	expect(download.suggestedFilename()).toBe(name);
	const exported = JSON.parse(await readFile(await download.path(), 'utf-8'));
	expect(exported.email).toBe('bdd@financier.test');
	expect(exported.accounts.length).toBeGreaterThan(0);
	expect(exported.transactions.length).toBeGreaterThan(0);
});

// a safety net under the erase journeys: a DELETE of /api/me never leaves the browser
Given('brisanje podataka je zaključano', async ({ page, $testInfo }) => {
	const state = tracked($testInfo);
	state.erases = 0;
	await page.route(/\/api\/me$/, (route) => {
		if (route.request().method() !== 'DELETE') return route.continue();
		state.erases += 1;
		return route.abort();
	});
});

Then('brisanje nije ni pokušano', async ({ $testInfo }) => {
	expect(tracked($testInfo).erases).toBe(0);
});

Then('gumb {string} je uključen', async ({ page }, name: string) => {
	await expect(page.getByRole('dialog').getByRole('button', { name, exact: true })).toBeEnabled();
});

// safe: the server compares the e-mail before it starts the erase job
Then('brisanje s adresom {string} API odbija s {int}', async ({ request }, email: string, status: number) => {
	expect((await request.delete('/api/me', { data: { confirm_email: email } })).status()).toBe(status);
});

Given('poslužitelj ne vraća postavke', async ({ page }) => {
	await page.route(/\/api\/settings$/, (route) => route.fulfill({ status: 500, contentType: 'application/json', body: '{"detail":"test"}' }));
});

// the badge on Više: its count is in the link's name ("Više, 3 otvorena signala"); none at 0
type SignalCount = { openSignals: number };
const moreTab = (page: Page) => page.locator('nav').getByRole('link', { name: /^Više/ });
const expectSignals = async (page: Page, count: number) => {
	if (count === 0) await expect(moreTab(page)).toHaveAccessibleName('Više');
	else await expect(moreTab(page)).toHaveAccessibleName(new RegExp(`^Više, ${count} otvoren`));
	await expect(moreTab(page).locator('.badge')).toHaveCount(count === 0 ? 0 : 1);
};

// only the running month's open signals light the badge (owner, 2026-09-24); a merchant signal is
// the one a test can click without ambiguity: a category signal's label repeats across months
type Signal = { kind: string; month: string; merchant_display: string | null; dismissed: boolean };
const openSignals = async (request: APIRequestContext) => {
	const response = await request.get('/api/anomalies');
	expect(response.ok()).toBe(true);
	return ((await response.json()) as Signal[]).filter((signal) => !signal.dismissed);
};
const isThisMonth = (signal: Signal) => signal.month.slice(0, 7) === monthBack(0);

Then('Više broji otvorene signale ovog mjeseca iz API-ja', async ({ page, request, $testInfo }) => {
	const count = (await openSignals(request)).filter(isThisMonth).length;
	expect(count, 'dev data has open Neobično signals this month').toBeGreaterThan(0);
	($testInfo as unknown as SignalCount).openSignals = count;
	await expectSignals(page, count);
});

Then('vidim otvorene signale iz prošlih mjeseci', async ({ page, request }) => {
	const older = (await openSignals(request)).filter((signal) => !isThisMonth(signal) && signal.merchant_display);
	expect(older.length, 'dev data has open Neobično signals from an earlier month').toBeGreaterThan(0);
	for (const signal of older) await expect(page.locator('main').getByRole('button', { name: `U redu: ${signal.merchant_display}`, exact: true })).toBeVisible();
});

When('prvi signal ovog mjeseca označim s U redu', async ({ page, request }) => {
	const signal = (await openSignals(request)).find((candidate) => isThisMonth(candidate) && candidate.merchant_display);
	expect(signal, 'dev data has an open merchant signal this month').toBeDefined();
	await page.locator('main').getByRole('button', { name: `U redu: ${signal!.merchant_display}`, exact: true }).click();
});

// the Neobično row on Više repeats the tab's count ("Neobično … 3 otvorena signala")
Then('redak Neobično broji iste signale', async ({ page, $testInfo }) => {
	const count = ($testInfo as unknown as SignalCount).openSignals;
	await expect(page.locator('main').getByRole('link', { name: /^Neobično/ })).toHaveAccessibleName(new RegExp(`^Neobično.* ${count} otvoren`));
});

Then('Više broji jedan signal manje', async ({ page, $testInfo }) => {
	await expectSignals(page, ($testInfo as unknown as SignalCount).openSignals - 1);
});

Then('Više opet broji sve otvorene signale', async ({ page, request, $testInfo }) => {
	const count = ($testInfo as unknown as SignalCount).openSignals;
	await expectSignals(page, count);
	// the badge moves before the undo is stored; the next journey reads the same signals
	await expect.poll(async () => (await openSignals(request)).filter(isThisMonth).length).toBe(count);
});

// a failed bank pull: no journey may call the bank, so the accounts the app reads (bootstrap and
// /api/accounts) come back from the dev API with the failure stamped on them, as ingest writes it
Given('zadnje povlačenje iz banke nije uspjelo zbog {string}', async ({ page }, reason: string) => {
	const failedAt = new Date(Date.now() - 60 * 60 * 1000).toISOString();
	const stamp = (account: Record<string, unknown>) => ({ ...account, last_sync_error_at: failedAt, last_sync_error_reason: reason });
	await page.route(/\/api\/(bootstrap|accounts)(\?|$)/, async (route) => {
		const response = await route.fetch();
		const body = await response.json();
		const stamped = Array.isArray(body) ? body.map(stamp) : { ...body, accounts: body.accounts.map(stamp) };
		await route.fulfill({ response, json: stamped });
	});
});
