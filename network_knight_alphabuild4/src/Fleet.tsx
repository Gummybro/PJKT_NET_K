import React, { useEffect, useState } from "react";
import {
  Shield,
  LayoutDashboard,
  Monitor,
  ScrollText,
  Bell,
  SlidersHorizontal,
  FileText,
  Settings,
  LogOut,
  RefreshCw,
  Check,
  Eye,
  RotateCcw,
  ChevronRight,
  Download,
  Search,
  Plus,
  Activity,
} from "lucide-react";
import "./fleet.css";

type Item = Record<string, any>;
const tabSessions: Record<string, string> = {};
const headers = {
  "Content-Type": "application/json",
  "X-Network-Knight": "dashboard",
};
async function api(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
) {
  const r = await fetch("/api" + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  });
  const value = await r.json();
  if (!r.ok)
    throw new Error(
      typeof value.detail === "string" ? value.detail : "Request failed",
    );
  return value;
}
function useData(path: string, revision: number, interval = 4000) {
  const [data, setData] = useState<any>(null),
    [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    setData(null);
    const load = async () => {
      try {
        const d = await api(path, "GET", undefined, controller.signal);
        if (active) {
          setData(d);
          setError("");
        }
      } catch (e) {
        if (active) setError((e as Error).message);
      } finally {
        if (active) timer = setTimeout(load, interval);
      }
    };
    void load();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, revision, interval]);
  return { data, error };
}
const when = (v?: string) =>
  v ? new Date(v).toLocaleString() : "Not received yet";
function Badge({ value }: { value: string }) {
  return <span className={"badge " + value}>{value.replaceAll("_", " ")}</span>;
}
function Empty({ children }: { children: React.ReactNode }) {
  return (
    <div className="empty">
      <Shield size={30} />
      <p>{children}</p>
    </div>
  );
}
function Json({ value }: { value: unknown }) {
  return <pre>{JSON.stringify(value, null, 2)}</pre>;
}
function save(name: string, value: unknown) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(value, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
type Action = (work: () => Promise<any>, message?: string) => Promise<void>;

export default function Fleet() {
  const [me, setMe] = useState<Item | null>(null),
    [checking, setChecking] = useState(true),
    [tab, setTab] = useState("Overview"),
    [revision, setRevision] = useState(0);
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    api("/me")
      .then(setMe)
      .catch(() => {})
      .finally(() => setChecking(false));
  }, []);
  useEffect(() => {
    if (!me) return;
    const key = "nk-session-" + me.username;
    const navigation = performance.getEntriesByType("navigation")[0] as
      PerformanceNavigationTiming | undefined;
    const token =
      tabSessions[key] ||
      (navigation?.type === "reload" && sessionStorage.getItem(key)) ||
      crypto.randomUUID();
    tabSessions[key] = token;
    sessionStorage.setItem(key, token);
    void api("/log-sessions", "POST", { token }).catch(() => {});
  }, [me?.username]);
  const act: Action = async (work, message = "Saved successfully") => {
    setBusy(true);
    setError("");
    try {
      await work();
      setNotice(message);
      setRevision((n) => n + 1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  if (checking)
    return (
      <div className="login">
        <Shield />
        <h1>Connecting to Network Knight…</h1>
      </div>
    );
  if (!me)
    return (
      <div className="login">
        <div className="login-card">
          <div className="brand-icon">
            <Shield size={34} />
          </div>
          <p className="eyebrow">NETWORK KNIGHT · ALPHA 4</p>
          <h1>
            Your security.
            <br />
            One clear view.
          </h1>
          <p>
            Sign in to see your company’s computers, real events and security
            alerts.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              void act(async () => {
                await api("/login", "POST", Object.fromEntries(f));
                setMe(await api("/me"));
              }, "Signed in");
            }}
          >
            <label>
              Username
              <input name="username" autoComplete="username" required />
            </label>
            <label>
              Password
              <input
                name="password"
                type="password"
                autoComplete="current-password"
                required
              />
            </label>
            <button className="primary" disabled={busy}>
              Sign in <ChevronRight size={18} />
            </button>
          </form>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <small>
            First launch? Create your admin account in the startup terminal.
            Windows elevation controls OS log access; your dashboard role
            controls management access.
          </small>
        </div>
      </div>
    );
  const pages = [
    ["Overview", LayoutDashboard],
    ["Devices", Monitor],
    ["Event logs", ScrollText],
    ["Alerts", Bell],
    ["Detection rules", SlidersHorizontal],
    ["Reports", FileText],
    ...(me.role === "admin" ? [["Administration", Settings]] : []),
  ] as const;
  return (
    <div className="shell">
      <aside>
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setTab("Overview");
          }}
        >
          <Shield size={32} />
          <span>
            NETWORK
            <br />
            <strong>KNIGHT</strong>
          </span>
        </a>
        <p className="eyebrow">SECURITY WORKSPACE</p>
        <nav>
          {pages.map(([name, Icon]) => (
            <button
              key={name as string}
              className={tab === name ? "selected" : ""}
              onClick={() => {
                setTab(name as string);
                setError("");
                setNotice("");
              }}
            >
              <Icon size={21} />
              {name as string}
              <ChevronRight className="arrow" size={15} />
            </button>
          ))}
        </nav>
        <div className="aside-bottom">
          <div className="live-dot" /> REAL DATA ONLY<p>{me.company}</p>
          <small>
            {me.username} · {me.role}
          </small>
          <button
            onClick={() =>
              void act(async () => {
                await api("/logout", "POST", {});
                setMe(null);
                setTab("Overview");
              }, "Signed out")
            }
          >
            <LogOut size={16} />
            Sign out
          </button>
        </div>
      </aside>
      <main>
        <header>
          <div>
            <p className="eyebrow">{me.company} / MONITORING</p>
            <h1>{tab}</h1>
          </div>
          <div className="header-tools">
            <span className="build">ALPHA 04</span>
            <button
              title="Refresh data"
              onClick={() => setRevision((n) => n + 1)}
            >
              <RefreshCw size={17} />
              Refresh
            </button>
          </div>
        </header>
        {error && (
          <div className="error" role="alert">
            {error}
            <button onClick={() => setError("")}>Dismiss</button>
          </div>
        )}
        {notice && (
          <div className="success" role="status">
            <Check size={18} />
            {notice}
            <button onClick={() => setNotice("")}>Dismiss</button>
          </div>
        )}
        <fieldset disabled={busy} className="workspace">
          {tab === "Overview" && <Overview revision={revision} />}
          {tab === "Devices" && (
            <Devices me={me} revision={revision} act={act} />
          )}
          {tab === "Event logs" && (
            <Logs me={me} revision={revision} act={act} />
          )}
          {tab === "Alerts" && <Alerts me={me} revision={revision} act={act} />}
          {tab === "Detection rules" && (
            <Rules me={me} revision={revision} act={act} />
          )}
          {tab === "Reports" && (
            <Reports me={me} revision={revision} act={act} />
          )}
          {tab === "Administration" && me.role === "admin" && (
            <Administration me={me} revision={revision} act={act} />
          )}
        </fieldset>
        <footer>
          Network Knight · FastAPI + React + SQLite · Dashboard refreshes every
          4 seconds. Closing this tab does not stop monitoring.
        </footer>
      </main>
    </div>
  );
}

