// Unit tests for the Text-to-Speech controller, voice selection, and currency speech formatting.
// Run: npm test  (node --test with --experimental-strip-types)
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  createTtsController,
  formatTextForSpeech,
  pickVoice,
} from "../hooks/tts-controller.ts";

class FakeSynth {
  constructor(voices = []) {
    this.voices = voices;
    this.spoken = [];
    this.cancelCount = 0;
  }
  getVoices() {
    return this.voices;
  }
  speak(utterance) {
    this.spoken.push(utterance);
  }
  cancel() {
    this.cancelCount += 1;
  }
}

const makeUtterance = (text) => ({
  text,
  lang: "",
  voice: null,
  rate: 1,
  onend: null,
  onerror: null,
});

test("unsupported browser: synth is null", () => {
  const c = createTtsController(null, makeUtterance);
  assert.equal(c.supported, false);
  c.speak("m1", "Hello", "en");
  c.toggle("m1", "Hello", "en");
  c.stop();
  assert.equal(c.getState().speakingId, null);
});

test("pickVoice respects language priorities for en, sn, nd", () => {
  const voices = [
    { lang: "en-US", name: "US English" },
    { lang: "en-ZA", name: "SA English" },
    { lang: "zu-ZA", name: "isiZulu" },
  ];
  assert.equal(pickVoice(voices, "en")?.lang, "en-ZA");
  assert.equal(pickVoice(voices, "sn")?.lang, "en-ZA");
  assert.equal(pickVoice(voices, "nd")?.lang, "zu-ZA");

  const withLocal = [
    ...voices,
    { lang: "sn-ZW", name: "chiShona" },
    { lang: "nd-ZW", name: "isiNdebele" },
  ];
  assert.equal(pickVoice(withLocal, "sn")?.lang, "sn-ZW");
  assert.equal(pickVoice(withLocal, "nd")?.lang, "nd-ZW");
  assert.equal(pickVoice([], "en"), null);
});

test("formatTextForSpeech normalises USD and ZiG amounts cleanly per language", () => {
  assert.equal(
    formatTextForSpeech("I can offer US$12.50 per pocket (ZiG 165.00).", "en"),
    "I can offer 12.50 US dollars per pocket (165.00 ZiG).",
  );
  assert.equal(
    formatTextForSpeech("Ndinopa US$8.50 pa20 × pocket kana ZiG 250.00.", "sn"),
    "Ndinopa 8.50 madhora eUS pa20 zvakapetwa pocket kana 250.00 ZiG.",
  );
  assert.equal(
    formatTextForSpeech("Nginganika US$10.00 kumbe ZiG 300.00.", "nd"),
    "Nginganika 10.00 amadola eUS kumbe 300.00 ZiG.",
  );
});

test("formatTextForSpeech handles Shona and Ndebele clitic-prefixed prices cleanly", () => {
  assert.equal(
    formatTextForSpeech("Mutengo paUS$ 8.50, pandinogona ndiUS$ 9.00.", "sn"),
    "Mutengo pa 8.50 madhora eUS, pandinogona ndi 9.00 madhora eUS.",
  );
  assert.equal(
    formatTextForSpeech("Ngingenelisa i-USD 8.50 kumbe ngeZiG 165.00.", "nd"),
    "Ngingenelisa i 8.50 amadola eUS kumbe nge 165.00 ZiG.",
  );
});

test("speak falls back utterance.lang to en-ZA when no voices exist for sn/nd", () => {
  const emptySynth = new FakeSynth([]);
  const c = createTtsController(emptySynth, makeUtterance);

  c.speak("m-sn", "Mangwanani", "sn");
  assert.equal(emptySynth.spoken[0].voice, null);
  assert.equal(emptySynth.spoken[0].lang, "en-ZA");

  c.speak("m-nd", "Sawubona", "nd");
  assert.equal(emptySynth.spoken[1].voice, null);
  assert.equal(emptySynth.spoken[1].lang, "en-ZA");

  // When a matching local voice IS available, use that voice and its lang tag
  const localSynth = new FakeSynth([
    { lang: "sn-ZW", name: "chiShona" },
    { lang: "nd-ZW", name: "isiNdebele" },
  ]);
  const c2 = createTtsController(localSynth, makeUtterance);
  c2.speak("m-sn-2", "Mangwanani", "sn");
  assert.equal(localSynth.spoken[0].voice?.lang, "sn-ZW");
  assert.equal(localSynth.spoken[0].lang, "sn-ZW");

  c2.speak("m-nd-2", "Sawubona", "nd");
  assert.equal(localSynth.spoken[1].voice?.lang, "nd-ZW");
  assert.equal(localSynth.spoken[1].lang, "nd-ZW");
});

test("speak sets speakingId, cancels previous speech, and clears on end/error", () => {
  const synth = new FakeSynth([{ lang: "en-ZA", name: "SA" }]);
  const c = createTtsController(synth, makeUtterance);
  const events = [];
  c.subscribe(() => events.push(c.getState().speakingId));

  c.speak("msg-1", "Fresh tomatoes at US$8.50", "en");
  assert.equal(c.getState().speakingId, "msg-1");
  assert.equal(synth.spoken.length, 1);
  assert.equal(synth.spoken[0].lang, "en-ZA");
  assert.equal(synth.spoken[0].text, "Fresh tomatoes at 8.50 US dollars");

  // Starting another message cancels the first and ignores its late onend
  const firstUtt = synth.spoken[0];
  c.speak("msg-2", "Second message", "sn");
  assert.equal(c.getState().speakingId, "msg-2");
  assert.equal(synth.cancelCount, 2);
  firstUtt.onend();
  assert.equal(c.getState().speakingId, "msg-2");

  // Completing the active utterance returns to idle
  synth.spoken[1].onend();
  assert.equal(c.getState().speakingId, null);
  assert.deepEqual(events, ["msg-1", "msg-2", null]);
});

test("toggle starts, stops the same id, and switches to another id", () => {
  const synth = new FakeSynth([{ lang: "zu-ZA", name: "Zulu" }]);
  const c = createTtsController(synth, makeUtterance);

  c.toggle("guide-1", "Sawubona", "nd");
  assert.equal(c.getState().speakingId, "guide-1");
  assert.equal(synth.spoken[0].lang, "zu-ZA");

  // Toggle same id stops
  c.toggle("guide-1", "Sawubona", "nd");
  assert.equal(c.getState().speakingId, null);

  // Toggle new id speaks
  c.toggle("guide-2", "Ngiyabonga", "nd");
  assert.equal(c.getState().speakingId, "guide-2");

  // Error also clears cleanly
  synth.spoken[1].onerror();
  assert.equal(c.getState().speakingId, null);
});
