import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

export default defineConfig({
	plugins: [sveltekit()],
	server: {
		// local dev: the FastAPI app runs on 8000 with DEV_USER_EMAIL set
		proxy: { '/api': 'http://localhost:8000', '/callback': 'http://localhost:8000' }
	}
});