function DataError({ error }: { error: string }) {
  return error ? (
    <div className="error" role="alert">
      Connection or permission problem: {error}. Displayed data may be stale.
    </div>
  ) : null;
}
function Overview({ revision }: { revision: number }) {
  const { data: d, error } = useData("/summary", revision),
    { data: devices } = useData("/devices", revision);
  if (!d)
    return (
      <>
        <DataError error={error} />
        <Empty>Waiting for the monitoring server…</Empty>
      </>
    );
  const unhealthy = (devices || []).filter(
    (x: Item) => !x.retired && !["healthy", "paused"].includes(x.health),
  );
  return (
    <>
      <DataError error={error} />
      <div className="hero">
        <div>
          <p className="eyebrow">CONTINUOUS SECURITY MONITORING</p>
          <h2>
            Know what’s happening.
            <br />
            Know where to look.
          </h2>
          <p>
            Real evidence from your enrolled computers, with collection health
            and response deadlines in one place.
          </p>
        </div>
        <div className="radar">
          <Shield size={66} />
          <span className="radar-label">
            {devices?.filter((x: Item) => !x.retired).length || 0} enrolled
            devices
          </span>
        </div>
      </div>
      <div className="stats">
        <Stat label="Retained events" value={d.total} />
        <Stat label="Open alerts" value={d.alerts.open || 0} tone="orange" />
        <Stat
          label="Devices needing review"
          value={unhealthy.length}
          tone="purple"
        />
        <Stat
          label="Resolved alerts"
          value={d.alerts.resolved || 0}
          tone="green"
        />
      </div>
      <div className="columns">
        <section>
          <h2>
            <Activity size={19} />
            Monitoring status
          </h2>
          <p className="muted">
            Health and response deadlines are checked even while your browser is
            closed.
          </p>
          <p>
            Last background health check: <strong>{when(d.worker_last)}</strong>
          </p>
          {d.worker_error && <p className="error">{d.worker_error}</p>}
          {devices?.map((x: Item) => (
            <div className="row" key={x.id}>
              <div>
                <strong>{x.name}</strong>
                <small>
                  {x.os} · Last contact {when(x.last_seen)}
                </small>
              </div>
              <Badge value={x.retired ? "retired" : x.health} />
            </div>
          ))}
          {!devices?.length && (
            <Empty>Enroll your first computer in Devices.</Empty>
          )}
        </section>
        <section>
          <h2>Event severity</h2>
          <p className="muted">
            Counts across your company’s retained event history.
          </p>
          {["critical", "high", "medium", "low", "info"].map((s) => (
            <div className="bar-row" key={s}>
              <Badge value={s} />
              <div className="bar-track">
                <div
                  style={{
                    width: `${d.total && d.by_severity[s] ? Math.max(1, (100 * d.by_severity[s]) / d.total) : 0}%`,
                  }}
                />
              </div>
              <strong>{d.by_severity[s] || 0}</strong>
            </div>
          ))}
        </section>
      </div>
      <section>
        <h2>
          <Bell size={19} />
          Notifications & response deadlines
        </h2>
        {d.notifications.length ? (
          d.notifications.map((n: Item) => (
            <div className="notice-row" key={n.id}>
              <Badge value={n.kind} />
              <div>
                <p>{n.message}</p>
                <small>
                  {when(n.at)}
                  {n.email
                    ? " · Email " +
                      (n.delivered ? "delivered" : n.error || "queued")
                    : " · Dashboard notification"}
                </small>
              </div>
            </div>
          ))
        ) : (
          <Empty>
            No notifications yet. New health changes and overdue alerts will
            appear here.
          </Empty>
        )}
      </section>
      <details className="panel">
        <summary>Collection history & analysis status</summary>
        {d.jobs.map((j: Item) => (
          <div className="row" key={j.kind}>
            <strong>{j.kind}</strong>
            <span>
              {j.error || "Running"} · {when(j.cursor)}
            </span>
          </div>
        ))}
        {d.health_history.map((h: Item) => (
          <div className="row" key={h.id}>
            <span>{when(h.at)}</span>
            <Badge value={h.state} />
            <span>{h.detail}</span>
          </div>
        ))}
      </details>
    </>
  );
}
function Stat({
  label,
  value,
  tone = "blue",
}: {
  label: string;
  value: number;
  tone?: string;
}) {
  return (
    <div className={"stat " + tone}>
      <span>{label}</span>
      <strong>{value.toLocaleString()}</strong>
    </div>
  );
}

