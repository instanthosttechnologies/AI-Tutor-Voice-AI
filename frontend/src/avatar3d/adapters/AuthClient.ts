/**
 * Nonvisual Frontend Authentication & WS Ticket Client (Step 07).
 * - Keeps access tokens strictly in memory (never persists long-lived creds in localStorage)
 * - Single-flight refresh lock prevents duplicate concurrent refresh races
 * - Requests short-lived, single-use WebSocket tickets bound to session_id
 * - Zero UI changes required.
 */

export interface AuthUser {
  id: number;
  email: string;
  is_active: boolean;
  last_login_at?: string | null;
}

export interface LoginPayload {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

export class AuthClient {
  private readonly apiBase: string;
  private accessToken: string | null = null;
  private currentUser: AuthUser | null = null;
  private refreshPromise: Promise<boolean> | null = null;

  constructor(apiBase = "http://127.0.0.1:8005/api/v1") {
    this.apiBase = apiBase.replace(/\/+$/, "");
  }

  public getAccessToken(): string | null {
    return this.accessToken;
  }

  public getUser(): AuthUser | null {
    return this.currentUser;
  }

  public isAuthenticated(): boolean {
    return Boolean(this.accessToken && this.currentUser);
  }

  public async login(email: string, password: string): Promise<LoginPayload> {
    const resp = await fetch(`${this.apiBase}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "include",
      body: JSON.stringify({ email, password }),
    });
    if (!resp.ok) {
      throw new Error(`Login failed (${resp.status}).`);
    }
    const data = (await resp.json()) as LoginPayload;
    this.accessToken = data.access_token;
    this.currentUser = data.user;
    return data;
  }

  public async refresh(): Promise<boolean> {
    if (this.refreshPromise) return this.refreshPromise;
    this.refreshPromise = (async () => {
      try {
        const resp = await fetch(`${this.apiBase}/auth/refresh`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({}),
        });
        if (!resp.ok) {
          this.clear();
          return false;
        }
        const data = (await resp.json()) as LoginPayload;
        this.accessToken = data.access_token;
        this.currentUser = data.user;
        return true;
      } catch {
        this.clear();
        return false;
      } finally {
        this.refreshPromise = null;
      }
    })();
    return this.refreshPromise;
  }

  public async requestWsTicket(sessionId?: string): Promise<{ ticket: string; session_id: string; expires_in: number }> {
    const resp = await this.authorizedFetch(`${this.apiBase}/auth/ws-ticket`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId ?? null }),
    });
    if (!resp.ok) {
      throw new Error(`WS ticket request failed (${resp.status}).`);
    }
    return resp.json();
  }

  public async authorizedFetch(url: string, init: RequestInit = {}): Promise<Response> {
    const doFetch = (token: string | null) => {
      const headers = new Headers(init.headers);
      if (token) headers.set("Authorization", `Bearer ${token}`);
      return fetch(url, { ...init, headers, credentials: "include" });
    };

    let resp = await doFetch(this.accessToken);
    if (resp.status === 401 && (await this.refresh())) {
      resp = await doFetch(this.accessToken);
    }
    return resp;
  }

  public async logout(): Promise<void> {
    try {
      await this.authorizedFetch(`${this.apiBase}/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
    } finally {
      this.clear();
    }
  }

  public clear(): void {
    this.accessToken = null;
    this.currentUser = null;
  }
}
