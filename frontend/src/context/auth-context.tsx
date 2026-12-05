"use client";
//dùng để lưu trữ và quản lý trạng thái đăng nhập, đăng xuất và thông tin người dùng trên toàn bộ ứng dụng.
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";

import { setSessionExpiredHandler } from "@/lib/api/client";
import {
  getLastRefreshStatus,
  setPasswordChangeRequiredHandler,
  wasLastRefreshAccountLocked,
  wasLastRefreshNetworkError,
  type SessionEndReason,
} from "@/lib/axios";
import {
  changePassword as changePasswordRequest,
  login as loginRequest,
  logout as logoutRequest,
  refresh as refreshRequest,
} from "@/lib/api/endpoints/auth";
import type {
  ChangePasswordRequest,
  LoginRequest,
  LoginResponse,
  UserResponse,
} from "@/lib/api/types";
import { decodeAccessToken } from "@/lib/auth/decode-jwt";
import { getAccessToken, setAccessToken } from "@/lib/auth/token-store";

type AuthState =
  | { status: "loading"; user?: undefined }
  /** `reason = "account-locked"`: phiên bị kết thúc vì tài khoản bị khoá (trang đăng nhập báo cho người dùng). */
  | { status: "unauthenticated"; user?: undefined; reason?: "account-locked" }
  | { status: "connection-lost"; user?: undefined }
  | { status: "server-error"; user?: undefined }
  | { status: "authenticated"; user: UserResponse };

/** Field hồ sơ của người đang đăng nhập có thể đổi giữa phiên (vd: Admin tự sửa họ tên/email). */
export type CurrentUserChanges = Partial<Pick<UserResponse, "full_name" | "email">>;

type AuthContextValue = AuthState & {
  loginInProgress: boolean;
  login: (data: LoginRequest) => Promise<UserResponse>;
  changePassword: (data: ChangePasswordRequest) => Promise<UserResponse>;
  logout: () => Promise<void>;
  retryConnection: () => Promise<void>;
  /**
   * Đồng bộ user trong context và profile cache sau khi chính tài khoản `userId` vừa được sửa.
   * Bỏ qua nếu `userId` không phải người đang đăng nhập (hoặc không còn phiên).
   */
  updateCurrentUser: (userId: string, changes: CurrentUserChanges) => void;
};

export const AuthContext = createContext<AuthContextValue | null>(null);

const PROFILE_CACHE_KEY = "chamcode.profile";

interface CachedProfile {
  full_name: string;
  email: string;
  must_change_password: boolean;
  student_code?: string | null;
}

function cacheProfile(user: UserResponse): void {
  try {
    const cached: CachedProfile = {
      full_name: user.full_name,
      email: user.email,
      must_change_password: user.must_change_password,
      student_code: user.student_code ?? null,
    };
    sessionStorage.setItem(PROFILE_CACHE_KEY, JSON.stringify(cached));
  } catch {
    // sessionStorage can throw (private browsing, disabled storage) — display-only cache, safe to skip.
  }
}

function readCachedProfile(): CachedProfile | null {
  try {
    const raw = sessionStorage.getItem(PROFILE_CACHE_KEY);
    return raw ? (JSON.parse(raw) as CachedProfile) : null;
  } catch {
    return null;
  }
}

function clearCachedProfile(): void {
  try {
    sessionStorage.removeItem(PROFILE_CACHE_KEY);
  } catch {
    // ignore
  }
}

/**
 * Trạng thái khi refresh lúc khởi động không cấp được token. Refresh bị từ chối (không còn
 * phiên) thì xoá profile cache như mọi nhánh kết thúc phiên khác; lỗi mạng/5xx thì giữ để
 * "Thử lại" vẫn hiện đúng tên.
 */
function stateAfterFailedRefresh(): AuthState {
  const status = getLastRefreshStatus();
  if (status !== null && status >= 500) return { status: "server-error" };
  if (wasLastRefreshNetworkError()) return { status: "connection-lost" };
  clearCachedProfile();
  if (wasLastRefreshAccountLocked()) return { status: "unauthenticated", reason: "account-locked" };
  return { status: "unauthenticated" };
}

/**
 * POST /auth/refresh-access-token returns only a fresh access token, no user object (a
 * gap in the current backend contract — recommend adding GET /auth/me).
 * user_id/role_id/must_change_password are recovered from the token's own
 * claims (always accurate: they come from the token just issued). Không lấy
 * must_change_password từ cache: cache theo tab (sessionStorage) nên trống khi
 * mở tab mới hoặc mở lại trình duyệt trong lúc refresh cookie vẫn còn, khiến
 * người dùng bỏ qua được bước đổi mật khẩu. Cache chỉ còn là dự phòng cho token
 * cấp trước khi backend có claim `mcp`.
 * full_name/email are best-effort from the last login/change-password response
 * (or the user's own edit, see `updateCurrentUser`), cached in sessionStorage,
 * purely to avoid a blank-profile flash.
 */
