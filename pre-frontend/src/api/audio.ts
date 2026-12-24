// Audio files -> what the server takes: 16 kHz mono PCM16.
export const RATE = 16_000;

export function toPcm16(samples: Float32Array): Int16Array {
  const out = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    out[i] = Math.round(s < 0 ? s * 0x8000 : s * 0x7fff);
  }
  return out;
}

/** Decode any file the browser can play (m4a, mp3, wav), downmix and resample to 16 kHz. */
export async function decodeFile(file: File): Promise<{ pcm: Int16Array; buffer: AudioBuffer }> {
  const ctx = new AudioContext();
  const buffer = await ctx.decodeAudioData(await file.arrayBuffer());
  await ctx.close();
  // a 1-channel offline context downmixes and resamples for us
  const off = new OfflineAudioContext(1, Math.ceil(buffer.duration * RATE), RATE);
  const src = off.createBufferSource();
  src.buffer = buffer;
  src.connect(off.destination);
  src.start();
  const mono = (await off.startRendering()).getChannelData(0);
  return { pcm: toPcm16(mono), buffer };
}
