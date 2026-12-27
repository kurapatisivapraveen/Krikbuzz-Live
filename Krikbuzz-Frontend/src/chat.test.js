import test from 'node:test';
import assert from 'node:assert/strict';
import { mergeMessages } from './chat.js';

const row = (id) => ({ id, matchId: 'demo', text: 'Great shot!' });

test('history arriving after a live message keeps the new message in order', () => {
  const rows = mergeMessages([row(3)], [row(1), row(2)]);
  assert.deepEqual(rows.map((m) => m.id), [1, 2, 3]);
});
test('socket echo and POST response display once and other matches are ignored', () => {
  const echo = { ...row(4), type: 'chat' };
  assert.deepEqual(mergeMessages([echo], [row(4), { ...row(5), matchId: 'other' }]), [row(4)]);
});
test('only the 100 most recent chat messages are rendered', () => {
  const rows = mergeMessages([], Array.from({ length: 150 }, (_, i) => row(i + 1)));
  assert.equal(rows.length, 100);
  assert.equal(rows[0].id, 51);
  assert.equal(rows.at(-1).id, 150);
});
