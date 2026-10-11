const RETRYABLE_STATUS_CODES = new Set([408, 429, 500, 502, 503, 504]);

export const MAX_SAFE_REQUEST_RETRIES = 2;

export function isSafeRetryMethod(method) {
  return ['GET', 'HEAD', 'OPTIONS'].includes(String(method || 'GET').toUpperCase());
}

export function shouldRetryRequest({ method, attempt, status, networkError = false }) {
  if (!isSafeRetryMethod(method) || attempt >= MAX_SAFE_REQUEST_RETRIES) return false;
  return networkError || (typeof status === 'number' && RETRYABLE_STATUS_CODES.has(status));
}

export function requestRetryDelayMs(attempt) {
  return 300 * (2 ** Math.max(0, attempt));
}