function Devices({
  me,
  revision,
  act,
}: {
  me: Item;
  revision: number;
  act: Action;
}) {
  const { data, error } = useData("/devices", revision);
  const [credential, setCredential] = useState("");
  return (
    <>
      <p className="intro">
        Connect Windows and Linux computers. A heartbeat confirms contact; a
        quiet log source is shown separately from an offline computer.
      </p>
      <DataError error={error} />
      {me.role === "admin" && (
        <section>
          <h2>
            <Plus size={19} />
            Enroll a computer
          </h2>
          <form
            className="inline-form"
            onSubmit={(e) => {
              e.preventDefault();
              const f = Object.fromEntries(new FormData(e.currentTarget));
              void act(async () => {
                const r = await api("/devices", "POST", f);
                setCredential(r.token);
              }, "Computer enrolled. Configure its agent with the credential below.");
            }}
          >
            <label>
              Computer name
              <input
                name="name"
                required
                placeholder="Emily’s laptop"
                maxLength={120}
              />
            </label>
            <label>
              Operating system
              <select name="os">
                <option>Windows</option>
                <option>Linux</option>
              </select>
            </label>
            <button className="primary">Create device credential</button>
          </form>
          {credential && (
            <div className="credential">
              <strong>Copy this private credential now</strong>
              <code>{credential}</code>
              <p>
                On that computer, run{" "}
                <code>python agent/knight_agent.py --configure</code>, enter
                your server’s HTTPS URL and paste this credential. It is shown
                once. Never commit it to GitHub.
              </p>
              <button onClick={() => setCredential("")}>
                I saved it — hide credential
              </button>
            </div>
          )}
        </section>
      )}
      <div className="device-grid">
        {data?.map((d: Item) => (
          <section className="device" key={d.id}>
            <div className="section-top">
              <div className="device-icon">
                <Monitor size={25} />
              </div>
              <Badge value={d.retired ? "retired" : d.health} />
            </div>
            <h2>{d.name}</h2>
            <p className="muted">
              {d.os} · {d.id.slice(0, 8)}
            </p>
            <dl>
              <dt>Last heartbeat</dt>
              <dd>{when(d.last_seen)}</dd>
              <dt>Last received event</dt>
              <dd>{when(d.last_event)}</dd>
              <dt>Queued records</dt>
              <dd>{d.backlog.toLocaleString()}</dd>
            </dl>
            {d.detail && <p className="error">{d.detail}</p>}
            <div className="checks">
              {Object.entries(d.checks).map(([name, enabled]) => (
                <div key={name}>
                  <span>{name}</span>
                  <Badge value={enabled ? "on" : "off"} />
                </div>
              ))}
            </div>
            <small>
              Protection status is a device observation; it does not identify
              who changed a setting.
            </small>
            <details>
              <summary>Sources & contact settings</summary>
              {d.sources.map((s: Item) => (
                <p key={s.source}>
                  {s.source}
                  <small>Last event received: {when(s.last_event)}</small>
                </p>
              ))}
              {me.role === "admin" && !d.retired && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const f = new FormData(e.currentTarget);
                    void act(() =>
                      api("/devices/" + d.id, "PATCH", {
                        offline_seconds: Number(f.get("offline_seconds")),
                        silence_seconds: Number(f.get("silence_seconds")),
                        source_silence: JSON.parse(
                          String(f.get("source_silence")),
                        ),
                      }),
                    );
                  }}
                >
                  <label>
                    Offline after (seconds, minimum 90)
                    <input
                      name="offline_seconds"
                      type="number"
                      min={90}
                      max={604800}
                      defaultValue={d.config.offline_seconds}
                    />
                  </label>
                  <label>
                    No-event deadline (seconds; 0 disables)
                    <input
                      name="silence_seconds"
                      type="number"
                      min={0}
                      max={604800}
                      defaultValue={d.config.silence_seconds}
                    />
                  </label>
                  <label>
                    Per-source silence deadlines (JSON)
                    <textarea
                      name="source_silence"
                      defaultValue={JSON.stringify(d.config.source_silence)}
                    />
                  </label>
                  <button>Save deadlines</button>
                </form>
              )}
            </details>
            {me.role === "admin" && !d.retired && (
              <>
                <div className="actions">
                  <button
                    onClick={() =>
                      void act(() =>
                        api("/devices/" + d.id, "PATCH", {
                          enabled: !d.enabled,
                        }),
                      )
                    }
                  >
                    {d.enabled ? "Pause collection" : "Resume collection"}
                  </button>
                  <button
                    onClick={() =>
                      void act(() =>
                        api("/devices/" + d.id, "PATCH", {
                          maintenance: !d.config.maintenance,
                        }),
                      )
                    }
                  >
                    {d.config.maintenance
                      ? "End maintenance"
                      : "Start maintenance"}
                  </button>
                </div>
                <details>
                  <summary>Individual collectors & credentials</summary>
                  <div className="actions">
                    {(d.os === "Windows"
                      ? ["windows", "protection"]
                      : ["journal"]
                    ).map((k) => (
                      <button
                        key={k}
                        onClick={() =>
                          void act(() =>
                            api("/devices/" + d.id, "PATCH", {
                              [k]: !d.config[k],
                            }),
                          )
                        }
                      >
                        {d.config[k] ? "Disable" : "Enable"} {k}
                      </button>
                    ))}
                    <button
                      onClick={() =>
                        void act(async () => {
                          const r = await api(
                            "/devices/" + d.id + "/rotate",
                            "POST",
                            {},
                          );
                          setCredential(r.token);
                        }, "Credential rotated. Update the agent configuration before reconnecting.")
                      }
                    >
                      Replace credential
                    </button>
                    <button
                      className="danger"
                      onClick={() => {
                        if (
                          confirm(
                            "Retire this device and revoke its credential? Existing evidence stays.",
                          )
                        )
                          void act(() =>
                            api("/devices/" + d.id, "PATCH", { retired: true }),
                          );
                      }}
                    >
                      Retire device
                    </button>
                  </div>
                </details>
              </>
            )}
          </section>
        ))}
      </div>
      {data && !data.length && (
        <Empty>
          No devices enrolled. Your administrator can add the first one above.
        </Empty>
      )}
    </>
  );
}

