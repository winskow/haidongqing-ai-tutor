export const MAX_SAFE_REQUEST_RETRIES: number;

export function isSafeRetryMethod(method?: string): boolean;

export function shouldRetryRequest(input: {
  method?: string;
  attempt: number;
  status?: number;
  networkError?: boolean;
}): boolean;

export function requestRetryDelayMs(attempt: number): number;
