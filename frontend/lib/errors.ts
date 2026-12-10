import type { ApiErrorBody } from "./types";

export type ClientErrorCode = "network_error" | "timeout" | "bad_response" | "http_error";

/** Error raised by both the real API client and the mock, with the contract's error shape. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorBody["error"] | ClientErrorCode;
  /** Safe to display (from the contract's `detail`, or a fixed client message). */
  readonly detail: string;

  /** Seconds from a `Retry-After` header (429), when the server sent one the browser can read. */
  readonly retryAfterS: number | null;

  constructor(
    status: number,
    code: ApiErrorBody["error"] | ClientErrorCode,
    detail: string,
    retryAfterS: number | null = null,
  ) {
    super(`${status} ${code}: ${detail}`);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.detail = detail;
    this.retryAfterS = retryAfterS;
  }

  /** 503 and transport failures are safe to retry with the same message_id. */
  get retryable(): boolean {
    return (
      this.status === 503 ||
      this.code === "engine_unavailable" ||
      this.code === "network_error" ||
      this.code === "timeout"
    );
  }

  get isSessionClosed(): boolean {
    return this.status === 409 || this.code === "session_closed";
  }

  get isNotFound(): boolean {
    return this.status === 404;
  }

  /** The server could not be reached at all (as opposed to answering with an error). */
  get isUnreachable(): boolean {
    return this.code === "network_error" || this.code === "timeout";
  }

  /**
   * The signed-in session is gone (no cookie, revoked, idle or absolute timeout).
   * A wrong password (`invalid_credentials`) is also a 401 but is NOT a lost session.
   */
  get isSessionLost(): boolean {
    return this.status === 401 && this.code !== "invalid_credentials";
  }
}

export function asApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err;
  return new ApiError(0, "network_error", "Something went wrong talking to the negotiation server.");
}
