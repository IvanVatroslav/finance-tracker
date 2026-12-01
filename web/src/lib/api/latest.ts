/** Drops responses of superseded requests: `const ticket = latest.next(); ...; if (latest.is(ticket)) use(rows)`. */
export class Latest {
	private counter = 0;
	next() {
		return ++this.counter;
	}
	is(ticket: number) {
		return ticket === this.counter;
	}
}
