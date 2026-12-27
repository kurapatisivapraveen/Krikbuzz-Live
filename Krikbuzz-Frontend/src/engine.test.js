import test from 'node:test';
import assert from 'node:assert/strict';
import { appendBall, scoreView, matchInfo } from './engine.js';

const match = { teams: ['Hyderabad', 'Vizag'], lineups: [['Kiran'], ['Uma']], oversPerInnings: 5 };
const ball = {
  matchId: 'demo',
  type: 'ball',
  seq: 11,
  game: 2,
  team: 'Hyderabad',
  innings: 1,
  batter: 'Kiran',
  outcome: '4',
  batRuns: 4,
  extras: 0,
  legal: 1,
  runs: 4,
  wickets: 0,
  target: null,
};

test('Ignore duplicates, reject gaps, accept the next delivery', () => {
  const rows = [ball];
  assert.equal(appendBall(rows, ball, 11), rows);
  assert.throws(() => appendBall(rows, { ...ball, seq: 13 }, 11), /Missing/);
  assert.equal(appendBall(rows, { ...ball, seq: 12 }, 11).length, 2);
});
test('Extras are team runs and do not count as legal balls', () => {
  const wide = { ...ball, seq: 12, outcome: 'Wd', extras: 1, batRuns: 0, runs: 5 };
  const s = scoreView(match, [ball, wide]);
  assert.equal(s.batters[0].runs, 4);
  assert.equal(s.batters[0].balls, 1);
  assert.equal(s.events[1].deliveryRuns, 1);
  assert.equal(matchInfo(s).left, 29);
  assert.equal(matchInfo(s).needed, null);
});
test('New innings keeps the first score but resets batting figures', () => {
  const chase = { ...ball, seq: 12, innings: 2, team: 'Vizag', target: 5, batter: 'Uma' };
  const s = scoreView(match, [ball, chase]);
  assert.equal(s.first.runs, 4);
  assert.equal(s.log.length, 2);
  assert.equal(s.events.length, 1);
  assert.equal(s.batters[0].runs, 4);
  assert.equal(matchInfo(s).needed, 1);
});
test('New game drops previous rows and keeps increasing seq', () => {
  const next = { ...ball, seq: 12, game: 3 };
  assert.deepEqual(appendBall([ball], next, 11), [next]);
});
