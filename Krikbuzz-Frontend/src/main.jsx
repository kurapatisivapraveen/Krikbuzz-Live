import React, { useState, useEffect, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity,
  House,
  Radio,
  Target,
  MessageCircle,
  Bot,
  Trophy,
  UserRound,
  ChevronRight,
  ChevronDown,
  ArrowUpRight,
  Sparkles,
  ShieldCheck,
  Send,
  Play,
  Pause,
  Check,
  X,
  BarChart3,
  Users,
  Clock3,
  Zap,
  LogOut,
  Info,
  Wifi,
  Medal,
} from 'lucide-react';
import { overs, fmt, matchInfo, outcomeLabel } from './engine.js';
import { useLiveMatch } from './useLiveMatch.js';
import { authenticatedRequest, useAuth } from './auth.js';
import './style.css';

const tabs = [
  ['Home', House, 'Home'],
  ['Live Match', Radio, 'Live'],
  ['Predictions', Target, 'Predict'],
  ['Fan Chat', MessageCircle, 'Chat'],
  ['AI Assistant', Bot, 'Ask AI'],
  ['Leaderboard', Trophy, 'Board'],
];
const prompts = [
  'Who is the highest scorer?',
  'What is the current run rate?',
  'How many runs are needed?',
  'How many wickets have fallen?',
  'Give a short match summary.',
  'What happened on the last ball?',
];
const statusClass = (o) => (o === 'W' ? 'wicket' : o === '4' || o === '6' ? 'boundary' : 'normal');

function Brand() {
  return (
    <div className="brand">
      <div className="brand-mark">
        <Activity size={24} strokeWidth={3} />
      </div>
      <div>
        <div className="wordmark">
          Krikbuzz <em>Live</em>
        </div>
        <small>CRICKET COMPANION</small>
      </div>
    </div>
  );
}
function SectionTitle({ icon: Icon, title, subtitle, extra }) {
  return (
    <div className="section-title">
      <div className="section-heading">
        <span className="title-icon">
          <Icon size={21} />
        </span>
        <div>
          <h2>{title}</h2>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </div>
      {extra}
    </div>
  );
}
function Card({ children, className = '' }) {
  return <section className={'card ' + className}>{children}</section>;
}
function Chip({ event }) {
  return (
    <span
      className={'ball-chip ' + statusClass(event.outcome)}
      title={event.display + ' • ' + outcomeLabel(event.outcome)}
    >
      {event.outcome}
    </span>
  );
}
function Ring({ value, label, small = false }) {
  return (
    <div className={'ring ' + (small ? 'small' : '')} style={{ '--progress': value + '%' }}>
      <div className="ring-inner">
        <strong>{value}%</strong>
        <small>{label}</small>
      </div>
    </div>
  );
}

function ScoreHero({ s, compact = false }) {
  const m = matchInfo(s);
  const tag =
    s.connection !== 'Live'
      ? s.connection
      : s.finished
        ? s.innings === 1
          ? 'BREAK'
          : 'RESULT'
        : 'LIVE';
  return (
    <div className={'score-hero ' + (compact ? 'compact' : '')}>
      <div className="stadium">
        <div className="floodlight left" />
        <div className="floodlight right" />
        <div className="stands" />
        <div className="field" />
      </div>
      <div className="hero-content">
        <div className="hero-meta">
          <span className="tag tournament">{s.limit} OVERS · SIMULATED</span>
          <span className={'live-tag ' + (tag === 'LIVE' ? '' : 'finished')}>
            <i /> {tag}
          </span>
        </div>
        <div className="match-title">
          <h2>
            {s.teams[0]} <span>vs</span> {s.teams[1]}
          </h2>
          <p>
            Game {s.game} · Innings {s.innings} · Delivery #{s.seq}
          </p>
        </div>
        <div className="score-line">
          <div className="team">
            <span className={'flag club club-' + s.innings}>{s.team[0]}</span>
            <div>
              <b>{s.code}</b>
              <small>Batting</small>
            </div>
          </div>
          <div className="score" aria-live="polite">
            <strong>
              {s.runs}
              <span>/{s.wickets}</span>
            </strong>
            <small>{s.overs} overs</small>
          </div>
          <div className="score-separator">
            <span>Target</span>
            <b>{s.target ?? '—'}</b>
          </div>
          <div className="score aus-score">
            <strong>
              {s.first ? (
                <>
                  {s.first.runs}
                  <span>/{s.first.wickets}</span>
                </>
              ) : (
                '—'
              )}
            </strong>
            <small>{s.first ? s.first.overs + ' overs' : 'Yet to bat'}</small>
          </div>
          <div className="team away">
            <span className={'flag club club-' + (3 - s.innings)}>{s.other[0]}</span>
            <div>
              <b>{s.otherCode}</b>
              <small>{s.first ? '1st innings' : 'Bowling'}</small>
            </div>
          </div>
        </div>
        <div className="hero-bottom">
          <span>
            <span className="green-dot" /> {m.status}
          </span>
          <span className="hero-venue">
            <Radio size={13} /> Shared demo feed
          </span>
        </div>
      </div>
    </div>
  );
}
function Stats({ s }) {
  const m = matchInfo(s);
  return (
    <div className="stats-grid">
      {[
        ['Runs needed', m.needed ?? '—', 'target remaining'],
        ['Balls left', m.left, 'legal deliveries'],
        ['Current RR', fmt(m.crr), 'runs / over'],
        ['Required RR', fmt(m.rrr), 'runs / over'],
      ].map(([name, value, sub]) => (
        <Card className="stat" key={name}>
          <span>{name}</span>
          <strong>{value}</strong>
          <small>{sub}</small>
        </Card>
      ))}
    </div>
  );
}

