// Every sound is synthesized here, and nothing plays until someone touches the record.

let ctx, out;
function audio() {
  if (!ctx) {
    ctx = new AudioContext();
    out = ctx.createGain(); out.gain.value = 0.5;
    const limit = ctx.createDynamicsCompressor();
    out.connect(limit).connect(ctx.destination);
  }
  if (ctx.state === "suspended") ctx.resume();
  return ctx;
}

// A scratch: rough noise played faster, louder and brighter the faster the record is dragged.
export function createScratch() {
  let src, gain, band, quiet;
  return {
    start() {
      const a = audio();
      const buffer = a.createBuffer(1, a.sampleRate, a.sampleRate), d = buffer.getChannelData(0);
      let low = 0;
      for (let i = 0; i < d.length; i++) {
        low += (Math.random() * 2 - 1 - low) * 0.3;
        d[i] = low * (0.6 + 0.4 * Math.sin((i / a.sampleRate) * 2 * Math.PI * 55)) + 0.25 * Math.sin((i / a.sampleRate) * 2 * Math.PI * 220);
      }
      src = a.createBufferSource(); src.buffer = buffer; src.loop = true;
      band = a.createBiquadFilter(); band.type = "bandpass"; band.Q.value = 1.4;
      gain = a.createGain(); gain.gain.value = 0;
      src.connect(band).connect(gain).connect(out); src.start();
    },
    move(degreesPerMs) {
      if (!src) return;
      const v = Math.min(1, Math.abs(degreesPerMs) / 0.9), t = ctx.currentTime;
      src.playbackRate.setTargetAtTime(0.25 + v * 2.6, t, 0.012);
      band.frequency.setTargetAtTime(350 + v * 2600, t, 0.012);
      gain.gain.setTargetAtTime(v * 0.9, t, 0.012);
      clearTimeout(quiet);
      quiet = setTimeout(() => gain.gain.setTargetAtTime(0, ctx.currentTime, 0.02), 45);
    },
    stop() {
      clearTimeout(quiet);
      if (!src) return;
      gain.gain.setTargetAtTime(0, ctx.currentTime, 0.02);
      src.stop(ctx.currentTime + 0.15); src = null;
    },
  };
}

// Turn one pick's numbers into a loop. The numbers in order give the tone its colour, and sixteen
// groups of eight give the tune: the average picks the note, the spread decides how hard it's hit.
export function tuneOf(values) {
  const scale = [0, 3, 5, 7, 10, 12, 15, 17, 19, 22], size = values.length / 16;
  const groups = Array.from({ length: 16 }, (_, i) => values.slice(i * size, (i + 1) * size));
  const mean = groups.map((g) => g.reduce((a, v) => a + v, 0) / size);
  const spread = groups.map((g, i) => Math.sqrt(g.reduce((a, v) => a + (v - mean[i]) ** 2, 0) / size));
  const order = [...mean].sort((a, b) => a - b), loud = [...spread].sort((a, b) => a - b);
  return mean.map((m, i) => ({
    note: scale[Math.min(scale.length - 1, Math.floor((order.indexOf(m) / 16) * scale.length))],
    hit: loud.indexOf(spread[i]) / 15,          // 0 is the softest group. The softest few are rests.
  }));
}

export function playGroove(values, onEnd) {
  const a = audio(), steps = tuneOf(values), beat = 60 / 104 / 2, start = a.currentTime + 0.06;
  const real = new Float32Array(33), imag = new Float32Array(33);
  for (let h = 1; h <= 32; h++) { real[h] = values[h * 2] / h; imag[h] = (h === 1 ? 1 : values[h * 2 + 1]) / h; }
  const wave = a.createPeriodicWave(real, imag);
  const bus = a.createGain(), soft = a.createBiquadFilter(), echo = a.createDelay(1), back = a.createGain();
  soft.type = "lowpass"; soft.frequency.value = 2600; echo.delayTime.value = beat * 1.5; back.gain.value = 0.28;
  bus.connect(soft).connect(out); soft.connect(echo).connect(back).connect(echo); back.connect(out);
  const oscs = [];
  for (let loop = 0; loop < 2; loop++) steps.forEach(({ note, hit }, i) => {
    if (hit < 0.25) return;
    const t = start + (loop * 16 + i) * beat, o = a.createOscillator(), g = a.createGain();
    o.setPeriodicWave(wave); o.frequency.value = 110 * 2 ** (note / 12);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(0.18 + 0.3 * hit, t + 0.008);
    g.gain.exponentialRampToValueAtTime(0.001, t + beat * (1 + hit));
    o.connect(g).connect(bus); o.start(t); o.stop(t + beat * 2.2); oscs.push(o);
  });
  let over = false;
  const length = (32 * beat + 0.8) * 1000;
  const finish = () => {
    if (over) return;
    over = true; clearTimeout(timer);
    bus.gain.setTargetAtTime(0, a.currentTime, 0.03); back.gain.setTargetAtTime(0, a.currentTime, 0.08);
    oscs.forEach((o) => { try { o.stop(a.currentTime + 0.2); } catch { /* already stopped */ } });
    setTimeout(() => { soft.disconnect(); back.disconnect(); }, 600);
    onEnd();
  };
  const timer = setTimeout(finish, length);
  return { length, stop: finish };
}
