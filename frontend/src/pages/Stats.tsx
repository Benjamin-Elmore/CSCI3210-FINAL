import { useSearchParams } from 'react-router';
import { api, formatDate, type CountRow } from '../api';
import Loading from '../components/Loading';
import { useLoad } from '../useLoad';
import { usePageTitle } from '../usePageTitle';

const WINDOWS = [7, 30, 90];
const ACTION_LABELS: Record<string, string> = { 'auth.login': 'Signed in', 'auth.register': 'Created account' };

function pct(part: number, whole: number) {
  return whole ? `${Math.round((part / whole) * 100)}%` : '0%';
}

function Tile({ label, value, note }: { label: string; value: number; note?: string }) {
  return (
    <div className="stat">
      <dt className="stat__label">{label}</dt>
      <dd className="stat__value">{value.toLocaleString()}</dd>
      {note && <dd className="stat__note">{note}</dd>}
    </div>
  );
}

function Breakdown<T>({ caption, rows, total }: { caption: string; rows: CountRow<T>[]; total: number }) {
  return (
    <div className="table-wrap">
      <table className="doc-table stat-table">
        <caption>{caption}</caption>
        <thead><tr><th scope="col">Group</th><th scope="col" className="num">Accounts</th><th scope="col" className="num">Share</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={String(r.value)}>
              <th scope="row">{r.label}</th>
              <td className="num mono">{r.count}</td>
              <td className="num mono">{pct(r.count, total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Stats() {
  const [params, setParams] = useSearchParams();
  const asked = Number(params.get('days'));
  const days = WINDOWS.includes(asked) ? asked : 30;
  const stats = useLoad(() => api.stats(days), String(days));
  usePageTitle('Stats');

  const data = stats.data;
  const a = data?.accounts;
  const act = data?.activity;
  const busyDays = act?.daily.filter((d) => d.logins || d.failed || d.registrations) ?? [];

  return (
    <section className="section section--num" aria-labelledby="stats-title">
      <h1 id="stats-title" className="section__title"><span aria-hidden="true">06 / </span>Stats</h1>
      <p className="section__lede">
        Account numbers and who signs in or creates an account, counted from the user list and the audit log. Days are UTC.
      </p>

      <div className="field stat-window">
        <label htmlFor="s-days">Period</label>
        <select id="s-days" value={days} onChange={(e) => setParams({ days: e.target.value })}>
          {WINDOWS.map((w) => <option key={w} value={w}>Last {w} days</option>)}
        </select>
      </div>

      <div aria-live="polite">
        {stats.loading && !data ? <Loading label="Loading stats" /> : stats.error || !a || !act ? (
          <p className="alert alert--error" role="alert">{stats.error?.message ?? 'Could not load.'}</p>
        ) : (
          <>
            <h2 className="subhead">Test logins</h2>
            <p className="meta">
              Every sign-in and failed try on the shared accounts{' '}
              {data.tracked.accounts.map((n, i) => <span key={n}>{i ? ' and ' : ''}<strong className="mono">{n}</strong></span>)}
              , last {data.days} days, newest first. Location, address and browser show who used them. Location is approximate (from the IP address).
            </p>
            <div className="table-wrap" tabIndex={0} aria-label="Test login sign-ins, scrollable">
              <table className="doc-table stat-table stack-table tracked-table">
                <caption className="visually-hidden">Sign-ins on shared test accounts</caption>
                <thead>
                  <tr>
                    <th scope="col">Time</th><th scope="col">Account</th><th scope="col">Result</th>
                    <th scope="col">Location</th><th scope="col">IP</th><th scope="col">Browser</th>
                  </tr>
                </thead>
                <tbody>
                  {data.tracked.events.length ? data.tracked.events.map((e, i) => (
                    <tr key={i} className="row--tracked">
                      <td data-label="Time" className="mono">{formatDate(e.created_at)}</td>
                      <th scope="row" data-label="Account" className="mono">{e.username}</th>
                      <td data-label="Result">
                        <span className={`state state--${e.allowed ? 'active' : 'revoked'}`}>{e.allowed ? 'Signed in' : 'Wrong password'}</span>
                      </td>
                      <td data-label="Location" className="tracked-location">{e.location || (e.ip ? 'Unknown' : '—')}</td>
                      <td data-label="IP" className="mono">{e.ip ?? '—'}</td>
                      <td data-label="Browser">{e.browser || '—'}</td>
                    </tr>
                  )) : (
                    <tr><td colSpan={6} className="empty">Nobody has used the test logins in this period.</td></tr>
                  )}
                </tbody>
              </table>
            </div>

            <h2 className="subhead">Accounts</h2>
            <dl className="stat-grid">
              <Tile label="Total accounts" value={a.total} note={`${a.active} active, ${a.inactive} disabled`} />
              <Tile label="Signed in, last 7 days" value={a.signed_in_7d} note={`${pct(a.signed_in_7d, a.total)} of accounts`} />
              <Tile label="Signed in, last 30 days" value={a.signed_in_30d} note={`${pct(a.signed_in_30d, a.total)} of accounts`} />
              <Tile label="Never signed in" value={a.never_signed_in} />
            </dl>
            <div className="stat-columns">
              <Breakdown caption="By role" rows={a.by_role} total={a.total} />
              <Breakdown caption="By clearance" rows={a.by_clearance} total={a.total} />
            </div>

            <h2 className="subhead">Sign-ins and sign-ups, last {data.days} days</h2>
            <dl className="stat-grid">
              <Tile label="Sign-ins" value={act.logins} note={`${act.unique_users} different people`} />
              <Tile label="Failed sign-ins" value={act.failed_logins} note="Wrong username or password" />
              <Tile label="Accounts created" value={act.registrations} />
              <Tile label="New accounts (by join date)" value={a.new_in_window} note="Includes ones the seed or an officer made" />
            </dl>

            <div className="table-wrap" tabIndex={0} aria-label="Daily counts, scrollable">
              <table className="doc-table stat-table stack-table">
                <caption>By day, newest first{busyDays.length < act.daily.length ? ' (days with no activity hidden)' : ''}</caption>
                <thead>
                  <tr>
                    <th scope="col">Day (UTC)</th><th scope="col" className="num">Sign-ins</th>
                    <th scope="col" className="num">Failed</th><th scope="col" className="num">Accounts created</th>
                  </tr>
                </thead>
                <tbody>
                  {busyDays.length ? busyDays.map((d) => (
                    <tr key={d.date}>
                      <th scope="row" data-label="Day" className="mono">{d.date}</th>
                      <td data-label="Sign-ins" className="num mono">{d.logins}</td>
                      <td data-label="Failed" className="num mono">{d.failed}</td>
                      <td data-label="Accounts created" className="num mono">{d.registrations}</td>
                    </tr>
                  )) : (
                    <tr><td colSpan={4} className="empty">No sign-ins or new accounts in this period.</td></tr>
                  )}
                </tbody>
              </table>
            </div>

            <h2 className="subhead">Latest</h2>
            {data.recent.length ? (
              <ol className="stat-recent">
                {data.recent.map((r, i) => (
                  <li key={i}>
                    <span className="mono">{formatDate(r.created_at)}</span>
                    {' '}<strong>{r.username ?? 'deleted user'}</strong> {ACTION_LABELS[r.action] ?? r.action}
                  </li>
                ))}
              </ol>
            ) : <p className="empty">Nobody has signed in or created an account in this period.</p>}
          </>
        )}
      </div>
    </section>
  );
}
