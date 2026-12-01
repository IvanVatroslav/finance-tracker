// Plain fetch against the FastAPI backend. Same origin; the IAP cookie rides along automatically.

import { net } from '../net.svelte';

export class ApiError extends Error {
	constructor(
		public status: number,
		message: string
	) {
		super(message);
	}
}

const MESSAGES: Record<number, string> = {
	401: 'Prijava je istekla. Osvježi stranicu.',
	403: 'Ovaj račun nema pristup.',
	404: 'Nema podataka.',
	422: 'Neispravan zahtjev.',
	500: 'Greška na poslužitelju. Pokušaj ponovno za minutu.',
	502: 'Poslužitelj ne odgovara. Pokušaj ponovno.',
	503: 'Poslužitelj se budi. Pokušaj ponovno za nekoliko sekundi.'
};

export async function raw<T>(path: string, init?: RequestInit & { quiet?: boolean }): Promise<T> {
	let response: Response;
	if (!init?.quiet) net.begin();
	try {
		response = await fetch(path, { ...init, headers: { 'content-type': 'application/json', ...(init?.headers ?? {}) } });
	} catch (error) {
		// fetch rejects with a TypeError only when the network is unreachable
		if (!(error instanceof TypeError)) throw error;
		throw new ApiError(0, navigator.onLine ? 'Nema veze s poslužiteljem.' : 'Nema internetske veze.');
	} finally {
		if (!init?.quiet) net.end();
	}
	if (response.status === 401 && path !== '/api/me') {
		location.reload();
	}
	if (!response.ok) {
		let detail = '';
		try {
			detail = (await response.json()).detail ?? '';
		} catch (error) {
			// an error page that is not JSON (proxy, IAP) keeps the friendly message without detail
			if (!(error instanceof SyntaxError)) throw error;
		}
		const friendly = MESSAGES[response.status] ?? `Greška ${response.status}.`;
		throw new ApiError(response.status, response.status === 422 && detail ? `${friendly} (${detail})` : friendly);
	}
	return (await response.json()) as T;
}

export const queryString = (params: Record<string, string | number | boolean | undefined | null>) => {
	const searchParams = new URLSearchParams();
	for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') searchParams.set(k, String(v));
	const encoded = searchParams.toString();
	return encoded ? `?${encoded}` : '';
};
