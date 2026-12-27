import { useEffect, useRef, useState } from 'react';
import { mergeMessages } from './chat.js';
import { appendBall, scoreView } from './engine.js';

async function getJSON(path, signal) {
  const response = await fetch(path, { signal, cache: 'no-store' });
  if (!response.ok) throw new Error(path + ' returned ' + response.status);
  return response.json();
}

export function useLiveMatch() {
  const [offline, setOffline] = useState(!navigator.onLine);
  const [lines, setLines] = useState({});
  const [score, setScore] = useState(null);
  const [status, setStatus] = useState('Connecting');
  const [paused, setPaused] = useState(false);
  const [replay, setReplay] = useState('');
  const [board, setBoard] = useState(null);
  const [boardError, setBoardError] = useState('');
  const [historyVersion, setHistoryVersion] = useState(0);
  const [messages, setMessages] = useState([]);
  const [moderation, setModeration] = useState(null);
  const [chatError, setChatError] = useState('');
  const chatRevision = useRef(0);
  const revision = useRef(0);
  const saved = useRef({ rows: [], seq: 0 });

  function addMessage(message) {
    setMessages((previous) => mergeMessages(previous, [message]));
  }

  async function refreshChat() {
    const version = ++chatRevision.current;
    setChatError('');
    try {
      const data = await getJSON('/api/matches/demo/chat', AbortSignal.timeout(10000));
      if (version !== chatRevision.current) return;
      setMessages((previous) => mergeMessages(previous, data.messages));
      setModeration(data.moderation);
    } catch {
      if (version === chatRevision.current) setChatError('Could not load chat.');
    }
  }

  // Rebuild the public snapshot on every connection, including after missed settlements.
  async function refreshBoard() {
    const version = ++revision.current;
    setBoardError('');
    try {
      const data = await getJSON('/api/matches/demo/leaderboard', AbortSignal.timeout(10000));
      if (version === revision.current) setBoard(data);
    } catch {
      if (version === revision.current) setBoardError('Could not load rankings. Please retry.');
    }
  }

  useEffect(() => {
    const update = () => setOffline(!navigator.onLine);
    window.addEventListener('offline', update);
    window.addEventListener('online', update);
    return () => {
      window.removeEventListener('offline', update);
      window.removeEventListener('online', update);
    };
  }, []);

  useEffect(() => {
    if (offline) {
      setStatus('Offline');
      return;
    }
    if (paused) {
      setStatus('Paused');
      return;
    }

    let disposed = false;
    let retry;
    let socket;
    let controller;
    let timeout;

    function closeSocket() {
      if (!socket) return;
      socket.onopen = socket.onclose = socket.onmessage = null;
      socket.close();
      socket = null;
    }

    function reconnect() {
      if (disposed) return;
      clearTimeout(timeout);
      clearTimeout(retry);
      closeSocket();
      setStatus('Reconnecting');
      retry = setTimeout(connect, 1500);
    }

    async function loadLines(matchSocket) {
      try {
        const data = await getJSON('/api/matches/demo/commentary', AbortSignal.timeout(8000));
        if (disposed || matchSocket !== socket || data.game !== saved.current.rows.at(-1)?.game) return;
        const history = Object.fromEntries(data.lines.map((item) => [item.ballSeq, item]));
        setLines((live) => ({ ...history, ...live }));
      } catch {
        // The persisted delivery still carries its own verified score line.
      }
    }

    async function connect() {
      controller = new AbortController();
      const signal = controller.signal;
      timeout = setTimeout(() => controller.abort(), 10000);
      try {
        const health = await getJSON('/api/health', signal);
        if (health.status !== 'ok') throw new Error('Server offline');
        const matches = await getJSON('/api/matches', signal);
        const match = matches.find((m) => m.id === 'demo');
        if (!match?.latest) throw new Error('Waiting for demo');
        const cursor = saved.current;
        // A fresh database may start again at one.
        if (!cursor.rows.length || match.latest.seq < cursor.seq) {
          const data = await getJSON('/api/matches/demo/balls?since=' + match.gameSince, signal);
          if (disposed) return;
          let rows = [];
          let seq = match.gameSince;
          for (const ball of data.balls) {
            rows = appendBall(rows, ball, seq);
            seq = rows.at(-1)?.seq ?? seq;
          }
          cursor.rows = rows;
          cursor.seq = seq;
          setLines({});
          setScore(scoreView(match, rows));
          setReplay('');
        }
        if (disposed) return;
        clearTimeout(timeout);
        const resumeFrom = cursor.seq;
        const through = match.latest.seq;
        const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:';
        socket = new WebSocket(scheme + '//' + location.host + '/ws?matchId=demo&since=' + resumeFrom);
        // Reconnect if a network failure leaves a silent, half-open socket.
        function watch() {
          clearTimeout(timeout);
          timeout = setTimeout(reconnect, 5500);
        }
        watch();
        socket.onopen = () => {
          setStatus(through > resumeFrom ? 'Catching up' : 'Live');
          refreshBoard();
          refreshChat();
          if (through <= resumeFrom) loadLines(socket);
          setHistoryVersion((v) => v + 1);
        };
        socket.onmessage = (event) => {
          if (disposed || socket.readyState !== WebSocket.OPEN) return;
          try {
            const ball = JSON.parse(event.data);
            // Chat and rankings share the socket but never move the delivery cursor.
            if (ball.type === 'commentary') {
              if (ball.game === cursor.rows.at(-1)?.game) {
                setLines((old) => ({ ...old, [ball.ballSeq]: ball }));
              }
              return;
            }
            if (ball.type === 'chat') {
              addMessage(ball);
              return;
            }
            if (ball.type === 'leaderboard') {
              revision.current++;
              setBoard(ball);
              setBoardError('');
              if (ball.reason === 'settled') setHistoryVersion((v) => v + 1);
              return;
            }
            const rows = appendBall(cursor.rows, ball, cursor.seq);
            if (rows === cursor.rows) return;
            if (ball.game !== cursor.rows.at(-1)?.game) setLines({});
            cursor.rows = rows;
            cursor.seq = ball.seq;
            watch();
            // Apply every missed event but render the caught-up score in one step.
            if (cursor.seq < through) return;
            if (cursor.seq === through && through > resumeFrom) {
              loadLines(socket);
              setReplay('Recovered #' + (resumeFrom + 1) + '–' + through);
            }
            setScore(scoreView(match, rows));
            setStatus('Live');
          } catch {
            reconnect();
          }
        };
        socket.onclose = reconnect;
      } catch {
        reconnect();
      }
    }

    setStatus(saved.current.seq ? 'Reconnecting' : 'Connecting');
    connect();
    return () => {
      disposed = true;
      chatRevision.current++;
      revision.current++;
      clearTimeout(timeout);
      clearTimeout(retry);
      controller?.abort();
      closeSocket();
    };
  }, [paused, offline]);

  return {
    score: score && { ...score, lines },
    status,
    replay,
    paused,
    board,
    boardError,
    messages,
    moderation,
    chatError,
    refreshChat,
    addMessage,
    refreshBoard,
    historyVersion,
    toggle: () => setPaused((value) => !value),
  };
}
