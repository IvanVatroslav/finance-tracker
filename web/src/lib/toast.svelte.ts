// The one toast (rendered by the layout, above sheets): what a tap saved, with "Poništi" for 4 s;
// a sheet that opens takes it away, so its Poništi never stands next to another edit (UX review 7, top 10).
// One save model for sheets (owner, 2026-09-24): a form saves on Spremi, a switch or a one-tap
// choice saves at once and says so here.
const SHOWN_MS = 4000;

type Undo = () => void | Promise<void>;

class ToastState {
	message = $state('');
	undo = $state<Undo | null>(null);
	private timer: ReturnType<typeof setTimeout> | undefined;

	show(message: string, undo: Undo | null = null) {
		this.message = message;
		this.undo = undo;
		clearTimeout(this.timer);
		this.timer = setTimeout(() => this.hide(), SHOWN_MS);
	}
	hide() {
		clearTimeout(this.timer);
		this.message = '';
		this.undo = null;
	}
	async runUndo() {
		const undo = this.undo;
		this.hide();
		try {
			await undo?.();
		} catch (failure) {
			this.show(`Nije poništeno: ${(failure as Error).message}`);
		}
	}
}

export const toast = new ToastState();
