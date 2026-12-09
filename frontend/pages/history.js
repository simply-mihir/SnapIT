import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/router";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { ErrorBox, Eyebrow, Spinner, cardCls, smallBtnCls } from "../components/ui";

const PAGE = 50;

function fmtDate(iso) {
  return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export default function HistoryPage() {
  const router = useRouter();
  const { token, user, ready, signOut } = useAuth();
  const [links, setLinks] = useState(null);
  const [error, setError] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [query, setQuery] = useState("");
  const [total, setTotal] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);

  // Accounts are optional, but this page needs one.
  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await api(`/api/me/links?limit=${PAGE}&offset=0`, { token });
      setLinks(data.items);
      setTotal(data.total);
    } catch (err) {
      if (err.status === 401) router.replace("/login");
      else setError(err.message);
    }
  }, [token, router]);

  useEffect(() => {
    if (token) load();
  }, [token, load]);

  const [notice, setNotice] = useState(null);
  useEffect(() => {
    try {
      const n = window.sessionStorage.getItem("snapit_notice");
      if (n) {
        setNotice(n);
        window.sessionStorage.removeItem("snapit_notice");
      }
    } catch {}
  }, []);

  async function loadMore() {
    setLoadingMore(true);
    try {
      const data = await api(`/api/me/links?limit=${PAGE}&offset=${links.length}`, { token });
      setLinks((ls) => [...ls, ...data.items]);
      setTotal(data.total);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingMore(false);
    }
  }

  async function toggle(link) {
    setBusyId(link.short_id);
    setError(null);
    try {
      const updated = await api(`/api/links/${encodeURIComponent(link.short_id)}`, {
        method: "PATCH",
        token,
        body: { is_active: !link.is_active },
      });
      setLinks((ls) => ls.map((l) => (l.short_id === link.short_id ? { ...l, ...updated } : l)));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  }

  async function remove(link) {
    if (!window.confirm(`Delete ${link.short_url.replace(/^https?:\/\//, "")} permanently? Anyone using it will get a "not found" page.`)) return;
    setBusyId(link.short_id);
    setError(null);
    try {
      await api(`/api/links/${encodeURIComponent(link.short_id)}`, { method: "DELETE", token });
      setLinks((ls) => ls.filter((l) => l.short_id !== link.short_id));
      setTotal((t) => Math.max(0, t - 1));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  }

  async function signOutEverywhere() {
    if (!window.confirm("Sign out on every device? You will need to sign in again.")) return;
    try {
      await api("/api/auth/logout-all", { method: "POST", token });
    } catch {}
    signOut();
    router.replace("/login");
  }

  const q = query.trim().toLowerCase();
  const shown = links ? links.filter((l) => !q || l.short_url.toLowerCase().includes(q) || l.original_url.toLowerCase().includes(q)) : [];

  return (
    <Layout width="max-w-3xl">
      <header className="mb-8 text-center animate-fade-in">
        <Eyebrow>your links</Eyebrow>
        <h1 className="headline font-serif text-5xl sm:text-6xl leading-[1] tracking-tightest">
          Link <span className="italic text-accent-deep dark:text-accent-soft">history</span>
        </h1>
        <p className="mt-4 text-sm text-ink-700/80 dark:text-cream-100/60 max-w-md mx-auto">
          Links you create while signed in show up here. Pause one and anyone
          opening it is turned away, resume it whenever you like.
        </p>
      </header>

      {notice && (
        <p role="status" className="mb-5 rounded-2xl border border-accent/30 bg-accent/10 px-4 py-3 text-center text-sm text-ink-900 dark:text-cream-50">
          {notice}
        </p>
      )}

      {error && (
        <div className="mb-5">
          <ErrorBox>{error}</ErrorBox>
        </div>
      )}

      {links === null && !error && (
        <div className="flex justify-center py-16 text-ink-700/60 dark:text-cream-100/50">
          <Spinner size={22} />
        </div>
      )}

      {links && links.length === 0 && (
        <div className={cardCls + " p-8 text-center"}>
          <p className="text-sm text-ink-700/80 dark:text-cream-100/60">
            No links yet. Shorten one while signed in and it will appear here.
          </p>
          <Link
            href="/"
            className="mt-5 inline-flex rounded-2xl bg-ink-900 dark:bg-cream-50 text-cream-50 dark:text-ink-900 px-5 py-2.5 text-sm font-medium transition-all hover:shadow-glow"
          >
            Shorten a link
          </Link>
        </div>
      )}

      {links && links.length > 0 && (
        <>
          {links.length > 4 && (
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search your links"
              aria-label="Search your links"
              className="mb-4 w-full rounded-2xl border border-ink-900/10 dark:border-cream-100/10 bg-cream-50/60 dark:bg-ink-800/40 px-4 py-2.5 text-sm text-ink-900 dark:text-cream-50 placeholder:text-ink-700/40 dark:placeholder:text-cream-100/30 focus:outline-none focus:border-accent/50"
            />
          )}
          <ul className="space-y-3">
            {shown.map((link) => (
              <LinkRow
                key={link.short_id}
                link={link}
                busy={busyId === link.short_id}
                onToggle={() => toggle(link)}
                onDelete={() => remove(link)}
              />
            ))}
          </ul>
          {shown.length === 0 && (
            <p className="py-8 text-center text-sm text-ink-700/60 dark:text-cream-100/50">No links match your search.</p>
          )}
          {links.length < total && (
            <div className="mt-5 flex justify-center">
              <button onClick={loadMore} disabled={loadingMore} className={smallBtnCls}>
                {loadingMore ? <Spinner size={14} /> : `Load more (${total - links.length} left)`}
              </button>
            </div>
          )}
          <p className="mt-8 text-center text-xs text-ink-700/50 dark:text-cream-100/40">
            <button onClick={signOutEverywhere} className="underline underline-offset-4 hover:text-ink-900 dark:hover:text-cream-50">
              Sign out on all devices
            </button>
          </p>
        </>
      )}
    </Layout>
  );
}

function LinkRow({ link, busy, onToggle, onDelete }) {
  const [copied, setCopied] = useState(false);
  const dimmed = !link.is_active || link.is_expired || link.is_blocked;

  async function copy() {
    try {
      await navigator.clipboard.writeText(link.short_url);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {}
  }

  return (
    <li className={cardCls + " p-4 sm:p-5"}>
      <div className="flex flex-wrap items-center gap-3">
        <div className={"min-w-0 basis-full sm:basis-0 sm:flex-1 " + (dimmed ? "opacity-60" : "")}>
          <div className="flex items-center gap-2.5">
            <a
              href={link.short_url}
              target="_blank"
              rel="noreferrer"
              className="truncate font-mono text-sm sm:text-base text-ink-900 dark:text-cream-50 hover:text-accent-deep dark:hover:text-accent-soft transition-colors"
            >
              {link.short_url.replace(/^https?:\/\//, "")}
            </a>
            <StatusChip link={link} />
          </div>
          <p className="mt-1 truncate text-xs text-ink-700/60 dark:text-cream-100/50" title={link.original_url}>
            {link.original_url}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button onClick={copy} className={smallBtnCls}>
            {copied ? "Copied" : "Copy"}
          </button>
          <button
            onClick={onToggle}
            disabled={busy || link.is_blocked}
            aria-label={link.is_active ? "Pause link" : "Resume link"}
            className={smallBtnCls + " min-w-[84px] justify-center"}
          >
            {busy ? <Spinner size={14} /> : link.is_active ? "Pause" : "Resume"}
          </button>
          <button onClick={onDelete} disabled={busy} aria-label="Delete link" className={smallBtnCls + " hover:!text-red-600 dark:hover:!text-red-300"}>
            Delete
          </button>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-ink-700/60 dark:text-cream-100/50">
        <Meta label="Created">{fmtDate(link.created_at)}</Meta>
        <Meta label="Clicks">{link.click_count}</Meta>
        {link.expires_at && <Meta label="Expires">{fmtDate(link.expires_at)}</Meta>}
      </div>
    </li>
  );
}

function StatusChip({ link }) {
  let label = "Active";
  let cls = "border-accent/40 text-accent-deep dark:text-accent-soft bg-accent/10";
  let dot = "bg-accent";
  if (link.is_blocked) {
    label = "Removed";
    cls = "border-red-500/30 text-red-700 dark:text-red-300 bg-red-500/5";
    dot = "bg-red-500";
  } else if (link.is_expired) {
    label = "Expired";
    cls = "border-red-500/30 text-red-700 dark:text-red-300 bg-red-500/5";
    dot = "bg-red-500";
  } else if (!link.is_active) {
    label = "Paused";
    cls = "border-ink-900/20 dark:border-cream-100/20 text-ink-700 dark:text-cream-100/70 bg-ink-900/5 dark:bg-cream-100/5";
    dot = "bg-ink-500 dark:bg-cream-300";
  }
  return (
    <span className={`shrink-0 inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-widest ${cls}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {label}
    </span>
  );
}

function Meta({ label, children }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="text-[10px] uppercase tracking-widest text-ink-700/40 dark:text-cream-100/30">{label}</span>
      <span className="text-ink-900/80 dark:text-cream-100/80 font-mono">{children}</span>
    </span>
  );
}
