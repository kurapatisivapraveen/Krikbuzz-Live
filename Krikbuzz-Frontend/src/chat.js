// A send response, its WebSocket echo and a history refresh may arrive in any order.
export function mergeMessages(previous, incoming) {
  const byId = new Map(previous.map((message) => [message.id, message]));
  for (const message of incoming) {
    if (message.matchId === 'demo') byId.set(message.id, message);
  }
  return Array.from(byId.values()).sort((a, b) => a.id - b.id).slice(-100);
}
