import assert from "node:assert/strict";
import test from "node:test";
import {
  countdownProgress,
  MAX_MAINTENANCE_WINDOW_S,
  MAX_RETRY_AFTER_S,
  nextRetryDelayS,
  padTwo,
  parseMaintenanceUntil,
  RETRY_SCHEDULE_S,
  splitCountdown,
} from "../lib/maintenance.ts";

test("parseMaintenanceUntil parses future ISO timestamps and clamps at 7 days", () => {
  const now = Date.UTC(2026, 11, 8, 12, 0, 0);
  const in10m = new Date(now + 10 * 60_000).toISOString();
  assert.equal(parseMaintenanceUntil(in10m, null, now), now + 10 * 60_000);

  const in30d = new Date(now + 30 * 86_400_000).toISOString();
  assert.equal(parseMaintenanceUntil(in30d, null, now), now + MAX_MAINTENANCE_WINDOW_S * 1000);
});

test("parseMaintenanceUntil rejects past or junk ISO timestamps and falls back to duration seconds", () => {
  const now = Date.UTC(2026, 11, 8, 12, 0, 0);
  const past = new Date(now - 60_000).toISOString();
  assert.equal(parseMaintenanceUntil(past, null, now), null);
  assert.equal(parseMaintenanceUntil("not-a-date", null, now), null);
  assert.equal(parseMaintenanceUntil(past, "300", now), now + 300_000);
  assert.equal(parseMaintenanceUntil(null, "-5", now), null);
  assert.equal(parseMaintenanceUntil(null, "0", now), null);
  assert.equal(parseMaintenanceUntil(null, "abc", now), null);
});

test("nextRetryDelayS follows escalating schedule and honors capped server Retry-After", () => {
  assert.equal(nextRetryDelayS(0), RETRY_SCHEDULE_S[0]);
  assert.equal(nextRetryDelayS(1), RETRY_SCHEDULE_S[1]);
  assert.equal(nextRetryDelayS(2), RETRY_SCHEDULE_S[2]);
  assert.equal(nextRetryDelayS(3), RETRY_SCHEDULE_S[3]);
  assert.equal(nextRetryDelayS(99), RETRY_SCHEDULE_S[RETRY_SCHEDULE_S.length - 1]);
  assert.equal(nextRetryDelayS(0, 42), 42);
  assert.equal(nextRetryDelayS(0, 9999), MAX_RETRY_AFTER_S);
  assert.equal(nextRetryDelayS(0, -10), RETRY_SCHEDULE_S[0]);
});

test("splitCountdown breaks seconds cleanly into days, hours, minutes and seconds", () => {
  assert.deepEqual(splitCountdown(0), { days: 0, hours: 0, minutes: 0, seconds: 0 });
  assert.deepEqual(splitCountdown(-15), { days: 0, hours: 0, minutes: 0, seconds: 0 });
  assert.deepEqual(splitCountdown(75), { days: 0, hours: 0, minutes: 1, seconds: 15 });
  assert.deepEqual(splitCountdown(3661), { days: 0, hours: 1, minutes: 1, seconds: 1 });
  assert.deepEqual(splitCountdown(90061), { days: 1, hours: 1, minutes: 1, seconds: 1 });
});

test("padTwo and countdownProgress handle edge values safely", () => {
  assert.equal(padTwo(0), "00");
  assert.equal(padTwo(7), "07");
  assert.equal(padTwo(42), "42");
  assert.equal(padTwo(-3), "00");

  assert.equal(countdownProgress(60, 60), 0);
  assert.equal(countdownProgress(30, 60), 50);
  assert.equal(countdownProgress(0, 60), 100);
  assert.equal(countdownProgress(90, 60), 0);
  assert.equal(countdownProgress(10, 0), 100);
});
