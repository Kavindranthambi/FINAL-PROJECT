import { create } from 'zustand';
import { User, LoginResponse } from '../types';

interface AuthStoreState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  isAuthenticated: boolean;
  setAuth: (data: LoginResponse) => void;
  logout: () => void;
  updateUser: (user: User) => void;
}

const TOKEN_KEY = 'third_eye_access_token';
const REFRESH_KEY = 'third_eye_refresh_token';
const USER_KEY = 'third_eye_user';

const getInitialState = () => {
  const savedToken = localStorage.getItem(TOKEN_KEY);
  const savedRefresh = localStorage.getItem(REFRESH_KEY);
  const savedUser = localStorage.getItem(USER_KEY);

  let user: User | null = null;
  if (savedUser) {
    try {
      user = JSON.parse(savedUser);
    } catch {
      user = null;
    }
  }

  return {
    user,
    accessToken: savedToken,
    refreshToken: savedRefresh,
    isAuthenticated: !!savedToken && !!user,
  };
};

export const useAuthStore = create<AuthStoreState>((set) => ({
  ...getInitialState(),

  setAuth: (data: LoginResponse) => {
    localStorage.setItem(TOKEN_KEY, data.access_token);
    localStorage.setItem(REFRESH_KEY, data.refresh_token);
    localStorage.setItem(USER_KEY, JSON.stringify(data.user));

    set({
      accessToken: data.access_token,
      refreshToken: data.refresh_token,
      user: data.user,
      isAuthenticated: true,
    });
  },

  logout: () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
    localStorage.removeItem(USER_KEY);

    set({
      accessToken: null,
      refreshToken: null,
      user: null,
      isAuthenticated: false,
    });
  },

  updateUser: (user: User) => {
    localStorage.setItem(USER_KEY, JSON.stringify(user));
    set({ user });
  },
}));