function Filters({
  devices,
  filters,
  setFilters,
  alerts = false,
}: {
  devices: Item[];
  filters: Item;
  setFilters: (x: Item) => void;
  alerts?: boolean;
}) {
  const set = (key: string, value: string) =>
    setFilters({ ...filters, [key]: value });
  return (
    <div className="filters">
      {!alerts && (
        <label className="search">
          <Search size={17} />
          <input
            aria-label="Search events"
            value={filters.q || ""}
            onChange={(e) => set("q", e.target.value)}
            placeholder="Search messages, accounts, actions…"
          />
        </label>
      )}
      <label>
        Device
        <select
          value={filters.device || ""}
          onChange={(e) => set("device", e.target.value)}
        >
          <option value="">All devices</option>
          {devices?.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Severity
        <select
          value={filters.severity || ""}
          onChange={(e) => set("severity", e.target.value)}
        >
          <option value="">All levels</option>
          {["critical", "high", "medium", "low", "info"].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </label>
      {alerts ? (
        <label>
          Status
          <select
            value={filters.status || ""}
            onChange={(e) => set("status", e.target.value)}
          >
            <option value="">All statuses</option>
            <option value="open">Open</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="resolved">Resolved</option>
          </select>
        </label>
      ) : (
        <>
          <label>
            From
            <input
              type="datetime-local"
              value={filters.from || ""}
              onChange={(e) => set("from", e.target.value)}
            />
          </label>
          <label>
            Until
            <input
              type="datetime-local"
              value={filters.until || ""}
              onChange={(e) => set("until", e.target.value)}
            />
          </label>
        </>
      )}
    </div>
  );
}
function query(filters: Item) {
  const p = new URLSearchParams();
  Object.entries(filters).forEach(([k, v]) => {
    if (v)
      p.set(
        k,
        k === "from" || k === "until" ? new Date(v).toISOString() : String(v),
      );
  });
  return p.toString();
}
function Evidence({ e }: { e: Item }) {
  return (
    <details className="event">
      <summary>
        <Badge value={e.severity} />
        <div className="event-title">
          <strong>{e.action.replaceAll("_", " ")}</strong>
          <p>{e.message}</p>
          <small>
            {e.host} · {e.source} · {when(e.ts)}
            {e.origin === "import" ? " · IMPORTED HISTORY" : ""}
          </small>
        </div>
        <ChevronRight size={18} />
      </summary>
      <div className="event-body">
        <div className="facts">
          <div>
            <small>Account</small>
            {e.user === "unknown" ? "Not present in source" : e.user}
          </div>
          <div>
            <small>IP address</small>
            {e.ip === "unknown" ? "Not present in source" : e.ip}
          </div>
          <div>
            <small>Received</small>
            {when(e.received)}
          </div>
          <div>
            <small>Event ID</small>
            {e.id}
          </div>
        </div>
        <p className="full-message">{e.message}</p>
        <details>
          <summary>Original evidence & normalized record</summary>
          <Json value={e} />
        </details>
      </div>
    </details>
  );
}

function Logs({
  me,
  revision,
  act,
}: {
  me: Item;
  revision: number;
  act: Action;
}) {
  const [filters, setFilters] = useState<Item>({}),
    [before, setBefore] = useState<number | null>(null),
    [mode, setMode] = useState("all"),
    [session, setSession] = useState("");
  const { data: devices } = useData("/devices", revision);
  useEffect(() => {
    const navigation = performance.getEntriesByType("navigation")[0] as
      PerformanceNavigationTiming | undefined;
    const key = "nk-session-" + me.username;
    const token =
      tabSessions[key] ||
      (navigation?.type === "reload" && sessionStorage.getItem(key)) ||
      crypto.randomUUID();
    tabSessions[key] = token;
    sessionStorage.setItem(key, token);
    api("/log-sessions", "POST", { token })
      .then(() => setSession(token))
      .catch(() => {});
  }, [me.username]);
  const q = query({
    ...filters,
    before,
    session: mode === "session" ? session : "",
  });
  const { data, error } = useData("/events?" + q, revision);
  const choose = (f: Item) => {
    setFilters(f);
    setBefore(null);
  };
  return (
    <>
      <p className="intro">
        Find the evidence you need without losing the full history. Events are
        shown newest received first; expand a record for its original evidence.
      </p>
      <div className="toolbar">
        <div className="segmented">
          <button
            className={mode === "all" ? "active" : ""}
            onClick={() => {
              setMode("all");
              setBefore(null);
            }}
          >
            All history
          </button>
          <button
            disabled={!session}
            className={mode === "session" ? "active" : ""}
            onClick={() => {
              setMode("session");
              setBefore(null);
            }}
          >
            This tab’s session
          </button>
        </div>
        {mode === "session" && me.role === "admin" && (
          <button
            onClick={() =>
              void act(async () => {
                await api("/log-sessions/" + session + "/reset", "POST", {});
                setBefore(null);
              }, "Session restarted. All records remain in All history.")
            }
          >
            Start session from zero
          </button>
        )}
        {me.role !== "viewer" && (
          <button
            onClick={() =>
              void act(
                async () =>
                  save(
                    "network-knight-events-page.json",
                    await api("/export?" + q),
                  ),
                "Exported one page (up to 200 events), with scope and continuation cursor.",
              )
            }
          >
            <Download size={16} />
            Export page (200 max)
          </button>
        )}
      </div>
      <Filters devices={devices || []} filters={filters} setFilters={choose} />
      <details className="advanced">
        <summary>More filters</summary>
        <div className="filters">
          {["source", "user", "ip"].map((k) => (
            <label key={k}>
              {k}
              <input
                value={filters[k] || ""}
                onChange={(e) => choose({ ...filters, [k]: e.target.value })}
              />
            </label>
          ))}
          <label>
            Origin
            <select
              value={filters.origin || ""}
              onChange={(e) => choose({ ...filters, origin: e.target.value })}
            >
              <option value="">All retained evidence</option>
              <option value="collector">Collected from agents</option>
              <option value="import">Imported history</option>
            </select>
          </label>
          <label>
            Sort by receipt
            <select
              value={filters.order || "newest"}
              onChange={(e) => choose({ ...filters, order: e.target.value })}
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </label>
          <button onClick={() => choose({})}>Reset filters</button>
        </div>
      </details>
      <DataError error={error} />
      <div className="section-top">
        <p className="muted">
          {data?.total?.toLocaleString() || 0} matching records · 50 per page ·
          times in your browser’s timezone
        </p>
        {before && (
          <button onClick={() => setBefore(null)}>Back to newest</button>
        )}
      </div>
      {data?.events.map((e: Item) => (
        <Evidence key={e.id} e={e} />
      ))}
      {data && !data.events.length && (
        <Empty>
          {mode === "session"
            ? "New events will appear here as your agents send them. Older records remain in All history."
            : "No matching events. Check device health or adjust your filters."}
        </Empty>
      )}
      {data?.next && (
        <button className="load-more" onClick={() => setBefore(data.next)}>
          Older events <ChevronRight size={17} />
        </button>
      )}
    </>
  );
}

function Alerts({
  me,
  revision,
  act,
}: {
  me: Item;
  revision: number;
  act: Action;
}) {
  const [filters, setFilters] = useState<Item>({}),
    [before, setBefore] = useState<number | null>(null),
    [selected, setSelected] = useState<number | null>(null);
  const { data: devices } = useData("/devices", revision),
    { data, error } = useData(
      "/alerts?" + query({ ...filters, before }),
      revision,
    );
  return (
    <>
      <p className="intro">
        Review what changed, inspect the linked evidence, then record your
        response. An alert is a reason to investigate, not proof of a
        compromise.
      </p>
      <Filters
        devices={devices || []}
        filters={filters}
        alerts
        setFilters={(f) => {
          setFilters(f);
          setBefore(null);
        }}
      />
      <DataError error={error} />
      <div className="section-top">
        <p>{data?.total || 0} matching alerts</p>
        {before && (
          <button onClick={() => setBefore(null)}>Newest alerts</button>
        )}
      </div>
      {data?.alerts.map((a: Item) => (
        <section className={"alert-card severity-" + a.severity} key={a.id}>
          <div className="section-top">
            <div className="badges">
              <Badge value={a.severity} />
              <Badge value={a.status} />
              <span className="muted">
                #{a.id} · {a.ruleId} v{a.rule_version}
              </span>
            </div>
            <small>{when(a.createdAt)}</small>
          </div>
          <h2>{a.title}</h2>
          <p className="muted">
            {devices?.find((d: Item) => d.id === a.device)?.name || a.device} ·{" "}
            {a.eventIds.length} evidence records ·{" "}
            {a.assignee ? "Assigned to " + a.assignee : "Unassigned"}
          </p>
          <div className="actions">
            <button
              className="primary"
              onClick={() => setSelected(selected === a.id ? null : a.id)}
            >
              <Eye size={17} />
              {selected === a.id ? "Close investigation" : "Inspect evidence"}
            </button>
            {me.role !== "viewer" && (
              <>
                {a.status === "open" && (
                  <button
                    className="ack"
                    onClick={() =>
                      void act(
                        () =>
                          api("/alerts/" + a.id, "PATCH", {
                            status: "acknowledged",
                          }),
                        "Alert acknowledged. The resolution deadline remains active.",
                      )
                    }
                  >
                    <Eye size={17} />
                    Acknowledge
                  </button>
                )}
                {a.status !== "resolved" && (
                  <button
                    className="resolve"
                    onClick={() =>
                      void act(
                        () =>
                          api("/alerts/" + a.id, "PATCH", {
                            status: "resolved",
                          }),
                        "Alert resolved.",
                      )
                    }
                  >
                    <Check size={17} />
                    Resolve
                  </button>
                )}
                {a.status !== "open" && (
                  <button
                    className="reopen"
                    onClick={() =>
                      void act(
                        () =>
                          api("/alerts/" + a.id, "PATCH", { status: "open" }),
                        "Alert reopened. Its original response deadline is retained.",
                      )
                    }
                  >
                    <RotateCcw size={17} />
                    Reopen
                  </button>
                )}
              </>
            )}
          </div>
          {selected === a.id && (
            <AlertDetail id={a.id} me={me} revision={revision} act={act} />
          )}
        </section>
      ))}
      {data && !data.alerts.length && (
        <Empty>
          No alerts match these filters. Detection runs automatically when real
          events arrive.
        </Empty>
      )}
      {data?.next && (
        <button onClick={() => setBefore(data.next)}>Older alerts</button>
      )}
    </>
  );
}
function AlertDetail({
  id,
  me,
  revision,
  act,
}: {
  id: number;
  me: Item;
  revision: number;
  act: Action;
}) {
  const { data: a, error } = useData("/alerts/" + id, revision);
  if (!a) return <DataError error={error} />;
  let explanation: Item | null = null;
  try {
    explanation = a.explanation ? JSON.parse(a.explanation) : null;
  } catch {}
  return (
    <div className="investigation">
      <DataError error={error} />
      <div className="facts">
        <div>
          <small>Acknowledgement deadline</small>
          {when(a.ack_deadline)}
        </div>
        <div>
          <small>Resolution deadline</small>
          {when(a.resolve_deadline)}
        </div>
        <div>
          <small>Analysis</small>
          {a.analysis_state}
          {a.score != null ? " · score " + a.score.toFixed(2) : ""}
        </div>
      </div>
      <div className="ai-panel">
        <p className="eyebrow">AI INVESTIGATION ASSISTANCE</p>
        <h3>
          {explanation
            ? "Evidence-informed guidance"
            : "Local AI, ready to connect"}
        </h3>
        {explanation ? (
          <>
            <p>{explanation.explanation}</p>
            <ul>
              {explanation.suggestions?.map((s: string, i: number) => (
                <li key={i}>{s}</li>
              ))}
            </ul>
            <small>
              Model: {explanation.model} · Evidence:{" "}
              {explanation.evidence_ids?.join(", ")} · {explanation.notice}
            </small>
          </>
        ) : (
          <>
            <p>
              When an administrator configures an installed Ollama model,
              Network Knight automatically prepares explanations and
              investigation suggestions from this alert’s evidence.
              Deterministic detection continues while AI is unavailable.
            </p>
            {a.analysis_error && (
              <p className="error">Retry pending: {a.analysis_error}</p>
            )}
          </>
        )}
      </div>
      {me.role !== "viewer" && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = Object.fromEntries(new FormData(e.currentTarget));
            void act(
              () => api("/alerts/" + id, "PATCH", f),
              "Investigation notes saved.",
            );
          }}
        >
          <div className="inline-form">
            <label>
              Assign to company analyst/admin
              <input
                name="assignee"
                defaultValue={a.assignee}
                placeholder="Exact username"
              />
            </label>
          </div>
          <label>
            Investigation notes
            <textarea
              name="note"
              defaultValue={a.note}
              rows={3}
              maxLength={4000}
              placeholder="What did you check? Was the activity expected?"
            />
          </label>
          <button>Save notes & assignment</button>
        </form>
      )}
      {me.role === "viewer" && <p>{a.note || "No investigation notes yet."}</p>}
      <h3>Linked evidence</h3>
      {a.missing_evidence > 0 && (
        <p className="error">
          {a.missing_evidence} records are no longer retained.
        </p>
      )}
      {a.evidence.map((e: Item) => (
        <Evidence key={e.id} e={e} />
      ))}
      {!a.evidence.length && (
        <p className="muted">
          Device-health alerts use heartbeat history instead of OS log records.
          See Overview → Collection history.
        </p>
      )}
    </div>
  );
}

