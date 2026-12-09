import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/router";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { ErrorBox, Eyebrow, Field, Spinner, cardCls, inputCls, primaryBtnCls } from "../components/ui";

export default function ResetPage() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);
  const token = router.isReady ? String(router.query.token || "") : "";

  async function submit(e) {
    e.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError("The two passwords don't match.");
      return;
    }
    setLoading(true);
    try {
      await api("/api/auth/reset-password", { method: "POST", body: { token, password } });
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <Layout width="max-w-md">
      <div className="flex min-h-[60vh] flex-col justify-center">
        <header className="mb-8 text-center animate-fade-in">
          <Eyebrow>account</Eyebrow>
          <h1 className="headline font-serif text-5xl leading-[1] tracking-tightest">
            Choose a <span className="italic text-accent-deep dark:text-accent-soft">new password</span>
          </h1>
        </header>
        <div className={cardCls + " p-6 sm:p-8"}>
          {done ? (
            <div role="status" className="text-center text-sm text-ink-700/80 dark:text-cream-100/70">
              <p>Password updated. All other devices were signed out.</p>
              <Link href="/login" className="mt-5 inline-flex rounded-2xl bg-ink-900 dark:bg-cream-50 text-cream-50 dark:text-ink-900 px-5 py-2.5 text-sm font-medium">Sign in</Link>
            </div>
          ) : !router.isReady ? null : !token ? (
            <ErrorBox>This reset link is incomplete. Request a new one.</ErrorBox>
          ) : (
            <form onSubmit={submit} className="space-y-5">
              {error && <ErrorBox>{error}</ErrorBox>}
              <Field label="New password" hint="At least 8 characters.">
                <input type="password" required minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} className={inputCls} />
              </Field>
              <Field label="Repeat password">
                <input type="password" required minLength={8} autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} className={inputCls} />
              </Field>
              <button type="submit" disabled={loading || !password} className={primaryBtnCls}>
                {loading ? <Spinner size={16} /> : "Update password"}
              </button>
            </form>
          )}
        </div>
        {!done && (
          <p className="mt-8 text-center text-xs text-ink-700/50 dark:text-cream-100/40">
            <Link href="/forgot" className="underline underline-offset-4 hover:text-ink-900 dark:hover:text-cream-50">Request a new link</Link>
          </p>
        )}
      </div>
    </Layout>
  );
}
