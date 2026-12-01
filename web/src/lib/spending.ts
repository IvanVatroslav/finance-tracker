// The headline counts refunds against spending (spend_net). A row whose refunds are larger than its
// spending (Keks money back in Osobe, no bill of its own yet) is not a spending row: every screen
// shows the sum of those rows as one "Povrati" line, so its rows add up to the headline
// (UX review 7, top 2).

/** the negative rows' sum, 0 when there are none */
export const refundsTotal = (rows: { total: number }[]) => rows.reduce((sum, row) => sum + Math.min(0, row.total), 0);