function Rules({
  me,
  revision,
  act,
}: {
  me: Item;
  revision: number;
  act: Action;
}) {
  const { data, error } = useData("/rules", revision),
    [test, setTest] = useState<any>(null);
  const [draft, setDraft] = useState(
    JSON.stringify(
      {
        name: "Repeated failed sign-ins",
        action: "login_failed",
        count: 5,
        seconds: 60,
        severity: "high",
        enabled: true,
        device: "",
      },
      null,
      2,
    ),
  );
  return (
    <>
      <p className="intro">
        Detections run automatically. Every rule has a company scope, version
        and audit trail. AI candidates stay inactive unless approved or allowed
        by your explicit auto-activation policy.
      </p>
      <DataError error={error} />
      {me.role === "admin" && (
        <section>
          <h2>Create a custom rule</h2>
          <p className="muted">
            A rule matches an action and count within a time window on one
            device. No scripts or arbitrary code are executed.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              void act(
                () =>
                  api("/rules", "POST", {
                    id: f.get("id"),
                    config: JSON.parse(draft),
                  }),
                "Rule version saved and activated.",
              );
            }}
          >
            <label>
              Rule ID
              <input
                name="id"
                required
                placeholder="CUSTOM-001"
                maxLength={80}
              />
            </label>
            <label>
              Rule definition
              <textarea
                className="code-input"
                rows={9}
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
              />
            </label>
            <div className="actions">
              <button
                type="button"
                onClick={() =>
                  void act(
                    async () =>
                      setTest(
                        await api("/rules/test", "POST", {
                          config: JSON.parse(draft),
                        }),
                      ),
                    "Backtest completed.",
                  )
                }
              >
                Test against real history
              </button>
              <button className="primary">Save & activate</button>
            </div>
          </form>
          {test && <Json value={test} />}
        </section>
      )}
      <div className="rule-list">
        {data?.map((r: Item) => (
          <section key={r.id + ":" + r.version}>
            <div className="section-top">
              <span className="eyebrow">
                {r.id} · VERSION {r.version}
              </span>
              <Badge
                value={
                  r.active
                    ? r.config.enabled
                      ? "active"
                      : "disabled"
                    : "inactive"
                }
              />
            </div>
            <h3>{r.config.name}</h3>
            <p>
              {r.config.logic ||
                `${r.config.count} ${r.config.action} events within ${r.config.seconds} seconds on the same device`}
            </p>
            <div className="badges">
              <Badge value={r.config.severity} />
              <span className="muted">
                {r.config.device
                  ? "Scoped device " + r.config.device.slice(0, 8)
                  : "All company devices"}{" "}
                · {r.author}
              </span>
            </div>
            {me.role === "admin" && (
              <div className="actions">
                {r.active ? (
                  <button
                    onClick={() =>
                      void act(() =>
                        api("/rules", "POST", {
                          id: r.id,
                          config: { ...r.config, enabled: !r.config.enabled },
                        }),
                      )
                    }
                  >
                    {r.config.enabled ? "Disable rule" : "Enable rule"}
                  </button>
                ) : (
                  <button
                    onClick={() =>
                      void act(() =>
                        api(
                          "/rules/" +
                            encodeURIComponent(r.id) +
                            "/" +
                            r.version +
                            "/activate",
                          "POST",
                          {},
                        ),
                      )
                    }
                  >
                    Activate / restore this version
                  </button>
                )}
              </div>
            )}
            <details>
              <summary>Validation & version details</summary>
              <p>{r.validation}</p>
              <Json value={r.config} />
            </details>
          </section>
        ))}
      </div>
    </>
  );
}

