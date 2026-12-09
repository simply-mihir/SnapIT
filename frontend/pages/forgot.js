import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/router";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { ErrorBox, Eyebrow, Field, Spinner, cardCls, inputCls, primaryBtnCls } from "../components/ui";

export default function ForgotPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const r = await api("/api/auth/forgot-password", { method: "POST", body: { email: email.trim() } });
      setDone(r.status);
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
            Reset your <span className="italic text-accent-deep dark:text-accent-soft">password</span>
          </h1>
          <p className="mt-4 text-sm text-ink-700/80 dark:text-cream-100/60 max-w-sm mx-auto">
            Enter the email on your account and we will send a link to choose a new password. This only works if you confirmed an email address earlier.
          </p>
        </header>
        <div className={cardCls + " p-6 sm:p-8"}>
          {done ? (
            <p role="status" className="text-center text-sm text-ink-700/80 dark:text-cream-100/70">{done}</p>
          ) : (
            <form onSubmit={submit} className="space-y-5">
              {error && <ErrorBox>{error}</ErrorBox>}
              <Field label="Email">
                <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" className={inputCls} />
              </Field>
              <button type="submit" disabled={loading || !email} className={primaryBtnCls}>
                {loading ? <Spinner size={16} /> : "Send reset link"}
              </button>
            </form>
          )}
        </div>
        <p className="mt-8 text-center text-xs text-ink-700/50 dark:text-cream-100/40">
          <Link href="/login" className="underline underline-offset-4 hover:text-ink-900 dark:hover:text-cream-50">Back to sign in</Link>
        </p>
      </div>
    </Layout>
  );
}
