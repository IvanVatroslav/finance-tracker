const euroFormat = new Intl.NumberFormat('hr-HR', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 });
const euroCentsFormat = new Intl.NumberFormat('hr-HR', { style: 'currency', currency: 'EUR', minimumFractionDigits: 2 });
const percentFormat = new Intl.NumberFormat('hr-HR', { style: 'percent', maximumFractionDigits: 0 });

export const money = (value: number | null | undefined, cents = false) =>
	value === null || value === undefined ? '–' : (cents ? euroCentsFormat : euroFormat).format(value);

// quantities and prices the Croatian way ("0,50", "12.000,5"), never toFixed's decimal point
const decimalFormat = new Intl.NumberFormat('hr-HR', { maximumFractionDigits: 4 });
export const number = (value: number | null | undefined) => (value === null || value === undefined ? '–' : decimalFormat.format(value));

// London quotes in pence (GBX, also written GBp): shown in pounds, "12.000 GBX" read as twelve thousand
const poundsFormat = new Intl.NumberFormat('hr-HR', { style: 'currency', currency: 'GBP', minimumFractionDigits: 2 });
/** a price in its instrument's currency: "120,00 £" for 12.000 GBX, else "12,5 USD" */
export const instrumentPrice = (price: number | null | undefined, currency: string | null | undefined) =>
	price === null || price === undefined ? '–' : currency === 'GBX' || currency === 'GBp' ? poundsFormat.format(price / 100) : `${number(price)} ${currency ?? ''}`.trim();

export const percent = (value: number | null | undefined) => (value === null || value === undefined ? '–' : percentFormat.format(value));

export const signed = (value: number | null | undefined) =>
	value === null || value === undefined ? '' : (value > 0 ? '+' : '') + euroFormat.format(value);

export const signedPercent = (value: number | null | undefined) =>
	value === null || value === undefined || !isFinite(value) ? '' : (value > 0 ? '+' : '') + percentFormat.format(value);

const MONTHS = ['sij', 'velj', 'ožu', 'tra', 'svib', 'lip', 'srp', 'kol', 'ruj', 'lis', 'stu', 'pro'];
const MONTHS_LONG = ['siječanj', 'veljača', 'ožujak', 'travanj', 'svibanj', 'lipanj', 'srpanj', 'kolovoz', 'rujan', 'listopad', 'studeni', 'prosinac'];
const MONTHS_GENITIVE = ['siječnja', 'veljače', 'ožujka', 'travnja', 'svibnja', 'lipnja', 'srpnja', 'kolovoza', 'rujna', 'listopada', 'studenoga', 'prosinca'];
const DAYS = ['nedjelja', 'ponedjeljak', 'utorak', 'srijeda', 'četvrtak', 'petak', 'subota'];
const DAYS_SHORT = ['ned', 'pon', 'uto', 'sri', 'čet', 'pet', 'sub'];

