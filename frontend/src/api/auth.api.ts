import client from "./client";

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  github_user_id: string;
  username: string;
  is_new_user: boolean;
}

export const authApi = {
  async exchangeGithubCode(code: string) {
    const response = await client.post<LoginResponse>("/auth/github/callback", { code });
    return response.data;
  },
  async refresh(refreshToken?: string) {
    const response = await client.post<{ access_token: string }>("/auth/refresh", {}, {
      headers: {
        "x-skip-auth": "1",
        ...(refreshToken ? { Authorization: `Bearer ${refreshToken}` } : {})
      }
    });
    return response.data;
  },
  async logout() {
    await client.post("/auth/logout");
  }
};