function Reports({
  me,
  revision,
  act,
}: {
  me: Item;
  revision: number;
  act: Action;
}) {
  const { data: devices } = useData("/devices", revision);
  const [filters, setFilters] = useState<Item>({}),
    [report, setReport] = useState<Item | null>(null);
  return (
    <>
      <p className="intro">
        Create a plain-language report from retained evidence. Every export
        states its scope and limits; imported records remain clearly marked as
        historical evidence.
      </p>
      <Filters
        devices={devices || []}
        filters={filters}
        setFilters={setFilters}
      />
      {me.role === "viewer" ? (
        <Empty>
          Report export and imports require an analyst or administrator account.
        </Empty>
      ) : (
        <section>
          <h2>Security review report</h2>
          <div className="actions">
            <button
              className="primary"
              onClick={() =>
                void act(
                  async () => setReport(await api("/report?" + query(filters))),
                  "Report generated.",
                )
              }
            >
              <FileText size={18} />
              Generate report
            </button>
            {report && (
              <>
                <button
                  onClick={() => save("network-knight-report.json", report)}
                >
                  <Download size={17} />
                  Download report data
                </button>
                <button onClick={() => window.print()}>Print / save PDF</button>
              </>
            )}
          </div>
          {report && (
            <div className="report">
              <h2>Network Knight · Security review</h2>
              <p>{report.narrative}</p>
              <p>Generated: {when(report.generated_at)}</p>
              <div className="stats">
                <Stat label="Selected events" value={report.total} />
                <Stat
                  label="Open company alerts"
                  value={report.alerts.open || 0}
                />
              </div>
              {report.devices.map((d: Item) => (
                <div className="row" key={d.device}>
                  <strong>{d.host}</strong>
                  <span>{d.events} events</span>
                </div>
              ))}
              <h3>Recent collection gaps and recovery</h3>
              {report.health_history.map((h: Item) => (
                <p key={h.id}>
                  {when(h.at)} · {h.state}: {h.detail}
                </p>
              ))}
              <h3>Recent notifications and response deadlines</h3>
              {report.notifications.map((n: Item) => (
                <p key={n.id}>
                  {when(n.at)} · {n.message}
                </p>
              ))}
              <p>{report.note}</p>
              <h3>Selected scope</h3>
              <Json value={report.scope} />
            </div>
          )}
        </section>
      )}
      {me.role === "admin" && (
        <section>
          <h2>Import normalized evidence</h2>
          <p>
            This does not generate live alerts or change device heartbeat
            status. Import up to 200 records per file, exported using schema
            version 1.
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              void act(async () => {
                const file = f.get("file") as File;
                if (file.size > 1000000)
                  throw new Error("Choose a file smaller than 1 MB");
                const result = await api("/import", "POST", {
                  device: f.get("device"),
                  document: JSON.parse(await file.text()),
                });
                setReport(null);
                alert(
                  `${result.accepted} imported; ${result.duplicates} duplicates; ${result.rejected} rejected.\n${JSON.stringify(result.errors)}`,
                );
              }, "Import processed; records are marked as imported history.");
            }}
          >
            <label>
              Assign to enrolled device
              <select name="device" required>
                <option value="">Choose a device</option>
                {devices?.map((d: Item) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Network Knight JSON export
              <input
                name="file"
                type="file"
                accept=".json,application/json"
                required
              />
            </label>
            <button>Validate & import</button>
          </form>
        </section>
      )}
    </>
  );
}

