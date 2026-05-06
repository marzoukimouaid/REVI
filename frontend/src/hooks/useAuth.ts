import { useNavigate } from "react-router-dom";
import { authApi } from "../api/auth.api";
import { usersApi } from "../api/users.api";
import { useAuthStore } from "../store/auth.store";

export function useAuth() {
  const navigate = useNavigate();
  const setTokens = useAuthStore((state) => state.setTokens);
  const setUser = useAuthStore((state) => state.setUser);

  return {
    loginWithCode: async (code: string, state?: string) => {
      try {
        if (state) {
          const saved = (() => {
            try {
              return sessionStorage.getItem("oauth_state") ?? undefined;
            } catch (_) {
              return undefined;
            }
          })();
          // remove stored state regardless
          try {
            sessionStorage.removeItem("oauth_state");
          } catch (_) {}

          if (!saved || saved !== state) {
            throw new Error("OAuth state mismatch");
          }
        }

        const payload = await authApi.exchangeGithubCode(code);
        if (payload.access_token && payload.refresh_token) {
          setTokens(payload.access_token, payload.refresh_token);
        }
        const currentUser = await usersApi.current();
        setUser(currentUser.user);
        navigate("/dashboard", { replace: true });
      } catch (err) {
        // on error, navigate back to login
        navigate("/login", { replace: true });
      }
    }
  };
}
