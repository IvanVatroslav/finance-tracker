declare global {
	namespace App {
		interface PageState {
			/** depth of the open sheet that owns this history entry (lib/modal.ts) */
			sheet?: number;
		}
	}
}

export {};