/** "2026-09-01" -> "ruj 26" */
export const monthShort = (iso: string) => {
	const [year, month] = iso.split('-');
	return `${MONTHS[Number(month) - 1]} ${year.slice(2)}`;
};
/** "2026-09-01" -> "rujan 2026" */
export const monthLong = (iso: string) => {
	const [year, month] = iso.split('-');
	return `${MONTHS_LONG[Number(month) - 1]} ${year}`;
};
/** "2026-09-01" -> "rujna" (after a day: "20. rujna") */
export const monthGenitive = (iso: string) => MONTHS_GENITIVE[Number(iso.split('-')[1]) - 1];
/** "2026-09" or "2026-09-01" -> "2026-08-01" */
export const previousMonthIso = (iso: string) => {
	const [year, month] = iso.split('-').map(Number);
	const date = new Date(year, month - 2, 1);
	return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-01`;
};
const MONTHS_DATIVE = ['siječnju', 'veljači', 'ožujku', 'travnju', 'svibnju', 'lipnju', 'srpnju', 'kolovozu', 'rujnu', 'listopadu', 'studenome', 'prosincu'];
/** "2026-09-01" -> "rujnu" (for "u rujnu") */
export const monthDative = (iso: string) => MONTHS_DATIVE[Number(iso.split('-')[1]) - 1];
/** what a change compares with, named the same on every screen (UX review 7, top 2):
 *  "prema kolovozu" for a whole month, "prema 1.–24.8." for part of one, else both dates */
export const baselineLabel = (from: string, to: string) => {
	const [year, monthNumber] = to.split('-').map(Number);
	const isSameMonth = from.slice(0, 7) === to.slice(0, 7);
	if (isSameMonth && from.slice(8, 10) === '01' && Number(to.slice(8, 10)) === new Date(year, monthNumber, 0).getDate()) return `prema ${MONTHS_DATIVE[monthNumber - 1]}`;
	if (isSameMonth) return `prema ${Number(from.slice(8, 10))}.–${dateShort(to)}`;
	return `prema ${dateShort(from)}–${dateShort(to)}`;
};
/** one colour rule for every spending delta (UX review 6, top 9): more than the reference is
 *  red, less is green, both on Kategorije and in Analiza. A class name for the element. */
export const spendDeltaTone = (delta: number | null | undefined) => (delta == null || Math.abs(delta) < 1 ? '' : delta > 0 ? 'neg' : 'pos');
/** one wording for every comparison in the app: "1.342 € više nego do 20. kolovoza" */
export const compare = (delta: number | null | undefined, than: string) => {
	if (delta === null || delta === undefined) return '';
	if (Math.abs(delta) < 1) return `isto kao ${than}`;
	return `${money(Math.abs(delta))} ${delta > 0 ? 'više' : 'manje'} nego ${than}`;
};

const parse = (iso: string) => {
	const [year, month, day] = iso.slice(0, 10).split('-').map(Number);
	return new Date(year, month - 1, day);
};

/** "2026-09-18" -> "18.9." */
export const dateShort = (iso: string | null | undefined) => {
	if (!iso) return '';
	const [, month, day] = iso.slice(0, 10).split('-');
	return `${Number(day)}.${Number(month)}.`;
};
/** "2026-09-18" -> "18. 9. 2026." */
export const dateFull = (iso: string | null | undefined) => {
	if (!iso) return '';
	const [year, month, day] = iso.slice(0, 10).split('-');
	return `${Number(day)}. ${Number(month)}. ${year}.`;
};
/** "2026-09-18" -> "četvrtak, 18. rujna" */
export const dateDay = (iso: string, today = new Date()) => {
	const date = parse(iso);
	const todayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate());
	const daysAgo = Math.round((todayStart.getTime() - date.getTime()) / 86400000);
	const base = `${DAYS[date.getDay()]}, ${date.getDate()}. ${MONTHS_GENITIVE[date.getMonth()]}`;
	if (daysAgo === 0) return `danas, ${date.getDate()}. ${MONTHS_GENITIVE[date.getMonth()]}`;
	if (daysAgo === 1) return `jučer, ${date.getDate()}. ${MONTHS_GENITIVE[date.getMonth()]}`;
	return base;
};
/** Date -> "subota, 20. rujna" */
export const todayLabel = (today = new Date()) =>
	`${DAYS[today.getDay()]}, ${today.getDate()}. ${MONTHS_GENITIVE[today.getMonth()]}`;

/** ISO timestamp -> "danas 06:12" / "jučer 06:12" / "18.9. 06:12" */
export const stamp = (iso: string | null | undefined) => {
	if (!iso) return '–';
	const date = new Date(iso);
	if (isNaN(date.getTime())) return '–';
	const hours = String(date.getHours()).padStart(2, '0');
	const minutes = String(date.getMinutes()).padStart(2, '0');
	const now = new Date();
	const isSameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();
	const yesterday = new Date(now);
	yesterday.setDate(now.getDate() - 1);
	if (isSameDay(date, now)) return `danas ${hours}:${minutes}`;
	if (isSameDay(date, yesterday)) return `jučer ${hours}:${minutes}`;
	return `${date.getDate()}.${date.getMonth() + 1}. ${hours}:${minutes}`;
};

const SYNC_FAILURE: Record<string, string> = {
	bank_unavailable: 'banka nije odgovorila',
	rate_limited: 'banka je privremeno ograničila pristup'
};
/** a failed bank pull: "Zadnje povlačenje danas 06:01 nije uspjelo: banka nije odgovorila. Pokušat ću opet
 *  sutra u 6." The daily ingest runs at 06:00 Zagreb; a consent failure waits for the user instead. */
export const syncFailureText = (failure: { at: string; reason: string }, now = new Date()) => {
	const failed = `Zadnje povlačenje ${stamp(failure.at)} nije uspjelo`;
	if (failure.reason === 'consent') return `${failed}: treba obnoviti suglasnost banke.`;
	const why = SYNC_FAILURE[failure.reason] ?? 'greška u vezi s bankom';
	return `${failed}: ${why}. Pokušat ću opet ${now.getHours() < 6 ? 'danas' : 'sutra'} u 6.`;
};

/** period label for the analysis chart */
export const periodLabel = (iso: string, granularity: 'day' | 'week' | 'month') => {
	const date = parse(iso);
	if (granularity === 'month') return monthShort(iso);
	if (granularity === 'week') return `${date.getDate()}.${date.getMonth() + 1}.`;
	return `${date.getDate()}.`;
};

export const currentMonthKey = () => {
	const date = new Date();
	return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
};
/** Date -> "2026-09-24" on the device's calendar (Zagreb), never UTC: toISOString is the day
 *  before between midnight and 02:00 (UX review 6, top 3). Without an argument: today. */
export const localIsoDate = (date = new Date()) =>
	`${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;

const CATEGORY_LABEL: Record<string, string> = {
	groceries: 'Namirnice',
	dining: 'Restorani i kafići',
	delivery: 'Dostava',
	transport: 'Prijevoz',
	fuel: 'Gorivo',
	housing_utilities: 'Stanovanje i režije',
	subscriptions: 'Pretplate',
	health: 'Zdravlje',
	shopping: 'Kupovina',
	entertainment: 'Zabava',
	travel: 'Putovanja',
	cash: 'Bankomat',
	fees: 'Naknade',
	repairs: 'Popravci',
	transfers: 'Prijenosi',
	investments: 'Ulaganja',
	income: 'Prihodi',
	people: 'Osobe',
	other: 'Bez kategorije'
};
/** names of the user's own categories, filled once from /api/categories */
export const categoryNames: Record<string, string> = {};
export const categoryLabel = (id: string) => CATEGORY_LABEL[id] ?? categoryNames[id] ?? id;

export const plural = (count: number, one: string, few: string, many: string) => {
	const lastDigit = count % 10;
	const lastTwoDigits = count % 100;
	if (lastDigit === 1 && lastTwoDigits !== 11) return `${count} ${one}`;
	if (lastDigit >= 2 && lastDigit <= 4 && (lastTwoDigits < 12 || lastTwoDigits > 14)) return `${count} ${few}`;
	return `${count} ${many}`;
};
export const transactionCount = (count: number) => plural(count, 'transakcija', 'transakcije', 'transakcija');
