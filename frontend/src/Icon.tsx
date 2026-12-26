import type { SVGProps } from "react";

const BOX = "M12 3l8 4.500v9L12 21l-8-4.500v-9z";
const CUBE = `${BOX}M12 12l8-4.500M12 12v9M12 12L4 7.500`;
/** The corner that is away from the eye. */
const BACK = `${BOX}M12 12l8 4.500M12 12V3M12 12l-8 4.500`;
const TOP = "M12 3l8 4.500L12 12L4 7.500z", LEFT = "M4 7.500l8 4.500v9l-8-4.500z", RIGHT = "M20 7.500l-8 4.500v9l8-4.500z";

/** Line icons on a 24 px grid, as in Vulcan Studio. */
const PATHS = {
  new: "M6 3h8l5 5v13H6zM14 3v5h5M12.5 11v6M9.5 14h6",
  open: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  save: "M5 3h11l5 5v13H5zM7 3v6h9V3M8 21v-7h8v7",
  undo: "M9 5L4 10l5 5M4 10h10a6 6 0 0 1 0 12h-3",
  redo: "M15 5l5 5-5 5M20 10H10a6 6 0 0 0 0 12h3",
  solidworks: "M12 3l8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12L4 7.5",
  play: "M7 4l12 8-12 8z",
  pause: "M8 5v14M16 5v14",
  single: "M12 5a7 7 0 1 0 0 14a7 7 0 0 0 0-14M12 10a2 2 0 1 0 0 4a2 2 0 0 0 0-4M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2",
  external: "M8 7a5 5 0 1 0 0 10a5 5 0 0 0 0-10M17.5 8.5a3.5 3.5 0 1 0 0 7a3.5 3.5 0 0 0 0-7M8 11v2M7 12h2M17.5 11.5v1",
  internal: "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M12 6a6 6 0 1 0 0 12a6 6 0 0 0 0-12M9.500 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6",
  rack: "M12 3a5 5 0 1 0 0 10a5 5 0 0 0 0-10M12 7v2M2 21v-4h2l1-2h2l1 2h2l1-2h2l1 2h2l1-2h2l1 2h2v4z",
  planetary: "M12 2.500a9.500 9.500 0 1 0 0 19a9.500 9.500 0 0 0 0-19M12 9.500a2.500 2.500 0 1 0 0 5a2.500 2.500 0 0 0 0-5M12 4.500a2.500 2.500 0 1 0 0 5a2.500 2.500 0 0 0 0-5M7.670 12a2.500 2.500 0 1 0 0 5a2.500 2.500 0 0 0 0-5M16.330 12a2.500 2.500 0 1 0 0 5a2.500 2.500 0 0 0 0-5",
  train: "M6 4a4 4 0 1 0 0 8a4 4 0 0 0 0-8M13 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6M18.500 13a3.500 3.500 0 1 0 0 7a3.500 3.500 0 0 0 0-7M6 7.500v1M13 11.500v1M18.500 16v1",
  worm: "M12 11a5 5 0 1 0 0 10a5 5 0 0 0 0-10M12 15v2M2 4h20v5H2zM6 4L4 9M10 4L8 9M14 4l-2 5M18 4l-2 5M22 4l-2 5",
  bevel: "M4 20h12l-3-7H7zM16 20l5-6V6l-5-3v0l-3 10M7 20l1.500-7M13 20l-1.500-7M10 13V9M16 8h3",
  belt: "M6.2 8L15.4 5.100A7 7 0 1 1 15.4 18.900L6.2 16A4.200 4.200 0 0 1 6.200 8zM7 10.700a1.300 1.300 0 1 0 0 2.600a1.300 1.300 0 0 0 0-2.600M16.500 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6",
  chain: "M7 8.500h10a3.500 3.500 0 0 1 0 7H7a3.500 3.500 0 0 1 0-7M7 10.700a1.300 1.300 0 1 0 0 2.600a1.300 1.300 0 0 0 0-2.600M17 10.700a1.300 1.300 0 1 0 0 2.600a1.300 1.300 0 0 0 0-2.600M1 9.200h2.500M1 14.800h2.500M20.500 9.200H23M20.500 14.800H23",
  spline: "M12 2.500a9.500 9.500 0 1 0 0 19a9.500 9.500 0 0 0 0-19M10.76 7.16L10.90 5.09L13.10 5.09L13.24 7.16L14.55 7.70L16.11 6.34L17.66 7.89L16.30 9.45L16.84 10.76L18.91 10.90L18.91 13.10L16.84 13.24L16.30 14.55L17.66 16.11L16.11 17.66L14.55 16.30L13.24 16.84L13.10 18.91L10.90 18.91L10.76 16.84L9.45 16.30L7.89 17.66L6.34 16.11L7.70 14.55L7.16 13.24L5.09 13.10L5.09 10.90L7.16 10.76L7.70 9.45L6.34 7.89L7.89 6.34L9.45 7.70z",
  drawing: "M4 3h16v18H4zM8 14h8M8 12v4M16 12v4M12 6a2.500 2.500 0 1 0 0 5a2.500 2.500 0 0 0 0-5M13 21v-3h7",
  report: "M6 3h8l5 5v13H6zM14 3v5h5M9 13h1.500l1.500 4l2-7h2.500",
  stl: "M12 3l9 16H3zM12 3v10M12 13l9 6M12 13l-9 6",
  sheet: "M4 4h16v16H4zM4 9h16M4 14.500h16M10 4v16",
  handbook: "M12 6.500C10 4.800 7 4.300 3 4.500v14c4-.2 7 .3 9 2c2-1.700 5-2.200 9-2v-14c-4-.2-7 .3-9 2zM12 6.500v14M6 8.500h3M6 12h3M15 8.500h3M15 12h3",
  iso: CUBE,
  fit: "M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M9 9h6v6H9z",
  ortho: "M4 8h12v12H4zM8 4h12v12M4 8l4-4M16 8l4-4M16 20l4-4",
  persp: "M4 7h13v13H4zM9 4h9v9M4 7l5-3M17 7l1-3M17 20l1-7",
  grid: "M4 4h16v16H4zM4 9.300h16M4 14.700h16M9.300 4v16M14.700 4v16",
  circles: "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8M12 1v5M12 11v2M12 18v5M1 12h5M11 12h2M18 12h5",
  camera: "M4 7h3l2-3h6l2 3h3v12H4zM12 9.500a3.500 3.500 0 1 0 0 7a3.500 3.500 0 0 0 0-7",
  video: "M3 6h12v12H3zM15 10.500l6-3.500v10l-6-3.500",
  caliper: "M3 4h18v4H3zM5 8v9l3-3V8M13 8v6l3 3V8M7 4v2M10 4v2M13 4v2M16 4v2M19 4v2",
  hand: "M8 12V6a1.500 1.500 0 0 1 3 0v5V4.500a1.500 1.500 0 0 1 3 0V11V6a1.500 1.500 0 0 1 3 0v8a7 7 0 0 1-7 7c-3 0-4-2-6-5.500a1.500 1.500 0 0 1 2.500-1.500L8 15.500z",
  move: "M12 3v18M3 12h18M9 6l3-3l3 3M9 18l3 3l3-3M6 9l-3 3l3 3M18 9l3 3l-3 3",
  measure: "M3 15L15 3l6 6L9 21zM7 11l2 2M10 8l3 3M13 5l2 2",
  section: "M12 2v20M12 6H5v12h7M15 6h2M19.500 6v2M19.500 11v2M19.500 16v2M17 18h-2",
  flip: "M12 3v18M9 7L4 17h5zM15 7l5 10h-5z",
  explode: "M9.500 9.500h5v5h-5zM7 7L3 3M3 6V3h3M17 7l4-4M18 3h3v3M7 17l-4 4M3 18v3h3M17 17l4 4M21 18v3h-3",
  ghost: "M8.500 5a6 6 0 1 0 0 12a6 6 0 0 0 0-12M15.500 7h.01M19 8.500h.01M21.300 12h.01M20.500 16h.01M17 18.600h.01M13 18.800h.01",
  eye: "M2 12c3-5 6.500-7 10-7s7 2 10 7c-3 5-6.500 7-10 7s-7-2-10-7M12 9a3 3 0 1 0 0 6a3 3 0 0 0 0-6",
  saveas: "M12 21H5V3h11l5 5v3M7 3v6h9V3M8 21v-7h4M20.500 12.500l2 2L16 21h-2v-2z",
  history: "M4 5v5h5M4.500 10a8 8 0 1 1-.5 4M12 8v4.500l3 2",
  settings: "M12 8.500a3.500 3.500 0 1 0 0 7a3.500 3.500 0 0 0 0-7M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2",
  theme: "M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500z",
  keys: "M2 6h20v12H2zM6 10h.01M10 10h.01M14 10h.01M18 10h.01M7 14h10",
  about: "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M12 11v5M12 7.800h.01",
  exit: "M14 4H5v16h9M10 12h11M17 8l4 4l-4 4",
  front: CUBE, back: BACK, left: BACK, right: CUBE, top: CUBE, bottom: BACK,
  edges: CUBE,
  shaded: "",
  hidden: CUBE,
  wire: `${CUBE}${BACK.slice(BOX.length)}`,
} as const;

/** Faces that are filled: the side that a view shows, the shading of a style. */
const FACES: Partial<Record<keyof typeof PATHS, [string, number][]>> = {
  front: [[LEFT, 0.75]], right: [[RIGHT, 0.75]], top: [[TOP, 0.75]],
  back: [["M20 7.500v9L12 12V3z", 0.75]], left: [["M4 7.500v9l8-4.500V3z", 0.75]], bottom: [["M4 16.500l8-4.500l8 4.500l-8 4.500z", 0.75]],
  edges: [[TOP, 0.2], [LEFT, 0.4], [RIGHT, 0.6]],
  shaded: [[TOP, 0.4], [LEFT, 0.65], [RIGHT, 0.95]],
};

export type IconName = keyof typeof PATHS;

export default function Icon({ name, size = 16, ...rest }: { name: IconName; size?: number } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...rest}
    >
      {FACES[name]?.map(([d, opacity]) => <path key={d} d={d} fill="currentColor" stroke="none" opacity={opacity} />)}
      <path d={PATHS[name]} />
    </svg>
  );
}
