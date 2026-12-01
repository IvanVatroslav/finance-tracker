import { defineConfig, devices } from '@playwright/test';
import { defineBddConfig } from 'playwright-bdd';

// BDD journeys (owner 2026-09-23): Croatian .feature files, run against your-dev-project-id with
// invented data (scripts/dev_env.py seed, in globalSetup). Unlike e2e/, these write: they change
// categories, mark one-offs, create trips and goals. One worker, phone only, a fresh server each run
// so no snapshot of the previous run is served. Run: cd web && npm run test:bdd
const testDir = defineBddConfig({
	features: 'features/*.feature',
	steps: 'features/steps/*.ts',
	language: 'hr'
});

export default defineConfig({
	testDir,
	globalSetup: './features/seed.ts',
	timeout: 60_000,
	expect: { timeout: 15_000 },
	retries: 0,
	workers: 1,
	fullyParallel: false,
	reporter: [['list']],
	use: {
		baseURL: 'http://localhost:8001',
		locale: 'hr-HR',
		timezoneId: 'Europe/Zagreb',
		trace: 'retain-on-failure'
	},
	projects: [{ name: 'phone', use: { ...devices['Pixel 7'] } }],
	webServer: {
		command: 'cmd /c scripts\\dev_app_bdd.cmd',
		cwd: '..',
		url: 'http://localhost:8001/healthz',
		reuseExistingServer: false,
		timeout: 120_000
	}
});
