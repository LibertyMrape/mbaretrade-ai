// Unit tests for the speech state machine with a fake recognizer.
// Run: npm test  (node --test with --experimental-strip-types)
import { test } from "node:test";
import assert from "node:assert/strict";
import { createSpeechController, FALLBACK_LANG, PRIMARY_LANG } from "../hooks/speech-controller.ts";

class FakeRecognizer {
  static instances = [];
  constructor() {
    this.lang = "";
    this.continuous = false;
    this.interimResults = false;
    this.maxAlternatives = 0;
    this.onresult = null;
    this.onerror = null;
    this.onend = null;
    this.started = false;
    this.stopped = false;
    this.aborted = false;
    FakeRecognizer.instances.push(this);
  }
  start() {
    this.started = true;
  }
  stop() {
    this.stopped = true;
    queueMicrotask(() => this.onend?.());
  }
  abort() {
    this.aborted = true;
  }
  // helpers
  emit(resultIndex, ...results) {
    this.onresult?.({ resultIndex, results: results.map(([t, isFinal]) => ({ isFinal, 0: { transcript: t } })) });
  }
}

const make = (langs) => {
  FakeRecognizer.instances = [];
  const finals = [];
  const c = createSpeechController(() => new FakeRecognizer(), (t) => finals.push(t), langs);
  return { c, finals, rec: () => FakeRecognizer.instances.at(-1) };
};
const tick = () => new Promise((r) => setTimeout(r, 0));

test("unsupported browser: start is a no-op", () => {
  const c = createSpeechController(null, () => assert.fail("must not deliver"));
  assert.equal(c.supported, false);
  c.start();
  assert.equal(c.getState().status, "idle");
});

test("starts listening in en-ZA with interim results", () => {
  const { c, rec } = make();
  c.start();
  assert.equal(c.getState().status, "listening");
  assert.equal(rec().lang, PRIMARY_LANG);
  assert.equal(c.getState().fellBack, false);
  assert.equal(rec().interimResults, true);
  assert.equal(rec().started, true);
});

test("interim then final text; delivered once on stop, never sent", async () => {
  const { c, finals, rec } = make();
  c.start();
  rec().emit(0, ["for sixteen", false]);
  assert.equal(c.getState().interim, "for sixteen");
  rec().emit(0, ["for sixteen I can do ten dollars", true]);
  assert.equal(c.getState().final, "for sixteen I can do ten dollars");
  assert.equal(c.getState().interim, "");
  c.stop();
  assert.equal(c.getState().status, "stopping");
  await tick();
  assert.equal(c.getState().status, "idle");
  assert.deepEqual(finals, ["for sixteen I can do ten dollars"]);
});

test("permission denied maps to a friendly error and delivers nothing", async () => {
  const { c, finals, rec } = make();
  c.start();
  rec().onerror({ error: "not-allowed" });
  rec().onend();
  assert.equal(c.getState().error, "denied");
  assert.equal(c.getState().status, "idle");
  assert.deepEqual(finals, []);
});

test("language-not-supported falls back to en-US once", () => {
  const { c, rec } = make();
  c.start();
  const first = rec();
  first.onerror({ error: "language-not-supported" });
  assert.equal(first.aborted, true);
  assert.equal(rec().lang, FALLBACK_LANG);
  assert.equal(c.getState().lang, FALLBACK_LANG);
  assert.equal(c.getState().fellBack, true);
  assert.equal(c.getState().status, "listening");
  first.onend?.(); // late end from the old recognizer is ignored
  assert.equal(c.getState().status, "listening");
});

test("Shona fallback chain steps sn-ZW -> en-ZA -> en-US and stops without looping", () => {
  const { c, rec } = make(["sn-ZW", "en-ZA", "en-US"]);
  c.start();
  assert.equal(rec().lang, "sn-ZW");
  assert.equal(c.getState().fellBack, false);

  rec().onerror({ error: "language-not-supported" });
  assert.equal(rec().lang, "en-ZA");
  assert.equal(c.getState().lang, "en-ZA");
  assert.equal(c.getState().fellBack, true);

  rec().onerror({ error: "language-not-supported" });
  assert.equal(rec().lang, "en-US");
  assert.equal(c.getState().lang, "en-US");
  assert.equal(c.getState().fellBack, true);

  // Exhausted chain must not loop infinitely
  const countBefore = FakeRecognizer.instances.length;
  rec().onerror({ error: "language-not-supported" });
  assert.equal(FakeRecognizer.instances.length, countBefore);
  assert.equal(c.getState().error, "other");
});

test("Ndebele fallback chain steps nd-ZW -> zu-ZA -> en-ZA -> en-US", () => {
  const { c, rec } = make(["nd-ZW", "zu-ZA", "en-ZA", "en-US"]);
  c.start();
  assert.equal(rec().lang, "nd-ZW");
  rec().onerror({ error: "language-not-supported" });
  assert.equal(rec().lang, "zu-ZA");
  assert.equal(c.getState().fellBack, true);
  rec().onerror({ error: "language-not-supported" });
  assert.equal(rec().lang, "en-ZA");
  rec().onerror({ error: "language-not-supported" });
  assert.equal(rec().lang, "en-US");
  assert.equal(FakeRecognizer.instances.length, 4);
});

test("setLanguages updates the active chain when idle and resets fellBack", async () => {
  const { c, rec } = make(["sn-ZW", "en-ZA"]);
  c.start();
  rec().onerror({ error: "language-not-supported" });
  assert.equal(c.getState().fellBack, true);
  c.stop();
  await tick();
  assert.equal(c.getState().status, "idle");

  c.setLanguages(["nd-ZW", "zu-ZA", "en-ZA", "en-US"]);
  assert.equal(c.getState().lang, "nd-ZW");
  assert.equal(c.getState().fellBack, false);

  c.start();
  assert.equal(rec().lang, "nd-ZW");
  assert.equal(c.getState().fellBack, false);
});

test("cancel (unmount) aborts without delivering text", () => {
  const { c, finals, rec } = make();
  c.start();
  rec().emit(0, ["hello", true]);
  c.cancel();
  rec().onend?.();
  assert.equal(c.getState().status, "idle");
  assert.deepEqual(finals, []);
});

test("setLanguages while listening cancels recording and ignores late onend", () => {
  const { c, finals, rec } = make(["sn-ZW", "en-ZA", "en-US"]);
  c.start();
  const active = rec();
  active.emit(0, ["pa 16 ndinokwanisa", true]);
  assert.equal(c.getState().status, "listening");

  // Same language chain must not disrupt an active recording
  c.setLanguages(["sn-ZW", "en-ZA", "en-US"]);
  assert.equal(c.getState().status, "listening");
  assert.equal(active.aborted, false);

  // Switching to a different language cancels the active recording cleanly
  c.setLanguages(["nd-ZW", "zu-ZA", "en-ZA", "en-US"]);
  assert.equal(active.aborted, true);
  assert.equal(c.getState().status, "idle");
  assert.equal(c.getState().lang, "nd-ZW");
  assert.equal(c.getState().interim, "");
  assert.equal(c.getState().final, "");
  assert.equal(c.getState().fellBack, false);

  active.onend?.();
  assert.deepEqual(finals, []);
});

test("start while listening is ignored", () => {
  const { c } = make();
  c.start();
  c.start();
  assert.equal(FakeRecognizer.instances.length, 1);
});
