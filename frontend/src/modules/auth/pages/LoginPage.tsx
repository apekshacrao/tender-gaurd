// Owner: Shared | Module: Auth
import React, { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { apiClient } from "../../../shared/api/client";
import { useAuth } from "../../../shared/auth/AuthContext";
import { Button } from "../../../shared/components/ui/button";

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = (location.state as { from?: string } | null)?.from || "/";

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"procurement_officer" | "analyst">("procurement_officer");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      if (mode === "register") {
        await apiClient.post("/auth/register", {
          email: email.trim(),
          full_name: fullName.trim(),
          password,
          role,
        });
      }
      await login(email.trim(), password);
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-md space-y-6 py-8">
      <header className="border-b-2 border-ink pb-4">
        <h1 className="font-serif text-3xl font-medium text-ink">
          {mode === "login" ? "Officer sign in" : "Register officer account"}
        </h1>
        <p className="mt-2 text-sm text-slate">
          {mode === "login"
            ? "Authenticate with your TenderGuard credentials to perform tender, investigation, and contract actions."
            : "Create a standard procurement officer or analyst account."}
        </p>
      </header>

      <form onSubmit={handleSubmit} className="border border-line bg-panel p-6 space-y-4">
        {error && (
          <div role="alert" className="border border-alert bg-paper p-3 text-sm text-alert">
            {error}
          </div>
        )}

        {mode === "register" && (
          <label className="block text-sm text-ink">
            Full name
            <input
              required
              minLength={2}
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Ananya Sharma"
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            />
          </label>
        )}

        <label className="block text-sm text-ink">
          Official email
          <input
            required
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="officer@department.gov.in"
            className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
          />
        </label>

        <label className="block text-sm text-ink">
          Password
          <input
            required
            type="password"
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Minimum 8 characters"
            className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
          />
        </label>

        {mode === "register" && (
          <label className="block text-sm text-ink">
            Role
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as "procurement_officer" | "analyst")}
              className="mt-1 w-full border border-ink bg-paper px-3 py-2 text-sm text-ink tg-focus-ring"
            >
              <option value="procurement_officer">Procurement officer</option>
              <option value="analyst">Analyst</option>
            </select>
          </label>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <Button type="submit" variant="primary" loading={submitting}>
            {mode === "login" ? "Sign in" : "Create account"}
          </Button>
          <Button
            type="button"
            variant="secondary"
            onClick={() => {
              setMode((m) => (m === "login" ? "register" : "login"));
              setError(null);
            }}
          >
            {mode === "login" ? "Register account" : "Back to sign in"}
          </Button>
        </div>
      </form>
    </div>
  );
};
