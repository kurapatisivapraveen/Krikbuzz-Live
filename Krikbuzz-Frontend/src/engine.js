// Display helpers only. Python decides every delivery and owns the score.
export const fmt = (n) => (Number.isFinite(n) ? n.toFixed(2) : '—');
export const overs = (n) => Math.floor(n / 6) + '.' + (n % 6);
export const outcomeLabel = (o) =>
  ({
    W: 'Wicket',
    Wd: 'Wide',
    Nb: 'No-ball',
    0: 'Dot ball',
    1: 'Single',
    2: 'Two runs',
    3: 'Three runs',
    4: 'Four',
    6: 'Six',
  })[o] ?? o;

// A duplicate is harmless. A gap forces a reconnect from the last good sequence.
export function appendBall(rows, ball, lastSeq) {
  if (ball.type !== 'ball' || ball.matchId !== 'demo') return rows;
  if (!Number.isInteger(ball.seq)) throw new Error('Invalid sequence');
  if (ball.seq <= lastSeq) return rows;
  if (ball.seq !== lastSeq + 1) throw new Error('Missing delivery');
  if (rows.length && rows.at(-1).game !== ball.game) return [ball];
  return [...rows, ball];
}

export function scoreView(match, rows) {
  const last = rows.at(-1);
  if (!last) return null;
  const side = last.innings - 1;
  const other = match.teams[1 - side];
  const first = rows.findLast((row) => row.innings === 1);
  const batters = match.lineups[side].map((name) => ({
    name,
    runs: 0,
    balls: 0,
    fours: 0,
    sixes: 0,
    out: false,
  }));
  // Derive batting figures from the saved events in this innings only.
  const log = rows.map((row) => {
    const batter = batters.find((b) => b.name === row.batter);
    if (row.innings === last.innings && batter) {
      batter.runs += row.batRuns;
      if (row.outcome !== 'Wd') batter.balls++;
      if (row.batRuns === 4) batter.fours++;
      if (row.batRuns === 6) batter.sixes++;
      if (row.outcome === 'W') batter.out = true;
    }
    return {
      ...row,
      display: row.overs,
      score: row.runs + '/' + row.wickets,
      comment: row.team + ' · ' + row.batter + ' · Delivery #' + row.seq,
      deliveryRuns: row.batRuns + row.extras,
    };
  });
  return {
    ...last,
    balls: last.legal,
    nonStriker: last.partner,
    events: log.filter((row) => row.innings === last.innings),
    log,
    batters,
    other,
    teams: match.teams,
    limit: match.oversPerInnings,
    first: side === 1 ? first : null,
    code: last.team.slice(0, 3).toUpperCase(),
    otherCode: other.slice(0, 3).toUpperCase(),
  };
}

export function matchInfo(s) {
  const left = Math.max(0, s.limit * 6 - s.legal);
  const needed = s.target == null ? null : Math.max(0, s.target - s.runs);
  const rrr = needed != null && left && !s.finished ? (needed * 6) / left : null;
  let status = s.team + ' batting first';
  if (s.target == null && s.finished) status = 'Innings break · Target ' + (s.runs + 1);
  else if (s.target != null && !s.finished)
    status = s.team + ' need ' + needed + ' from ' + left + ' balls';
  else if (s.finished)
    status = needed === 0 ? s.team + ' win' : needed === 1 ? 'Match tied' : s.other + ' win';
  return { left, needed, crr: s.runRate, rrr, completed: s.finished, status };
}
