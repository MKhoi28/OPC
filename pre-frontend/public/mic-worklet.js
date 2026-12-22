// Collects microphone samples into frames of about 0.1 s for stream.ts.
class Mic extends AudioWorkletProcessor {
  frame = new Float32Array(4096);
  filled = 0;

  process([input]) {
    for (const sample of input[0] ?? []) {
      this.frame[this.filled++] = sample;
      if (this.filled === this.frame.length) {
        this.port.postMessage(this.frame);
        this.filled = 0;
      }
    }
    return true;
  }
}
registerProcessor("mic", Mic);
