import { defineConfig, devices } from '@playwright/test';

// Screenshots for a UX review on the dev project's invented data (scripts/dev_app_bdd.cmd on :8001).
// Read-only; seed first if the data should be fresh: uv run python scripts/dev_env.py seed
export default defineConfig({
	testDir: 'shots',
	timeout: 60_000,
	workers: 1,
	reporter: [['list']],
	use: { baseURL: 'http://localhost:8001', locale: 'hr-HR', timezoneId: 'Europe/Zagreb' },
	projects: [
		{ name: 'phone', use: { ...devices['Pixel 7'] } },
		{ name: 'desktop', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } } }
	],
	webServer: {
		command: 'cmd /c scripts\\dev_app_bdd.cmd',
		cwd: '..',
		url: 'http://localhost:8001/healthz',
		reuseExistingServer: false,
		timeout: 120_000
	}
});
