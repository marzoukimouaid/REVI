import client from "./client";

export interface CurrentUserResponse {
  user: {
    username: string;
    email?: string;
  };
}

export const usersApi = {
  async current() {
    const response = await client.get<CurrentUserResponse>("/users/current");
    return response.data;
  }
};
