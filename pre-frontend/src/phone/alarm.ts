// The scam warning's sound: three short bursts and a long one, each two clashing notes.
// Deliberately not the emergency broadcast signal: never use 853 + 960 Hz or its data bursts here.
import { toPcm16 } from "../shared/pcm";

const LOW = [660, 700];
const HIGH = [1050, 1115];
const BEEPS = [
  { at: 0, long: 0.14, notes: LOW },
  { at: 0.22, long: 0.14, notes: LOW },
  { at: 0.44, long: 0.14, notes: LOW },
  { at: 0.66, long: 0.7, notes: HIGH },
];
const ROUND_S = 1.7;
const ROUNDS = 4; // about 7 s: long enough to notice, short enough to hear the caller again

export function schedule(ctx: BaseAudioContext) {
  const t0 = ctx.currentTime + 0.05;
  for (let round = 0; round < ROUNDS; round++) {
    for (const { at, long, notes } of BEEPS) {
      const start = t0 + round * ROUND_S + at;
      const volume = ctx.createGain();
      volume.gain.setValueAtTime(0, start);
      volume.gain.linearRampToValueAtTime(0.45, start + 0.01); // ramps, or it clicks
      volume.gain.setValueAtTime(0.45, start + long - 0.02);
      volume.gain.linearRampToValueAtTime(0, start + long);
      volume.connect(ctx.destination);
      for (const hz of notes) {
        const note = ctx.createOscillator();
        note.type = "square"; // its overtones carry on a small phone speaker
        note.frequency.value = hz;
        note.connect(volume);
        note.start(start);
        note.stop(start + long);
      }
    }
  }
}

/** Set by the Android app (src-tauri/android/Alarm.kt), which can choose where the sound goes. */
interface PhoneAlarm {
  play(pcm: string, rate: number, round: number, loud: boolean): void; // round: samples in one round
  stop(): void;
}
const RATE = 48_000;

async function playOn(phone: PhoneAlarm, loud: boolean, wanted: () => boolean) {
  const ctx = new OfflineAudioContext(1, RATE * ROUND_S * ROUNDS, RATE);
  schedule(ctx);
  const pcm = toPcm16((await ctx.startRendering()).getChannelData(0));
  let bytes = "";
  for (const b of new Uint8Array(pcm.buffer)) bytes += String.fromCharCode(b);
  if (wanted()) phone.play(btoa(bytes), RATE, RATE * ROUND_S, loud);
}

/**
 * Sounds the alarm once; returns what stops it. Loud: on the speaker. Otherwise only where the
 * subscriber hears it; a browser can't tell where that is, so there it stays silent.
 */
export function soundAlarm(loud: boolean): () => void {
  const phone = (window as { TraceOnAlarm?: PhoneAlarm }).TraceOnAlarm;
  if (phone) {
    let wanted = true;
    void playOn(phone, loud, () => wanted);
    return () => {
      wanted = false;
      phone.stop();
    };
  }
  if (!loud) return () => {};
  const ctx = new AudioContext(); // silent until the page was tapped once
  schedule(ctx);
  return () => void ctx.close();
}
