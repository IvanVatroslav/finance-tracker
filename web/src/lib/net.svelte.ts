// Requests in flight, for the one quiet loading indicator (the 2 px bar in the layout).
// begin/end run untracked: a fetch started inside an effect must not make that effect depend
// on the counter (that was an infinite loop).
import { untrack } from 'svelte';

class Net {
	pending = $state(0);
	begin() {
		untrack(() => this.pending++);
	}
	end() {
		untrack(() => this.pending--);
	}
}
export const net = new Net();
