import { useEffect, useState } from 'react';

const tokenKey = 'krikbuzz.token';
const expiredEvent = 'krikbuzz:expired';

function readToken() {
  try {
    return sessionStorage.getItem(tokenKey);
  } catch {
    return null; // Private browser settings can disable storage. The score stays public.
  }
}

function clearToken() {
  try {
    sessionStorage.removeItem(tokenKey);
  } catch {
    // No stored session is accessible in this tab.
  }
}

// Use only for same-origin API paths. A rejected login is different from an
// expired session, so only protected requests emit the expired event.
async function request(path, options, token) {
  const url = new URL(path, location.origin);
  if (url.origin !== location.origin || !url.pathname.startsWith('/api/')) {
    throw new Error('Expected a local API path.');
  }
  const headers = new Headers(options.headers);
  if (options.body) headers.set('Content-Type', 'application/json');
  if (token) headers.set('Authorization', 'Bearer ' + token);
  let response;
  try {
    response = await fetch(url, {
      ...options,
      headers,
      cache: 'no-store',
      signal: options.signal ?? AbortSignal.timeout(12000),
    });
  } catch {
    throw new Error('Cannot reach the server. Check the connection and try again.');
  }
  if (token && response.status === 401 && token === readToken()) {
    clearToken();
    window.dispatchEvent(new Event(expiredEvent));
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : 'Request failed. Please try again.',
    );
  }
  return data;
}

export function authenticatedRequest(path, options = {}) {
  const token = readToken();
  if (!token) {
    window.dispatchEvent(new Event(expiredEvent));
    throw new Error('Please sign in again.');
  }
  return request(path, options, token);
}

export function useAuth() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(Boolean(readToken()));
  const [notice, setNotice] = useState('');

  function logout() {
    clearToken();
    setUser(null);
    setNotice('');
  }

  useEffect(() => {
    let disposed = false;
    let retry;
    let inFlight = false;
    const token = readToken();
    function expire() {
      clearTimeout(retry);
      setUser(null);
      setChecking(false);
      setNotice('Session expired or invalid. Please sign in again.');
    }
    async function validate() {
      if (disposed || inFlight || token !== readToken() || !token) return;
      clearTimeout(retry);
      inFlight = true;
      try {
        const profile = await authenticatedRequest('/api/auth/me', { signal: AbortSignal.timeout(5000) });
        if (!disposed && token === readToken()) {
          setUser(profile);
          setChecking(false);
          setNotice('');
          window.removeEventListener('online', validate);
        }
      } catch {
        // The request helper clears an invalid JWT only on HTTP 401.
        if (!disposed && token === readToken()) {
          setNotice('Could not verify your session. Retrying automatically…');
          retry = setTimeout(validate, 2500);
        }
      } finally {
        inFlight = false;
      }
    }
    window.addEventListener(expiredEvent, expire);
    if (token) {
      window.addEventListener('online', validate);
      validate();
    } else setChecking(false);
    return () => {
      disposed = true;
      clearTimeout(retry);
      window.removeEventListener('online', validate);
      window.removeEventListener(expiredEvent, expire);
    };
  }, []);

  useEffect(() => {
    if (!user) return;
    const token = readToken();
    // This only schedules UI logout. The API verifies every protected request.
    const payload = token?.split('.')[1]?.replaceAll('-', '+').replaceAll('_', '/');
    let expires;
    try {
      expires = JSON.parse(atob(payload)).exp * 1000;
    } catch {
      expires = 0;
    }
    const timer = setTimeout(
      () => {
        if (token === readToken()) {
          clearToken();
          window.dispatchEvent(new Event(expiredEvent));
        }
      },
      Math.max(0, expires - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [user]);

  async function signIn(mode, fields) {
    const data = await request('/api/auth/' + mode, {
      method: 'POST',
      body: JSON.stringify(fields),
    });
    try {
      sessionStorage.setItem(tokenKey, data.token);
    } catch {
      throw new Error('Enable browser session storage to sign in.');
    }
    setNotice('');
    setChecking(false);
    setUser(data.user);
  }

  return { user, checking, notice, signIn, logout };
}
