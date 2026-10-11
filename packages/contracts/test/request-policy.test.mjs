import test from 'node:test';
import assert from 'node:assert/strict';

import {
  isSafeRetryMethod,
  requestRetryDelayMs,
  shouldRetryRequest,
} from '../src/request-policy.js';

test('only read-only methods are retried automatically', () => {
  assert.equal(isSafeRetryMethod('GET'), true);
  assert.equal(isSafeRetryMethod('head'), true);
  assert.equal(isSafeRetryMethod('POST'), false);
  assert.equal(shouldRetryRequest({ method: 'POST', attempt: 0, networkError: true }), false);
});

test('transient read failures are retried at most twice', () => {
  assert.equal(shouldRetryRequest({ method: 'GET', attempt: 0, networkError: true }), true);
  assert.equal(shouldRetryRequest({ method: 'GET', attempt: 1, status: 503 }), true);
  assert.equal(shouldRetryRequest({ method: 'GET', attempt: 2, status: 503 }), false);
  assert.equal(shouldRetryRequest({ method: 'GET', attempt: 0, status: 404 }), false);
});

test('retry delay uses a short deterministic backoff', () => {
  assert.equal(requestRetryDelayMs(0), 300);
  assert.equal(requestRetryDelayMs(1), 600);
});
