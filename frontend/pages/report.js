import { useEffect, useState } from "react";
import { useRouter } from "next/router";
import Layout from "../components/Layout";
import { api } from "../lib/api";
import { ErrorBox, Eyebrow, Field, Spinner, cardCls, inputCls, primaryBtnCls } from "../components/ui";

const REASONS = [
  ["phishing", "Phishing or scam"],
  ["malware", "Malware or harmful download"],
  ["spam", "Spam"],
  ["illegal", "Illegal content"],
  ["other", "Something else"],
];

export default function ReportPage() {
  const router = useRouter();
  const [link, setLink] = useState("");
  const [reason, setReason] = useState("phishing");
  const [details, setDetails] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);

  // /report?id=abc123 prefills the field.
  useEffect(() => {
    if (router.isReady && router.query.id) setLink(String(router.query.id));
  }, [router.isReady, router.query.id]);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    // Accept either a full short URL or just the ID.
    const shortId = link.trim().replace(/[?#].*$/, "").replace(/\/+$/, "").split("/").pop();
    try {
      await api("/api/report", { method: "POST", body: { short_id: shortId, reason, details: details.trim() || undefined } });
      setDone(true);
    } catch (err) {
      setError(err.status === 404 ? "We couldn't find that short link. Check the address and try again." : err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <Layout>
      <header className="mb-8 text-center animate-fade-in">
        <Eyebrow>trust &amp; safety</Eyebrow>
        <h1 className="headline font-serif text-5xl leading-[1] tracking-tightest">
          Report a <span className="italic text-accent-deep dark:text-accent-soft">link</span>
        </h1>
        <p className="mt-4 text-sm text-ink-700/80 dark:text-cream-100/60 max-w-md mx-auto">
          Seen a SnapIT link that looks harmful? Tell us. Links that several people report are switched off automatically.
        </p>
      </header>

      <div className={cardCls + " p-6 sm:p-8"}>
        {done ? (
          <p role="status" className="text-center text-sm text-ink-700/80 dark:text-cream-100/70">
            Thanks. Your report was received.
          </p>
        ) : (
          <form onSubmit={submit} className="space-y-5">
            {error && <ErrorBox>{error}</ErrorBox>}
            <Field label="Short link" hint="URL or just the ID">
              <input className={inputCls} required value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://.../abc123" />
            </Field>
            <Field label="Reason">
              <select className={inputCls} value={reason} onChange={(e) => setReason(e.target.value)}>
                {REASONS.map(([v, l]) => (
                  <option key={v} value={v}>{l}</option>
                ))}
              </select>
            </Field>
            <Field label="Details" hint="Optional">
              <textarea className={inputCls} rows={3} maxLength={500} value={details} onChange={(e) => setDetails(e.target.value)} />
            </Field>
            <button type="submit" disabled={loading} className={primaryBtnCls}>
              {loading ? <Spinner size={16} /> : "Send report"}
            </button>
          </form>
        )}
      </div>
    </Layout>
  );
}
