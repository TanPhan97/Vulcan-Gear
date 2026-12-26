/** A video of the turning gears. Picture by picture, not as fast as the screen shows them: no frame is lost, however large it is. */
import type { Film } from "./viewer";

export interface Clip {
  seconds: number;
  fps: number;
  /** Turns of the input from the first picture to the last. */
  turns: number;
  /** The camera goes once around the gears. */
  around: boolean;
}

/** Of 256 colours the last one means "as in the picture before". */
const GIF_COLORS = 255;
/** Lets the window answer. Not setTimeout: browsers slow that down while the window is hidden. */
const pause = () => new Promise<void>((resolve) => {
  const { port1, port2 } = new MessageChannel();
  port1.onmessage = () => { port1.close(); resolve(); };
  port2.postMessage(0);
});

export const frames = (c: Clip) => Math.max(1, Math.round(c.seconds * c.fps));

/** Picture i. The one after the last is the first again, so that a loop does not stop for a moment. */
export function show(film: Film, c: Clip, i: number): void {
  const part = i / frames(c);
  film.frame(2 * Math.PI * c.turns * part, c.around ? 2 * Math.PI * part : 0);
}

/** `step` is told after every picture; false stops: the result is null. */
type Step = (done: number) => boolean;

export async function mp4(film: Film, c: Clip, step: Step): Promise<Uint8Array | null> {
  const { BufferTarget, CanvasSource, getFirstEncodableVideoCodec, Mp4OutputFormat, Output, QUALITY_HIGH } = await import("mediabunny");
  const { width, height } = film.canvas;
  // H.264 is what PowerPoint and every phone play; without it (some Linux browsers) the next best
  const codec = await getFirstEncodableVideoCodec(["avc", "vp9", "av1"], { width, height, quality: QUALITY_HIGH });
  if (!codec) throw new Error("This computer cannot encode a video of this size");
  const target = new BufferTarget();
  const output = new Output({ format: new Mp4OutputFormat({ fastStart: "in-memory" }), target });
  const source = new CanvasSource(film.canvas, { codec, quality: QUALITY_HIGH });
  output.addVideoTrack(source, { frameRate: c.fps });
  await output.start();
  try {
    for (let i = 0; i < frames(c); i++) {
      show(film, c, i);
      await source.add(i / c.fps, 1 / c.fps);
      if (!step(i + 1)) {
        await output.cancel();
        return null;
      }
      if (i % 4 === 3) await pause(); // the button to stop has to work
    }
    await output.finalize();
  } catch (e) {
    if (output.state !== "canceled" && output.state !== "finalized") await output.cancel().catch(() => undefined);
    throw e;
  }
  return new Uint8Array(target.buffer!);
}

export async function gif(film: Film, c: Clip, step: Step): Promise<Uint8Array | null> {
  const { applyPalette, GIFEncoder, quantize } = await import("gifenc");
  const { width, height } = film.canvas, paper = film.canvas.getContext("2d")!;
  const pixels = () => paper.getImageData(0, 0, width, height).data;
  const total = frames(c);
  // one palette for all pictures, from four of them: else the colours would flicker
  const looks = new Uint8ClampedArray(width * height * 4);
  for (let k = 0; k < 4; k++) {
    show(film, c, Math.floor((k * total) / 4));
    const seen = new Uint32Array(pixels().buffer);
    const mixed = new Uint32Array(looks.buffer);
    for (let i = k; i < seen.length; i += 4) mixed[i] = seen[i];
  }
  const palette = quantize(looks, GIF_COLORS);
  const out = GIFEncoder();
  let before: Uint8Array | null = null;
  for (let i = 0; i < total; i++) {
    show(film, c, i);
    const index = applyPalette(pixels(), palette), changed = index.slice();
    if (before) for (let q = 0; q < index.length; q++) if (index[q] === before[q]) changed[q] = GIF_COLORS;
    out.writeFrame(changed, width, height, {
      palette: i ? undefined : [...palette, ...Array.from({ length: GIF_COLORS + 1 - palette.length }, () => [0, 0, 0])],
      delay: 1000 / c.fps, repeat: 0, transparent: i > 0, transparentIndex: GIF_COLORS, dispose: 1,
    });
    before = index;
    if (!step(i + 1)) return null;
    await pause();
  }
  out.finish();
  return out.bytes();
}
