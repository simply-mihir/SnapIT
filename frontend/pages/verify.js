import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/router";
import Layout from "../components/Layout";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";
import { ErrorBox, Eyebrow, Field, Spinner, cardCls, inputCls, primaryBtnCls } from "../components/ui";

export default function VerifyPage() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const [state, setState] = useState("working"); // working | ok | error
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!router.isReady) return;
    const token = String(router.query.token || "");
    if (!token) {
      setState("error");
      setMessage("This confirmation link is incomplete.");
      return;
    }
    api("/api/auth/verify-email", { method: "POST", body: { token } })
      .then((u) => {
        setState("ok");
        setMessage(u.email);
        refreshUser();
      })
      .catch((err) => {
        setState("error");
        setMessage(err.message);
      });
  }, [router.isReady, router.query.token, refreshUser]);

  return (
    <Layout width="max-w-md">
      <div className="flex min-h-[60vh] flex-col justify-center">
        <div className={cardCls + " p-8 text-center"}>
          {state === "working" && <div className="flex justify-center"><Spinner size={22} /></div>}
          {state === "ok" && (
            <div role="status">
              <h1 className="font-serif text-3xl">Email confirmed</h1>
              <p className="mt-3 text-sm text-ink-700/80 dark:text-cream-100/70">{message} is now on your account. You can use it to reset your password.</p>
              <Link href="/history" className="mt-6 inline-flex rounded-2xl bg-ink-900 dark:bg-cream-50 text-cream-50 dark:text-ink-900 px-5 py-2.5 text-sm font-medium">Go to your links</Link>
            </div>
          )}
          {state === "error" && (
            <div>
              <ErrorBox>{message}</ErrorBox>
              <Link href="/account" className="mt-6 inline-block text-sm underline underline-offset-4">Back to account</Link>
            </div>
          )}
        </div>
      </div>
    </Layout>
  );
}
