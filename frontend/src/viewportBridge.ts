import type { ViewName } from "./nav/camera";
import type { Film, FilmOptions } from "./viewer";

/** The 3D view, for menus and shortcuts; empty while it is not shown. */
export const viewport: {
  fit?: () => void;
  view?: (name: ViewName) => void;
  /** PNG as a data URL on white; `whole`: everything in the picture, else what is seen now. */
  picture?: (whole: boolean) => string;
  film?: (options: FilmOptions) => Film;
  /** Degrees of the input. */
  setAngle?: (degrees: number) => void;
  clearMeasure?: () => void;
} = {};
