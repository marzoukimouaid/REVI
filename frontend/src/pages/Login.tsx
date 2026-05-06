import { useEffect } from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { useAuth } from "../hooks/useAuth";
import { useAuthStore } from "../store/auth.store";

export default function Login() {
  const [params] = useSearchParams();
  const { loginWithCode } = useAuth();
  const accessToken = useAuthStore((state) => state.accessToken);

  useEffect(() => {
    const code = params.get("code");
    if (code) {
      const state = params.get("state");
      loginWithCode(code, state ?? undefined);
    }
  }, [params, loginWithCode]);

  const handleLogin = () => {
    const clientId = import.meta.env.VITE_GITHUB_CLIENT_ID as string | undefined;
    const frontendUrl = (import.meta.env.VITE_FRONTEND_URL as string | undefined) ?? window.location.origin;
    const scope = encodeURIComponent("read:user repo admin:repo_hook");

    if (clientId) {
      const redirectUri = `${frontendUrl.replace(/\/$/, "")}/login`;
      const state = Math.random().toString(36).slice(2);
      try {
        sessionStorage.setItem("oauth_state", state);
      } catch (_) {}
      const url = `https://github.com/login/oauth/authorize?client_id=${clientId}&redirect_uri=${encodeURIComponent(
        redirectUri
      )}&scope=${scope}&state=${encodeURIComponent(state)}`;
      window.location.href = url;
      return;
    }

    const baseUrl = (import.meta.env.VITE_API_URL as string | undefined) ?? "";
    window.location.href = `${baseUrl}/auth/github/authorize`;
  };

  if (accessToken) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-6">
      <Card className="max-w-lg p-8">
        <p className="text-xs uppercase text-text-dim">REVI Platform</p>
        <h1 className="mt-3 font-display text-3xl">
          Pull Request intelligence, on autopilot.
        </h1>
        <p className="mt-4 text-sm text-text-muted">
          Connect GitHub, let the agents review every PR, and ship with confidence.
        </p>
        <div className="mt-6 flex items-center gap-3">
          <Button size="lg" onClick={handleLogin}>
            Continue with GitHub
          </Button>
        </div>
      </Card>
    </div>
  );
}