function Administration({
  me,
  revision,
  act,
}: {
  me: Item;
  revision: number;
  act: Action;
}) {
  const { data: policy } = useData("/policy", revision),
    { data: users } = useData("/users", revision),
    { data: models } = useData("/models", revision),
    { data: audit } = useData("/audit", revision);
  const [policyText, setPolicyText] = useState("");
  useEffect(() => {
    if (policy && !policyText) setPolicyText(JSON.stringify(policy, null, 2));
  }, [policy, policyText]);
  return (
    <>
      <p className="intro">
        Company administrators manage access, response policies, AI settings and
        model versions. Every change is recorded.
      </p>
      <div className="columns">
        <section>
          <h2>Add a company user</h2>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = Object.fromEntries(new FormData(e.currentTarget));
              void act(
                () => api("/users", "POST", f),
                "User created. Share their credentials privately.",
              );
            }}
          >
            <label>
              Username
              <input name="username" required autoComplete="off" />
            </label>
            <label>
              Initial password
              <input
                name="password"
                type="password"
                minLength={12}
                required
                autoComplete="new-password"
              />
            </label>
            <label>
              Role
              <select name="role">
                <option value="viewer">Viewer — read evidence</option>
                <option value="analyst">Analyst — investigate & export</option>
                <option value="admin">Admin — configure & manage</option>
              </select>
            </label>
            <button className="primary">Create user</button>
          </form>
          <h3>Company users</h3>
          {users?.map((u: Item) => (
            <div className="row" key={u.id}>
              <div>
                <strong>{u.username}</strong>
                <small>
                  {u.role} · {u.active ? "Active" : "Disabled"}
                </small>
              </div>
              {u.username !== me.username && (
                <button
                  onClick={() =>
                    void act(() =>
                      api("/users/" + u.id, "PATCH", { active: !u.active }),
                    )
                  }
                >
                  {u.active ? "Disable" : "Enable"}
                </button>
              )}
            </div>
          ))}
        </section>
        {me.owner && (
          <section>
            <h2>Create a separate company</h2>
            <p>
              Each company has its own devices, logs, users, rules and models.
              Sign in with its new administrator account to manage it.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const f = Object.fromEntries(new FormData(e.currentTarget));
                void act(
                  () => api("/companies", "POST", f),
                  "Separate company created. Sign in with its new administrator account.",
                );
              }}
            >
              <label>
                Company name
                <input name="name" required />
              </label>
              <label>
                Company admin username
                <input name="username" required autoComplete="off" />
              </label>
              <label>
                Admin password
                <input
                  name="password"
                  type="password"
                  minLength={12}
                  required
                  autoComplete="new-password"
                />
              </label>
              <button>Create company</button>
            </form>
          </section>
        )}
      </div>
      <section>
        <h2>Response deadlines, retention & local AI</h2>
        <p>
          Defaults include an escalation when 20 high alerts each remain
          unacknowledged for 120 minutes. Acknowledgement and resolution have
          separate timers. Email delivery additionally requires server SMTP
          settings.
        </p>
        <p>
          For automatic AI explanations and rule proposals, enter the exact
          installed local Ollama model name in <code>ai_model</code>. Leave it
          empty to keep AI unconfigured. Logs stay on this server. Automatic
          rule activation is off by default.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void act(
              () => api("/policy", "PUT", JSON.parse(policyText)),
              "Company policy saved.",
            );
          }}
        >
          <label>
            Company policy
            <textarea
              className="code-input"
              rows={16}
              value={policyText}
              onChange={(e) => setPolicyText(e.target.value)}
            />
          </label>
          <button className="primary">Save company policy</button>
        </form>
      </section>
      <section>
        <h2>Train an anomaly baseline from your real data</h2>
        <p>
          Select reviewed normal activity with at least 80 active minutes. The
          model learns typical event counts, failed sign-ins, distinct accounts
          and high-severity volume. Training and calibration are split by time.
          This statistical baseline is not a pretrained threat classifier.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            void act(
              () =>
                api("/models/train", "POST", {
                  from: new Date(String(f.get("from"))).toISOString(),
                  until: new Date(String(f.get("until"))).toISOString(),
                  confirmed_normal: f.get("normal") === "on",
                }),
              "Model trained. Review its metrics and activate when ready.",
            );
          }}
        >
          <div className="inline-form">
            <label>
              Normal activity from
              <input name="from" type="datetime-local" required />
            </label>
            <label>
              Until
              <input name="until" type="datetime-local" required />
            </label>
          </div>
          <label className="checkbox">
            <input name="normal" type="checkbox" required />I reviewed this
            period as normal activity for training.
          </label>
          <button>Train candidate model</button>
        </form>
        {models?.map((m: Item) => (
          <details className="model" key={m.id}>
            <summary>
              {m.active ? "Active model" : "Candidate / previous model"} ·{" "}
              {when(m.created)}
            </summary>
            <Json value={m} />
            <button
              onClick={() =>
                void act(() => api("/models/" + m.id + "/activate", "POST", {}))
              }
            >
              Activate / restore model
            </button>
          </details>
        ))}
      </section>
      <details className="panel">
        <summary>Administrator audit trail — latest 100 actions</summary>
        {audit?.map((a: Item) => (
          <div className="audit" key={a.id}>
            <strong>
              {a.action} · {a.actor}
            </strong>
            <small>{when(a.at)}</small>
            <pre>{a.detail}</pre>
          </div>
        ))}
      </details>
    </>
  );
}
