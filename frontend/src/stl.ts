/** Binary STL of a mesh, for slicers. Units are mm, as everywhere. */
export function stlOf(positions: Float32Array): Uint8Array {
  const count = Math.floor(positions.length / 9);
  const bytes = new Uint8Array(84 + count * 50), out = new DataView(bytes.buffer);
  bytes.set(new TextEncoder().encode("Vulcan Gear, mm")); // must not start with "solid": that means a text file
  out.setUint32(80, count, true);
  for (let i = 0; i < count; i++) {
    const p = positions.subarray(9 * i, 9 * i + 9), at = 84 + 50 * i;
    const [ux, uy, uz, vx, vy, vz] = [p[3] - p[0], p[4] - p[1], p[5] - p[2], p[6] - p[0], p[7] - p[1], p[8] - p[2]];
    const n = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx], size = Math.hypot(...n) || 1;
    n.forEach((v, k) => out.setFloat32(at + 4 * k, v / size, true));
    p.forEach((v, k) => out.setFloat32(at + 12 + 4 * k, v, true));
  }
  return bytes;
}

/** A data URL is the way in which every file of the window goes to the server. */
export function dataUrl(bytes: Uint8Array, type: string): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(reader.error ?? new Error("FileReader"));
    reader.readAsDataURL(new Blob([bytes as Uint8Array<ArrayBuffer>], { type }));
  });
}
