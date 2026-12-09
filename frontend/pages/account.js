import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/router";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { ErrorBox, Eyebrow, Field, Spinner, cardCls, inputCls, primaryBtnCls } from "../components/ui";

export default function AccountPage() {
  const router = useRouter();
  const { token, user, ready } = useAuth();
  const [emailEnabled, setEmailEnabled] = useState(false);
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [sentTo, setSentTo] = useState(null);

  useEffect(() => {
    if (ready && !user) router.replace("/login");
  }, [ready, user, router]);

  useEffect(() => {
    api("/api/auth/config").then((c) => setEmailEnabled(!!c.email_enabled)).catch(() => {});
  }, []);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await api("/api/auth/email", { method: "POST", token, body: { email: email.trim() } });
      setSentTo(email.trim());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  if (!user) return <Layout />;

  return (
    <Layout width="max-w-md">
      <header className="mb-8 text-center animate-fade-in">
        <Eyebrow>your account</Eyebrow>
        <h1 className="headline font-serif text-5xl leading-[1] tracking-tightest">
          Account <span className="italic text-accent-deep dark:text-accent-soft">settings</span>
        </h1>
        <p className="mt-4 text-sm text-ink-700/80 dark:text-cream-100/60">Signed in as {user.display_name || user.username || user.email}</p>
      </header>

      <div className={cardCls + " p-6 sm:p-8"}>
        <h2 className="text-xs font-medium uppercase tracking-[0.14em] text-ink-900/70 dark:text-cream-100/70">Email</h2>
        {user.email ? (
          <p className="mt-3 text-sm text-ink-700/80 dark:text-cream-100/70">
            <span className="font-mono">{user.email}</span> is confirmed. You can use it to reset your password.
          </p>
        ) : !emailEnabled ? (
          <p className="mt-3 text-sm text-ink-700/70 dark:text-cream-100/60">Email features are not enabled on this server.</p>
        ) : sentTo ? (
          <p role="status" className="mt-3 text-sm text-ink-700/80 dark:text-cream-100/70">
            We sent a confirmation link to {sentTo}. It stays valid for 24 hours; check your spam folder if it doesn't arrive.
          </p>
        ) : (
          <form onSubmit={submit} className="mt-4 space-y-5">
            <p className="text-sm text-ink-700/70 dark:text-cream-100/60">
              Add and confirm an email address so you can reset your password if you forget it.
            </p>
            {error && <ErrorBox>{error}</ErrorBox>}
            <Field label="Email address">
              <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" className={inputCls} />
            </Field>
            <button type="submit" disabled={loading || !email} className={primaryBtnCls}>
              {loading ? <Spinner size={16} /> : "Send confirmation link"}
            </button>
          </form>
        )}
      </div>
    </Layout>
  );
}
