/**
 * Tài khoản còn mật khẩu tạm (must_change_password):
 *  - Tải lại trang (F5) / mở tab mới: phiên dựng lại từ refresh cookie, cờ phải lấy từ claim
 *    `mcp` của access token mới, không phụ thuộc cache sessionStorage (có thể trống hoặc cũ).
 *  - API trả 403 PASSWORD_CHANGE_REQUIRED → AuthProvider bật lại cờ để route-guard điều hướng.
 */
import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { http, HttpResponse } from "msw";

import { server } from "@/test/mocks/server";
import axiosInstance, { setPasswordChangeRequiredHandler } from "@/lib/axios";
import { setAccessToken } from "@/lib/auth/token-store";
import { AuthProvider, useAuth } from "@/context/auth-context";

const API = "http://localhost:8000";
const PROFILE_CACHE_KEY = "chamcode.profile";
const REQUIRED_BODY = {
  error_code: "PASSWORD_CHANGE_REQUIRED",
  message: "Bạn cần đổi mật khẩu trước khi tiếp tục",
};

function makeJwt(payload: Record<string, unknown>): string {
  const encode = (value: unknown) =>
    btoa(JSON.stringify(value)).replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");
  return `${encode({ alg: "HS256", typ: "JWT" })}.${encode(payload)}.sig`;
}

function accessToken(mcp: boolean | undefined): string {
  const now = Math.floor(Date.now() / 1000);
  return makeJwt({
    sub: "stu-001",
    role: 3,
    tv: 0,
    type: "access",
    iat: now,
    exp: now + 3600,
    ...(mcp === undefined ? {} : { mcp }),
  });
}

function Probe() {
  const auth = useAuth();
  if (auth.status !== "authenticated") return <p>status:{auth.status}</p>;
  return <p>mcp:{String(auth.user.must_change_password)}</p>;
}

function renderProvider() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  setAccessToken(null);
  sessionStorage.clear();
});

describe("reload with a temporary password", () => {
  it("keeps must_change_password from the token claim when the profile cache is empty", async () => {
    server.use(
      http.post(`${API}/auth/refresh-access-token`, () =>
        HttpResponse.json({ access_token: accessToken(true) }),
      ),
    );

    renderProvider();

    expect(await screen.findByText("mcp:true")).toBeInTheDocument();
  });

  it("prefers the token claim over a stale cached flag", async () => {
    sessionStorage.setItem(
      PROFILE_CACHE_KEY,
      JSON.stringify({ full_name: "SV", email: "sv@st.utc2.edu.vn", must_change_password: false }),
    );
    server.use(
      http.post(`${API}/auth/refresh-access-token`, () =>
        HttpResponse.json({ access_token: accessToken(true) }),
      ),
    );

    renderProvider();

    expect(await screen.findByText("mcp:true")).toBeInTheDocument();
  });

  it("falls back to the cache for tokens issued before the mcp claim existed", async () => {
    sessionStorage.setItem(
      PROFILE_CACHE_KEY,
      JSON.stringify({ full_name: "SV", email: "sv@st.utc2.edu.vn", must_change_password: true }),
    );
    server.use(
      http.post(`${API}/auth/refresh-access-token`, () =>
        HttpResponse.json({ access_token: accessToken(undefined) }),
      ),
    );

    renderProvider();

    expect(await screen.findByText("mcp:true")).toBeInTheDocument();
  });
});

describe("403 PASSWORD_CHANGE_REQUIRED", () => {
  afterEach(() => setPasswordChangeRequiredHandler(null));

  it("notifies the handler and does not try to refresh", async () => {
    let refreshCalls = 0;
    server.use(
      http.get(`${API}/courses`, () => HttpResponse.json(REQUIRED_BODY, { status: 403 })),
      http.post(`${API}/auth/refresh-access-token`, () => {
        refreshCalls += 1;
        return HttpResponse.json({ access_token: accessToken(true) });
      }),
    );
    let notified = 0;
    setPasswordChangeRequiredHandler(() => {
      notified += 1;
    });
    setAccessToken(accessToken(false));

    await expect(axiosInstance.get("/courses")).rejects.toMatchObject({
      response: { status: 403 },
    });
    expect(notified).toBe(1);
    expect(refreshCalls).toBe(0);
  });

  it("flips the authenticated user back to must_change_password", async () => {
    server.use(
      http.post(`${API}/auth/refresh-access-token`, () =>
        HttpResponse.json({ access_token: accessToken(false) }),
      ),
      http.get(`${API}/courses`, () => HttpResponse.json(REQUIRED_BODY, { status: 403 })),
    );

    renderProvider();
    expect(await screen.findByText("mcp:false")).toBeInTheDocument();

    await axiosInstance.get("/courses").catch(() => undefined);

    await waitFor(() => expect(screen.getByText("mcp:true")).toBeInTheDocument());
  });
});
