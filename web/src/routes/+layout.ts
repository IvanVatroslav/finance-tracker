// Single-page app: everything renders in the browser; FastAPI serves index.html for any path.
export const ssr = false;
export const prerender = false;
export const trailingSlash = 'never';