function ProgressCard({ s }) {
  const total = s.limit * 6;
  return (
    <Card>
      <SectionTitle
        icon={BarChart3}
        title="Innings progress"
        extra={<span className="mini-label">Legal balls</span>}
      />
      <div className="probability">
        <Ring value={Math.round((100 * s.legal) / total)} label={s.code} />
        <div className="legend">
          <div>
            <i className="dot india-dot" /> Bowled <strong>{s.legal}</strong>
          </div>
          <div>
            <i className="dot aus-dot" /> Unused <strong>{total - s.legal}</strong>
          </div>
        </div>
      </div>
    </Card>
  );
}
function Pitch({ s }) {
  const batter = s.batters[s.striker];
  return (
    <div className="pitch">
      <div className="oval-field">
        <div className="pitch-strip">
          <span className="crease one" />
          <span className="crease two" />
          <span className="stumps one">Ⅲ</span>
          <span className="stumps two">Ⅲ</span>
          <span className="ball-point" />
        </div>
      </div>
      <div className="pitch-player top">
        <span /> {s.other}
      </div>
      <div className="pitch-player bottom">
        <span /> {s.finished ? 'Innings closed' : batter.name}
      </div>
    </div>
  );
}
function NextBall({ s, onOpen }) {
  const m = matchInfo(s),
    next = s.balls + 1,
    b = s.batters[s.striker];
  return (
    <Card>
      <SectionTitle
        icon={Zap}
        title="Next delivery"
        extra={
          <button className="icon-button" aria-label="Open live match" onClick={onOpen}>
            <ArrowUpRight size={17} />
          </button>
        }
      />
      <div className="delivery">
        <span className="cricket-ball" />
        <div>
          <b>
            {m.completed
              ? 'Innings complete'
              : 'Over ' + Math.floor((next - 1) / 6) + '.' + (((next - 1) % 6) + 1)}
          </b>
          <p>{m.completed ? m.status : s.other + ' to ' + b.name}</p>
        </div>
      </div>
      <div className="mini-batter">
        <span>
          {m.completed ? 'Final score' : b.name} <b className="green">●</b>
        </span>
        <strong>
          {m.completed ? (
            s.runs + '/' + s.wickets
          ) : (
            <>
              {b.runs} <small>({b.balls})</small>
            </>
          )}
        </strong>
      </div>
    </Card>
  );
}
function Commentary({ s, limit = 8 }) {
  return (
    <div className="commentary-list">
      {[...s.events]
        .reverse()
        .slice(0, limit)
        .map((e) => (
          <div className="commentary-item" key={e.seq}>
            <span className="over-num">{e.display}</span>
            <Chip event={e} />
            <div>
              <b className={statusClass(e.outcome)}>{outcomeLabel(e.outcome)}</b>
              <p>{s.lines?.[e.seq]?.line || e.commentary || e.comment}</p>
              <small className="source-hint">#{e.seq} · {({groq:'Groq',gemini:'Gemini',openrouter:'OpenRouter'}[s.lines?.[e.seq]?.source] || 'Scorecard')}</small>
            </div>
            <span className="score-at">{e.score}</span>
          </div>
        ))}
    </div>
  );
}
function Recent({ s }) {
  return (
    <div className="latest-balls">
      {s.events.slice(-6).map((e) => (
        <Chip key={e.seq} event={e} />
      ))}
    </div>
  );
}
function HomePage({ s, setTab }) {
  return (
    <>
      <ScoreHero s={s} />
      <Stats s={s} />
      <div className="two-col">
        <ProgressCard s={s} />
        <NextBall s={s} onOpen={() => setTab('Live Match')} />
      </div>
      <div className="two-col bottom-grid">
        <Card>
          <SectionTitle
            icon={Activity}
            title="Recent deliveries"
            extra={
              <button className="text-button" onClick={() => setTab('Live Match')}>
                Live feed <ChevronRight size={15} />
              </button>
            }
          />
          <Recent s={s} />
          <Pitch s={s} />
        </Card>
        <Card>
          <SectionTitle icon={Radio} title="Live commentary" subtitle="Verified delivery details" />
          <Commentary s={s} limit={4} />
        </Card>
      </div>
    </>
  );
}
function Scorecard({ s }) {
  return (
    <>
      <h3>{s.team} batting</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Batting scorecard">
        <table>
          <thead>
            <tr>
              <th>Batter</th>
              <th>R</th>
              <th>B</th>
              <th>4s</th>
              <th>6s</th>
              <th>SR</th>
            </tr>
          </thead>
          <tbody>
            {s.batters
              .filter((b, i) => b.balls || i === s.striker || i === s.nonStriker)
              .map((b) => (
                <tr key={b.name}>
                  <td>
                    {b.name} <span className={b.out ? 'muted' : 'green'}>{b.out ? 'out' : '*'}</span>
                  </td>
                  <td>{b.runs}</td>
                  <td>{b.balls}</td>
                  <td>{b.fours}</td>
                  <td>{b.sixes}</td>
                  <td>{b.balls ? fmt((100 * b.runs) / b.balls) : '—'}</td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      <h3>{s.other} bowling</h3>
      <p className="muted-copy">This simulator does not record individual bowlers.</p>
    </>
  );
}

function LivePage({ s, feed, admin }) {
  const [sub, setSub] = useState('Live Feed');
  return (
    <>
      <ScoreHero s={s} compact />
      <Card className="controls">
        <div>
          <b>
            <Wifi size={16} /> {feed.status} · #{s.seq}
          </b>
          <small>
            {feed.paused
              ? 'The match continues while this tab is paused.'
              : feed.replay || 'Pause only this tab to test missed deliveries.'}
          </small>
        </div>
        <div className="control-buttons">
          {admin && <AdvanceButton />}
          <button className="secondary" onClick={feed.toggle}>
            {feed.paused ? <Play size={15} /> : <Pause size={15} />}{' '}
            {feed.paused ? 'Resume connection' : 'Pause connection'}
          </button>
        </div>
      </Card>
      <div className="segmented" role="tablist" aria-label="Live match views"
        onKeyDown={(event) => {
          const tabs = Array.from(event.currentTarget.querySelectorAll('[role=tab]'));
          const index = tabs.indexOf(event.target);
          const move = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 };
          if (!(event.key in move)) return;
          event.preventDefault();
          const next = tabs[(move[event.key] + tabs.length) % tabs.length];
          next.focus();
          next.click();
        }}>
        {['Live Feed', 'Scorecard', 'Players', 'Summary'].map((x) => (
          <button
            role="tab"
            id={'view-' + x.replace(' ', '-')}
            tabIndex={x === sub ? 0 : -1}
            aria-controls="live-panel"
            aria-selected={x === sub}
            key={x}
            onClick={() => setSub(x)}
            className={x === sub ? 'active' : ''}
          >
            {x}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="live-panel" aria-labelledby={'view-' + sub.replace(' ', '-')} tabIndex={0}>
      {sub === 'Live Feed' ? (
        <div className="two-col live-grid">
          <Card>
            <SectionTitle
              icon={Activity}
              title="Recent balls"
              subtitle={'Innings ' + s.innings + ' · ' + s.overs + ' overs'}
            />
            <Recent s={s} />
            <Pitch s={s} />
            <p className="small-note">Static pitch illustration · outcomes update above.</p>
          </Card>
          <Card>
            <SectionTitle
              icon={Radio}
              title="Ball-by-ball commentary"
              subtitle="Current game · both innings, newest first"
            />
            <div className="scroll-log" tabIndex={0} role="region" aria-label="Ball history">
              <Commentary s={{ events: s.log, lines: s.lines }} limit={s.log.length} />
            </div>
          </Card>
        </div>
      ) : sub === 'Scorecard' ? (
        <Card>
          <Scorecard s={s} />
        </Card>
      ) : sub === 'Players' ? (
        <Card>
          <SectionTitle icon={Users} title="Players" subtitle={s.team + ' batting lineup'} />
          <div className="players">
            {s.batters.map((b, i) => (
              <div key={b.name} className="player">
                <span className="avatar blue">
                  {b.name
                    .split(' ')
                    .map((x) => x[0])
                    .join('')}
                </span>
                <div>
                  <b>{b.name}</b>
                  <small>
                    {b.out
                      ? 'Dismissed'
                      : i === s.striker
                        ? 'On strike'
                        : i === s.nonStriker
                          ? 'Non-striker'
                          : 'Yet to bat'}
                  </small>
                </div>
                <strong>
                  {b.runs} ({b.balls})
                </strong>
              </div>
            ))}
          </div>
        </Card>
      ) : (
        <Card>
          <SectionTitle icon={BarChart3} title="Match summary" />
          <p className="summary-text">{s.team} {s.runs}/{s.wickets} in {s.overs} overs. {matchInfo(s).status}.</p>
          <Stats s={s} />
          <div className="two-col">
            <ProgressCard s={s} />
            <NextBall s={s} onOpen={() => setSub('Live Feed')} />
          </div>
        </Card>
      )}
      </div>
    </>
  );
}
const buckets = ['0-5', '6-10', '11+'];

function BoardMessage({ feed }) {
  if (feed.boardError)
    return (
      <Card>
        <p className="alert" role="alert">
          {feed.boardError}
        </p>
        <button className="secondary" onClick={feed.refreshBoard}>
          Retry
        </button>
      </Card>
    );
  if (!feed.board)
    return (
      <Card>
        <p role="status">Loading live predictions…</p>
      </Card>
    );
  return null;
}

function VoteCard({ board }) {
  const counts = buckets.map((b) => board.votes[b]);
  const total = counts.reduce((sum, n) => sum + n, 0);
  const percentages = counts.map((n) => (total ? Math.round((100 * n) / total) : 0));
  const top = counts.indexOf(Math.max(...counts));
  return (
    <Card>
      <SectionTitle
        icon={BarChart3}
        title="Prediction insights"
        subtitle={'Over ' + board.upcoming.over + ' · ' + total + ' ' + (total === 1 ? 'pick' : 'picks')}
      />
      {total ? (
        <>
          <div className="prediction-ring">
            <Ring value={percentages[top]} label={buckets[top] + ' runs'} />
            <div>
              <strong>
                {counts[top]} of {total}
              </strong>
              <p>picked {buckets[top]} runs</p>
            </div>
          </div>
          <div className="bars">
            {buckets.map((x, i) => (
              <div key={x}>
                <div>
                  <b>{x} runs</b>
                  <span>{percentages[i]}%</span>
                </div>
                <div className="bar-track">
                  <i
                    style={{
                      width: percentages[i] + '%',
                      background: counts[i] === counts[top] ? 'var(--green)' : '#58658c',
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </>
      ) : (
        <div className="empty">
          <BarChart3 size={28} />
          <b>No picks yet</b>
          <p>Votes will appear here when fans submit.</p>
        </div>
      )}
    </Card>
  );
}

function PredictionPage({ s, feed, user, openLogin }) {
  const [choice, setChoice] = useState(null);
  const [items, setItems] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [historyError, setHistoryError] = useState('');
  const [loading, setLoading] = useState(Boolean(user));
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!user) return;
    let active = true;
    setHistoryError('');
    authenticatedRequest('/api/matches/demo/predictions/me')
      .then((data) => {
        if (active) setItems(data.predictions);
      })
      .catch((err) => {
        if (active) setHistoryError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [user?.id, feed.historyVersion, retry]);

  const board = feed.board;
  if (!board || feed.boardError) return <BoardMessage feed={feed} />;
  const target = board.upcoming;
  const slot = [target.game, target.innings, target.over].join('-');
  const done = items.find(
    (p) => p.game === target.game && p.innings === target.innings && p.over === target.over,
  );
  const selected = done?.bucket || (choice?.slot === slot ? choice.bucket : null);
  const online = feed.status === 'Live' && s.game === board.game;
  const disabled = !online || busy || loading || Boolean(done) || Boolean(historyError);

  async function submit() {
    if (!user) {
      openLogin();
      return;
    }
    if (disabled || !selected) return;
    setBusy(true);
    setError('');
    try {
      const saved = await authenticatedRequest('/api/matches/demo/predictions', {
        method: 'POST',
        headers: { 'X-Prediction-Game': String(target.game) },
        body: JSON.stringify({ innings: target.innings, over: target.over, bucket: selected }),
      });
      setItems((old) => [saved, ...old.filter((p) => p.id !== saved.id)]);
    } catch (err) {
      setError(err.message);
      feed.refreshBoard();
    } finally {
      setBusy(false);
      setRetry((n) => n + 1);
    }
  }

  return (
    <>
      <div className="two-col predict-grid">
        <Card>
          <SectionTitle
            icon={Target}
            title="Match prediction"
            subtitle={'Now · Game ' + s.game + ' · Innings ' + s.innings + ' · Over ' + s.over}
          />
          <div className="prediction-banner">
            <span className="eyebrow">
              GAME {target.game} · INNINGS {target.innings}
            </span>
            <strong>Over {target.over}</strong>
            <span>How many runs will {target.team} score?</span>
          </div>
          <div className="options">
            {buckets.map((x, i) => (
              <button
                key={x}
                disabled={disabled}
                aria-pressed={selected === x}
                onClick={() => {
                  setChoice({ slot, bucket: x });
                  setError('');
                }}
                className={selected === x ? 'selected' : ''}
              >
                <span className="radio-dot">{selected === x && <Check size={13} />}</span>
                <strong>{x} runs</strong>
                <small>{['Tight over', 'Balanced over', 'Big over'][i]}</small>
              </button>
            ))}
          </div>
          <button
            className="primary block"
            onClick={submit}
            disabled={disabled || (!!user && !selected)}
          >
            {!online ? (
              'Waiting for live connection'
            ) : !user ? (
              'Log in to predict'
            ) : busy ? (
              'Submitting…'
            ) : loading ? (
              'Checking picks…'
            ) : done ? (
              <>
                <Check size={17} /> Prediction locked
              </>
            ) : (
              <>
                Submit prediction <ChevronRight size={17} />
              </>
            )}
          </button>
          <p className="small-note" role="status">
            {done
              ? 'Saved · ' + done.bucket + ' runs for over ' + target.over + '.'
              : 'Choose before the first delivery.'}{' '}
            Exact +10 · Adjacent +3 · Other 0
          </p>
          {error && (
            <div role="alert" className="alert">
              {error}
            </div>
          )}
        </Card>
        <VoteCard board={board} />
      </div>
      <Card>
        <SectionTitle
          icon={Clock3}
          title="Your predictions"
          subtitle="One pick per over. Results after six legal balls."
        />
        {!user ? (
          <button className="secondary" onClick={openLogin}>
            Log in to view your picks
          </button>
        ) : historyError ? (
          <>
            <p className="alert" role="alert">
              {historyError}
            </p>
            <button className="secondary" onClick={() => setRetry((n) => n + 1)}>
              Retry
            </button>
          </>
        ) : loading ? (
          <p role="status">Loading your picks…</p>
        ) : !items.length ? (
          <div className="empty">
            <Target size={28} />
            <b>No predictions yet</b>
            <p>Select a range to make your first pick.</p>
          </div>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Prediction history">
            <table>
              <thead>
                <tr>
                  <th>Game</th>
                  <th>Innings</th>
                  <th>Over</th>
                  <th>Pick</th>
                  <th>Actual</th>
                  <th>Status</th>
                  <th>Points</th>
                </tr>
              </thead>
              <tbody>
                {items.map((p) => (
                  <tr key={p.id}>
                    <td>{p.game}</td>
                    <td>{p.innings}</td>
                    <td>{p.over}</td>
                    <td>{p.bucket}</td>
                    <td>{p.actual_runs ?? '—'}</td>
                    <td>
                      <span
                        className={
                          'result ' + (p.status === 'scored' ? (p.points ? 'correct' : 'missed') : '')
                        }
                      >
                        {p.status}
                      </span>
                    </td>
                    <td>{p.status === 'pending' ? '—' : p.points}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function ChatPage({ feed, user, openLogin }) {
  const [input, setInput] = useState('');
  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const list = useRef(null);
  const follow = useRef(true);
  const { messages, moderation, chatError, refreshChat, addMessage } = feed;
  const live = feed.status === 'Live';

  useEffect(() => {
    if (follow.current && list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [messages]);

  async function send(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || sending || !live || !moderation) return;
    setSending(true);
    setError('');
    try {
      const saved = await authenticatedRequest('/api/matches/demo/chat', {
        method: 'POST',
        body: JSON.stringify({ text }),
      });
      follow.current = true;
      addMessage(saved);
      setInput('');
    } catch (problem) {
      setError(problem.message);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="chat-layout">
      <Card className="chat-card">
        <SectionTitle
          icon={MessageCircle}
          title="Fan chat"
          subtitle="Public room · Latest 100 messages"
          extra={<span className="mini-label">{live && <i className="green-dot" />} {feed.status}</span>}
        />
        {chatError && (
          <div className="alert" role="alert">
            {chatError} <button type="button" onClick={refreshChat}>Retry</button>
          </div>
        )}
        <div className="chat-messages" tabIndex={0} role="log" aria-label="Fan messages" ref={list}
          onScroll={(e) => {
            const el = e.currentTarget;
            follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 55;
          }}>
          {!messages.length && !chatError && (
            <p className="muted-copy">{moderation ? 'No messages yet. Start the conversation!' : 'Loading chat…'}</p>
          )}
          {messages.map((m) => {
            const mine = user?.id === m.user_id;
            const initials = m.name.split(/\s+/).slice(0, 2).map((word) => Array.from(word)[0]).join('');
            const date = new Date(m.createdAtMs);
            return (
              <div className={'message ' + (mine ? 'mine' : '')} key={m.id}>
                {!mine && <span aria-hidden="true" className={'avatar ' + ['blue', 'yellow', 'purple'][m.user_id % 3]}>
                  {initials.toUpperCase()}
                </span>}
                <div>
                  <div className="message-meta">
                    {mine ? 'You' : m.name}
                    <span title={date.toLocaleString()}>
                      {date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}
                    </span>
                  </div>
                  <div className="bubble">{m.text}</div>
                </div>
              </div>
            );
          })}
        </div>
        {error && <div className="alert" role="alert">{error}</div>}
        {!live && <p className="muted-copy" role="status">Reconnect to send messages.</p>}
        {user ? (
          <form className="composer" onSubmit={send}>
            <input
              aria-label="Chat message"
              placeholder={sending ? 'Checking message…' : 'Type a message...'}
              value={input}
              maxLength={240}
              readOnly={sending}
              onChange={(e) => {
                setInput(e.target.value);
                setError('');
              }}
            />
            <button className="primary square" aria-label="Send message"
              disabled={!input.trim() || sending || !live || !moderation}>
              <Send size={19} />
            </button>
          </form>
        ) : (
          <button className="primary" onClick={openLogin}>Log in to chat</button>
        )}
        {sending && <small role="status">Checking message…</small>}
      </Card>
      <div className="chat-side">
        <Card>
          <SectionTitle icon={ShieldCheck} title="Chat rules" />
          <ul className="rules">
            <li><Check /> Respect other fans. Keep personal details private.</li>
            <li><Check /> Up to 240 characters per message.</li>
            <li><Check /> Maximum 5 messages per 10 seconds.</li>
          </ul>
        </Card>
        <Card>
          <SectionTitle icon={Info} title="Moderation" />
          <p className="muted-copy">
            {['groq','gemini','openrouter','multi'].includes(moderation)
              ? 'AI moderation is configured. Messages that pass local checks are sent to an AI provider for review before posting.'
              : moderation === 'local'
                ? 'Local rules only. AI moderation is off. The server checks for common abusive words.'
                : 'Checking moderation settings…'}
          </p>
        </Card>
      </div>
    </div>
  );
}
function AIPage({ s, history, setHistory }) {
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const bottom = useRef(null);
  const request = useRef(null);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    const el = bottom.current?.parentElement;
    if (el) el.scrollTop = el.scrollHeight;
  }, [history, busy]);

  async function ask(question) {
    const q = question.trim();
    if (!q || busy || s.connection !== 'Live') return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setError('');
    setInput('');
    const timer = setTimeout(() => controller.abort('timeout'), 9500);
    try {
      const response = await fetch('/api/matches/demo/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error('Answer unavailable');
      const { answer } = await response.json();
      if (Number(response.headers.get('X-Match-Game')) !== s.game) {
        setError('The match has changed. Ask again for the new game.');
        return;
      }
      const source = response.headers.get('X-Answer-Source');
      const via = { gemini: 'Gemini', openrouter: 'OpenRouter', groq: 'Groq', local: 'Scorecard', fallback: 'Scorecard · AI unavailable', refused: 'Match only' };
      const seq = response.headers.get('X-Match-Seq');
      setHistory((old) => [
        ...old.slice(-39), { role: 'user', text: q },
        { role: 'assistant', text: answer, label: via[source] + ' · #' + seq },
      ]);
    } catch {
      setInput(q);
      setError('Could not fetch an answer. Please retry.');
    } finally {
      clearTimeout(timer);
      setBusy(false);
    }
  }
  return (
    <div className="chat-layout">
      <Card className="chat-card">
        <SectionTitle
          icon={Bot}
          title="Ask the match"
          subtitle="Ask about the simulated match"
          extra={<span className="mini-label">Game {s.game}</span>}
        />
        <div className="chat-messages" tabIndex={0} role="log" aria-label="Questions and answers">
          {history.map((m, i) => (
            <div key={i} className={'message ' + (m.role === 'user' ? 'mine' : '')}>
              {m.role === 'assistant' && (
                <span className="avatar ai">
                  <Bot size={20} />
                </span>
              )}
              <div>
                <div className="message-meta">{m.role === 'user' ? 'You' : m.label || 'Match Assistant'}</div>
                <div className="bubble">{m.text}</div>
              </div>
            </div>
          ))}
          {busy && <span role="status">Checking the scorecard…</span>}
          <div ref={bottom} />
        </div>
        {error && <div role="alert" className="alert">{error}</div>}
        {s.connection !== 'Live' && <p role="status">Reconnect to ask a question.</p>}
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            ask(input);
          }}
        >
          <input
            aria-label="Ask about match" maxLength={240} readOnly={busy}
            placeholder="Ask a question about the match..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button className="primary square" aria-label="Ask question" disabled={!input.trim() || busy || s.connection !== 'Live'}>
            <Send size={19} />
          </button>
        </form>
      </Card>
      <div className="chat-side">
        <Card>
          <SectionTitle icon={Sparkles} title="Try asking" />
          <div className="prompt-list">
            {prompts.map((p) => (
              <button key={p} disabled={busy || s.connection !== 'Live'} onClick={() => ask(p)}>
                {p}
                <ChevronRight size={15} />
              </button>
            ))}
          </div>
        </Card>
        <Card>
          <SectionTitle icon={ShieldCheck} title="Grounded in match data" />
          <p className="muted-copy">
            Answers use saved balls from this game. Each answer shows its source and delivery number.
            Questions about other games, predictions or missing data are declined.
          </p>
        </Card>
      </div>
    </div>
  );
}
function Leaderboard({ feed, user }) {
  if (!feed.board || feed.boardError) return <BoardMessage feed={feed} />;
  const list = feed.board.leaderboard;
  const mine = list.find((row) => row.user_id === user?.id);
  return (
    <>
      <div className="leader-intro">
        <div>
          <Trophy size={28} />
          <h2>Match leaderboard</h2>
          <p>Game {feed.board.game} · Both innings</p>
        </div>
        <div className="your-score" aria-live="polite">
          <span>{user ? 'YOUR POINTS' : 'FANS RANKED'}</span>
          <strong>{user ? (mine?.points ?? 0) : list.length}</strong>
          <small>{user ? (mine ? 'Rank #' + mine.rank : 'No scored picks') : 'Current game'}</small>
        </div>
      </div>
      <Card>
        <SectionTitle
          icon={Trophy}
          title="Top fans"
          subtitle="Sorted by points, then exact picks and account ID."
        />
        {!list.length ? (
          <div className="empty">
            <Trophy size={28} />
            <b>No scores yet</b>
            <p>The first scored over will reveal the rankings.</p>
          </div>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Fan rankings">
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Fan</th>
                  <th>Correct</th>
                  <th>Scored</th>
                  <th>Points</th>
                </tr>
              </thead>
              <tbody>
                {list.map((row, i) => {
                  const me = row.user_id === user?.id;
                  return (
                    <tr key={row.user_id} className={me ? 'you-row' : ''}>
                      <td>
                        {i < 3 && (
                          <span className={'medal medal-' + i}>
                            <Medal size={18} />
                          </span>
                        )}{' '}
                        #{row.rank}
                      </td>
                      <td>
                        <div className="name-cell">
                          <span className={'avatar ' + (me ? 'green' : 'blue')}>
                            {row.name.slice(0, 2).toUpperCase()}
                          </span>
                          <b>
                            {row.name} {me && <span className="green">(You)</span>}
                          </b>
                        </div>
                      </td>
                      <td>{row.correct}</td>
                      <td>{row.total_predictions}</td>
                      <td>
                        <b>{row.points}</b>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function Profile({ auth, close }) {
  const [mode, setMode] = useState('login');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const dialog = useRef(null);
  const signup = mode === 'signup';

  useEffect(() => {
    const modal = dialog.current;
    const opener = document.activeElement;
    modal.showModal();
    return () => {
      modal.close();
      if (opener?.isConnected) opener.focus();
    };
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError('');
    try {
      await auth.signIn(mode, fields);
      close();
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      className="modal"
      aria-label="Account"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) close();
      }}
    >
      <button
        type="button"
        className="icon-button modal-close"
        disabled={busy}
        onClick={close}
        aria-label="Close account"
      >
        <X />
      </button>
      <SectionTitle
        icon={UserRound}
        title={auth.user ? 'My account' : 'Krikbuzz account'}
        subtitle={auth.user ? 'Signed in on this tab' : 'You can watch the live match as a guest.'}
      />
      {auth.user ? (
        <div className="account-details">
          <strong>{auth.user.name}</strong>
          <span>{auth.user.email}</span>
          <span className="mini-label">{auth.user.role === 'admin' ? 'Admin' : 'Fan'}</span>
          <button
            className="secondary"
            onClick={() => {
              auth.logout();
              close();
            }}
          >
            <LogOut size={16} /> Log out
          </button>
        </div>
      ) : (
        <>
          <div className="segmented">
            {['login', 'signup'].map((tab) => (
              <button
                key={tab}
                type="button"
                className={mode === tab ? 'active' : ''}
                aria-pressed={mode === tab}
                disabled={busy}
                onClick={() => {
                  setMode(tab);
                  setError('');
                }}
              >
                {tab === 'login' ? 'Log in' : 'Sign up'}
              </button>
            ))}
          </div>
          <form key={mode} onSubmit={submit} aria-busy={busy}>
            {signup && (
              <label>
                Display name
                <input name="name" autoComplete="name" placeholder="Your name" required maxLength={60} />
              </label>
            )}
            <label>
              Email
              <input
                name="email"
                type="email"
                autoComplete="email"
                placeholder="you@example.com"
                maxLength={320}
                required
              />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                autoComplete={signup ? 'new-password' : 'current-password'}
                placeholder={signup ? '8–128 characters' : 'Enter your password'}
                minLength={signup ? 8 : 1}
                maxLength={128}
                required
              />
            </label>
            {error && (
              <div className="alert" role="alert">
                {error}
              </div>
            )}
            <button type="submit" className="primary block" disabled={busy}>
              {busy ? 'Please wait…' : signup ? 'Create account' : 'Log in'}
            </button>
          </form>
        </>
      )}
    </dialog>
  );
}

function AdvanceButton() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function advance() {
    if (busy) return;
    setBusy(true);
    setMessage('');
    try {
      const ball = await authenticatedRequest('/api/matches/demo/simulate', { method: 'POST' });
      // The existing socket applies the delivery exactly once for every viewer.
      setMessage('Advanced to #' + ball.seq);
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div>
      <button className="primary" onClick={advance} disabled={busy}>
        {busy ? 'Advancing…' : 'Advance one ball'}
      </button>
      {message && <small role="status">{message}</small>}
    </div>
  );
}

function App() {
  const feed = useLiveMatch();
  const [tab, setTab] = useState('Home');
  const auth = useAuth();
  const name = auth.user?.name ?? 'Guest';
  const role = auth.user?.role;
  const [profile, setProfile] = useState(false);
  const [history, setHistory] = useState([]);
  const game = feed.score?.game;
  useEffect(() => {
    setHistory([
      { role: 'assistant', text: 'Ask about this game’s top scorer, run rate, target or latest ball.' },
    ]);
  }, [game]);
  if (!feed.score)
    return (
      <main className="main">
        <Brand />
        <Card>
          <h2 role="status">{feed.status}…</h2>
          <p className="muted-copy">Start FastAPI on port 8000. This page retries automatically.</p>
        </Card>
      </main>
    );
  const s = { ...feed.score, connection: feed.status };
  const m = matchInfo(s);
  const page = {
    Home: <HomePage s={s} setTab={setTab} />,
    'Live Match': <LivePage s={s} feed={feed} admin={role === 'admin'} />,
    Predictions: (
      <PredictionPage
        key={auth.user?.id ?? 'guest'}
        s={s}
        user={auth.user}
        feed={feed}
        openLogin={() => !auth.checking && setProfile(true)}
      />
    ),
    'Fan Chat': (
      <ChatPage key={auth.user?.id ?? 'guest'} feed={feed} user={auth.user} openLogin={() => !auth.checking && setProfile(true)} />
    ),
    'AI Assistant': <AIPage key={s.game} s={s} history={history} setHistory={setHistory} />,
    Leaderboard: <Leaderboard user={auth.user} feed={feed} />,
  };
  const descriptions = {
    Home: 'Follow the match, ball by ball.',
    'Live Match': 'Scorecard, deliveries and commentary.',
    Predictions: 'Make your prediction for the next full over.',
    'Fan Chat': 'Join the conversation with cricket fans.',
    'AI Assistant': 'Get answers from the current match data.',
    Leaderboard: 'See how your predictions compare.',
  };
  return (
    <>
      <header className="site-header">
        <div className="header-inner">
          <Brand />
          <nav className="desktop-nav" aria-label="Main navigation">
            {tabs.map(([label, Icon]) => (
              <button
                key={label}
                className={tab === label ? 'active' : ''}
                onClick={() => setTab(label)}
              >
                <Icon size={17} />
                {label}
              </button>
            ))}
          </nav>
          <button
            className="profile-btn"
            title="Open account"
            disabled={auth.checking}
            onClick={() => setProfile(true)}
          >
            <span className="avatar account">
              <UserRound size={18} />
            </span>
            <span className="profile-name">
              {auth.checking ? 'Checking…' : auth.user ? name : 'Log in'}
              <small>{role === 'admin' ? 'Admin' : role === 'fan' ? 'Fan' : 'Guest'}</small>
            </span>
            <ChevronDown size={16} />
          </button>
        </div>
      </header>
      <main className="main">
        {auth.notice && (
          <div className="alert" role="alert">
            {auth.notice}
          </div>
        )}
        <div className="page-heading">
          <div>
            <div className="eyebrow breadcrumb">
              MATCH CENTRE <span>/</span> {s.teams.join(' vs ')}
            </div>
            <h1>{tab === 'Home' ? 'Match overview' : tab}</h1>
            <p>{descriptions[tab]}</p>
          </div>
          <span className="demo-pill" role="status">
            <Wifi size={14} /> {feed.status}
          </span>
        </div>
        {tab !== 'Home' && tab !== 'Live Match' && (
          <button className="mini-score" onClick={() => setTab('Live Match')}>
            <div>
              <span className="live-tag">
                <i /> {feed.status === 'Live' ? (m.completed ? 'END' : 'LIVE') : feed.status}
              </span>
              <b>
                {s.code} {s.runs}/{s.wickets}
              </b>
              <small>({overs(s.balls)})</small>
              <span className="mini-vs">vs</span>
              <b>
                {s.otherCode} {s.first ? s.first.runs + '/' + s.first.wickets : '—'}
              </b>
            </div>
            <span>
              {m.status}
              <ChevronRight size={16} />
            </span>
          </button>
        )}
        <div className="page-content">{page[tab]}</div>
        <footer>
          <span>Krikbuzz Live · Simulated cricket</span>
          <span>Answers use this game’s saved deliveries.</span>
        </footer>
      </main>
      <nav className="mobile-nav" aria-label="Mobile navigation">
        {tabs.map(([label, Icon, short]) => (
          <button key={label} className={tab === label ? 'active' : ''} onClick={() => setTab(label)}>
            <Icon size={20} />
            <span>{short}</span>
          </button>
        ))}
      </nav>
      {profile && <Profile auth={auth} close={() => setProfile(false)} />}
    </>
  );
}
createRoot(document.getElementById('root')).render(<App />);