function buildUserFromAccessToken(accessToken: string): UserResponse | null {
  const claims = decodeAccessToken(accessToken);
  if (!claims) return null;

  const cached = readCachedProfile();
  return {
    user_id: claims.sub,
    role_id: claims.role,
    full_name: cached?.full_name ?? "",
    email: cached?.email ?? "",
    must_change_password: claims.mcp ?? cached?.must_change_password ?? false,
    student_code: cached?.student_code ?? null,
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const [loginInProgress, setLoginInProgress] = useState(false);
  const queryClient = useQueryClient();

  const handleSessionExpired = useCallback((reason: SessionEndReason) => {
    // Mọi lý do kết thúc phiên đều dọn như nhau: token, profile cache và dữ liệu đã tải
    // của tài khoản này (không để màn hình đăng nhập còn giữ dữ liệu lớp/khoá học).
    setAccessToken(null);
    clearCachedProfile();
    queryClient.clear();
    if (reason === "account-locked") {
      // Backend đã xoá cookie refresh; trang đăng nhập báo "tài khoản đã bị khoá".
      setState({ status: "unauthenticated", reason: "account-locked" });
      return;
    }
    // Request chạy dở sau khi bị khoá (token đã xoá → 401 → refresh 401) không được
    // hạ thông báo "tài khoản bị khoá" xuống thành hết phiên thường.
    setState((current) =>
      current.status === "unauthenticated" && current.reason ? current : { status: "unauthenticated" },
    );
  }, [queryClient]);

  useEffect(() => {
    setSessionExpiredHandler(handleSessionExpired);
    return () => setSessionExpiredHandler(null);
  }, [handleSessionExpired]);

  // Backend chặn bằng 403 PASSWORD_CHANGE_REQUIRED (vd: admin vừa reset mật khẩu nhưng
  // tab này còn trạng thái cũ): bật lại cờ để route-guard đưa sang trang đổi mật khẩu.
  useEffect(() => {
    setPasswordChangeRequiredHandler(() => {
      setState((current) => {
        if (current.status !== "authenticated" || current.user.must_change_password) return current;
        const user = { ...current.user, must_change_password: true };
        cacheProfile(user);
        return { status: "authenticated", user };
      });
    });
    return () => setPasswordChangeRequiredHandler(null);
  }, []);

  // Silent session hydration: runs once on mount so a hard reload can
  // re-establish the session from the HttpOnly refresh cookie alone.
  const bootstrap = useCallback(async () => {
    setState({ status: "loading" });
    const token = await refreshRequest();
    const user = token ? buildUserFromAccessToken(token) : null;
    setState(user ? { status: "authenticated", user } : stateAfterFailedRefresh());
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function hydrate() {
      const token = await refreshRequest();
      if (cancelled) return;

      const user = token ? buildUserFromAccessToken(token) : null;
      setState(user ? { status: "authenticated", user } : stateAfterFailedRefresh());
    }

    void hydrate();
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (data: LoginRequest) => {
    // Không cho phép dữ liệu của tài khoản trước tồn tại trong màn hình mới.
    queryClient.clear();
    setLoginInProgress(true);
    // Lần đăng nhập mới: bỏ thông báo "tài khoản đã bị khoá" của phiên trước.
    setState((current) =>
      current.status === "unauthenticated" && current.reason ? { status: "unauthenticated" } : current,
    );
    try {
      const result: LoginResponse = await loginRequest(data);
      setAccessToken(result.access_token);
      cacheProfile(result.user);
      setState({ status: "authenticated", user: result.user });
      return result.user;
    } finally {
      setLoginInProgress(false);
    }
  }, [queryClient]);

  const changePassword = useCallback(async (data: ChangePasswordRequest) => {
    const result: LoginResponse = await changePasswordRequest(data);
    setAccessToken(result.access_token);
    cacheProfile(result.user);
    setState({ status: "authenticated", user: result.user });
    return result.user;
  }, []);

  // Đăng xuất đang chạy: bấm lại (hoặc nhiều nơi cùng gọi) dùng chung một request,
  // không gửi POST /auth/logout lần thứ hai.
  const logoutInFlight = useRef<Promise<void> | null>(null);
  const logout = useCallback(() => {
    if (logoutInFlight.current) return logoutInFlight.current;
    logoutInFlight.current = (async () => {
      try {
        await logoutRequest();
      } catch {
        // Best-effort: local session must clear even if the backend call fails
        // (e.g. the endpoint isn't implemented yet — see docs/api-design.md).
      } finally {
        queryClient.clear();
        setAccessToken(null);
        clearCachedProfile();
        setLoginInProgress(false);
        setState({ status: "unauthenticated" });
        logoutInFlight.current = null;
      }
    })();
    return logoutInFlight.current;
  }, [queryClient]);

  const updateCurrentUser = useCallback(
    (userId: string, changes: CurrentUserChanges) => {
      // Caller thường gọi sau một `await` (PATCH) nên `state` ở đây có thể đã cũ: phiên có
      // thể vừa kết thúc trong lúc chờ. Token bị xoá đồng bộ ở mọi nhánh kết thúc phiên,
      // nên dùng nó để không ghi lại profile cache sau khi đã dọn.
      if (getAccessToken() === null) return;
      if (state.status !== "authenticated" || state.user.user_id !== userId) return;
      cacheProfile({ ...state.user, ...changes });
      setState((current) =>
        current.status === "authenticated" && current.user.user_id === userId
          ? { status: "authenticated", user: { ...current.user, ...changes } }
          : current,
      );
    },
    [state],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      ...state,
      loginInProgress,
      login,
      changePassword,
      logout,
      retryConnection: bootstrap,
      updateCurrentUser,
    }),
    [state, loginInProgress, login, changePassword, logout, bootstrap, updateCurrentUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
