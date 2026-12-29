import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';

import { authApi, type LoginPayload, type RegisterPayload } from '@/api/auth';
import { refreshAccessToken, registerAuthCallbacks, setAccessToken } from '@/api/client';
import { notificationsApi } from '@/api/services';
import { isGovernmentRole, type PortalType, type User } from '@/types/api';

interface AuthContextValue {
  user: User | null;
  portal: PortalType | null;
  isLoading: boolean;
  unreadCount: number;
  login: (payload: LoginPayload) => Promise<User>;
  register: (payload: RegisterPayload) => Promise<User>;
  logout: () => Promise<void>;
  refreshUnreadCount: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [portal, setPortal] = useState<PortalType | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [unreadCount, setUnreadCount] = useState(0);

  const refreshUnreadCount = useCallback(async () => {
    try {
      const items = await notificationsApi.list(true);
      setUnreadCount(items.length);
    } catch {
      // Ignore transient badge errors silently.
    }
  }, []);

  useEffect(() => {
    registerAuthCallbacks({
      onRefreshed: (payload) => {
        setUser(payload.user);
        setPortal(payload.portal);
      },
      onExpired: () => {
        setUser(null);
        setPortal(null);
        setUnreadCount(0);
      },
    });

    // Attempt silent session restore using HttpOnly refresh cookie + CSRF cookie.
    void (async () => {
      try {
        await refreshAccessToken();
      } finally {
        setIsLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (user) {
      void refreshUnreadCount();
    } else {
      setUnreadCount(0);
    }
  }, [user, refreshUnreadCount]);

  const login = useCallback(async (payload: LoginPayload): Promise<User> => {
    const response = await authApi.login(payload);
    setAccessToken(response.access_token);
    setUser(response.user);
    setPortal(
      response.portal || (isGovernmentRole(response.user.role) ? 'government' : 'citizen'),
    );
    return response.user;
  }, []);

  const register = useCallback(async (payload: RegisterPayload): Promise<User> => {
    return authApi.register(payload);
  }, []);

  const logout = useCallback(async (): Promise<void> => {
    try {
      await authApi.logout();
    } finally {
      setAccessToken(null);
      setUser(null);
      setPortal(null);
      setUnreadCount(0);
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        portal,
        isLoading,
        unreadCount,
        login,
        register,
        logout,
        refreshUnreadCount,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
