<script lang="ts">
	import { page } from '$app/state';
</script>

<div class="stack">
	<div class="topbar"><h1>Greška {page.status}</h1></div>
	<div class="card">{page.error?.message ?? 'Nešto je pošlo po zlu.'}</div>
	<a class="btn" href="/">Na početak</a>
</div>
