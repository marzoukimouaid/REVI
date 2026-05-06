import { create } from "zustand";

export interface NotificationItem {
  id: string;
  type: "success" | "error" | "warning" | "info";
  message: string;
  createdAt: string;
  read: boolean;
}

interface NotificationsState {
  items: NotificationItem[];
  add: (item: NotificationItem) => void;
  markAllRead: () => void;
}

export const useNotificationsStore = create<NotificationsState>((set) => ({
  items: [],
  add: (item) => set((state) => ({ items: [item, ...state.items].slice(0, 50) })),
  markAllRead: () =>
    set((state) => ({ items: state.items.map((item) => ({ ...item, read: true })) }))
}));
