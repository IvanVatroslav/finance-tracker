import { defineConfig, devices } from '@playwright/test';

// End-to-end checks against the local app (scripts/dev_app.cmd on :8000, real BigQuery, signed in
// as DEV_USER_EMAIL). The specs are read-only: they never press a button that writes data.
// Run: cd web && npm run test:e2e   (starts the server if nothing answers on :8000)
export default defineConfig({
	testDir: 'e2e',
	timeout: 60_000,
	expect: { timeout: 15_000 },
	retries: 0,
	reporter: [['list']],
	use: {
		baseURL: 'http://localhost:8000',
		locale: 'hr-HR',
		trace: 'retain-on-failure'
	},
	projects: [
		{ name: 'phone', use: { ...devices['Pixel 7'] } },
		{ name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } }
	],
	webServer: {
		command: 'cmd /c scripts\\dev_app.cmd',
		cwd: '..',
		url: 'http://localhost:8000/healthz',
		reuseExistingServer: true,
		timeout: 120_000
	}
});
