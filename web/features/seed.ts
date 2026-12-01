import { execSync } from 'node:child_process';

// Every run starts from the same invented data: the dev tables are emptied, the fixtures loaded and
// the marts rebuilt (about a minute). Set BDD_SKIP_SEED=1 to rerun on the data as it is.
export default function seed() {
	if (process.env.BDD_SKIP_SEED === '1') return;
	execSync('uv run python scripts/dev_env.py seed', { cwd: '..', stdio: 'inherit', env: { ...process.env, PYTHONIOENCODING: 'utf-8' } });
}
