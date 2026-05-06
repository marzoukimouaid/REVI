import { create } from "zustand";
import { authApi, type LoginResponse } from "../api/auth.api";
import { registerAuthHandlers, setAuthToken } from "../api/client";

interface AuthUser {
  username: string;
  email?: string;
}

interface AuthState {
  accessToken?: string;
  refreshTokenValue?: string;
  user?: AuthUser;
  setTokens: (accessToken: string, refreshToken: string) => void;
  setUser: (user: AuthUser) => void;
  clearAuth: () => void;
  refreshAccessToken: () => Promise<string | null>;
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: undefined,
  refreshTokenValue: undefined,
  user: undefined,
  setTokens: (accessToken, refreshToken) => {
    setAuthToken(accessToken);
    set({ accessToken, refreshTokenValue: refreshToken });
  },
  setUser: (user) => set({ user }),
  clearAuth: () => {
    setAuthToken(undefined);
    set({ accessToken: undefined, refreshTokenValue: undefined, user: undefined });
  },
  refreshAccessToken: async () => {
    try {
      const currentRefresh = useAuthStore.getState().refreshTokenValue;
      const response = await authApi.refresh(currentRefresh);
      setAuthToken(response.access_token);
      set({ accessToken: response.access_token });
      return response.access_token;
    } catch {
      setAuthToken(undefined);
      set({ accessToken: undefined, refreshTokenValue: undefined, user: undefined });
      return null;
    }
  }
}));

registerAuthHandlers({
  refresh: async () => useAuthStore.getState().refreshAccessToken(),
  clear: () => useAuthStore.getState().clearAuth()
});
