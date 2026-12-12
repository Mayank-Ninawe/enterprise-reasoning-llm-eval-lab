import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { LockKeyhole, ShieldCheck } from "lucide-react";
import { useAuth } from "../auth/useAuth";
import { DATA_MODE } from "../services/api/client";
import "./auth.css";

export function LoginPage() {
  const { user, loading, authError, signIn } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState("");

  const redirectState = location.state as { from?: string } | null;
  const destination =
    redirectState?.from && redirectState.from.startsWith("/") &&
    redirectState.from !== "/login"
      ? redirectState.from
      : "/";

  if (DATA_MODE !== "api") return <Navigate to="/" replace />;
  if (loading) {
    return <div className="rt-auth-loading" role="status">Checking your session...</div>;
  }
  if (user) return <Navigate to={destination} replace />;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError("");

    if (!email.trim() || !password) {
      setFormError("Email aur password dono enter karo.");
      return;
    }

    setSubmitting(true);
    try {
      await signIn(email, password);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "Sign-in failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="rt-auth-page">
      <section className="rt-auth-card" aria-labelledby="rt-login-title">
        <div className="rt-auth-brand">
          <span className="rt-auth-brand-mark"><ShieldCheck size={23} /></span>
          <span>RuleTrace</span>
        </div>

        <div className="rt-auth-heading">
          <span className="rt-auth-kicker">SECURE WORKSPACE</span>
          <h1 id="rt-login-title">Welcome back</h1>
          <p>Sign in with your provisioned workspace account.</p>
        </div>

        <form className="rt-auth-form" onSubmit={handleSubmit}>
          <label htmlFor="rt-login-email">Email address</label>
          <input
            id="rt-login-email"
            type="email"
            autoComplete="username"
            placeholder="you@company.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />

          <label htmlFor="rt-login-password">Password</label>
          <input
            id="rt-login-password"
            type="password"
            autoComplete="current-password"
            placeholder="Enter your password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />

          {(formError || authError) && (
            <div className="rt-auth-error" role="alert">
              {formError || authError}
            </div>
          )}

          <button className="rt-auth-submit" type="submit" disabled={submitting}>
            <LockKeyhole size={16} />
            {submitting ? "Signing in..." : "Sign in securely"}
          </button>
        </form>

        <div className="rt-auth-footnote">
          <ShieldCheck size={15} />
          Access is limited to accounts provisioned by your workspace administrator.
        </div>
      </section>
      <p className="rt-auth-page-footer">RuleTrace · Evidence-grounded policy reasoning</p>
    </main>
  );
}
