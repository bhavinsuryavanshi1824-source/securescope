import { Suspense, lazy } from "react";

import { CursorLight } from "./CursorLight";
import { NetworkField } from "./NetworkField";

// The WebGL aurora is the only heavy part of the background, so it is loaded
// on its own. Until it arrives (and if it never does) the static gradients in
// .backdrop__base are what the user sees.
const AuroraLayer = lazy(() => import("./AuroraLayer"));

// The single background system of the application. It is decorative, so the
// whole container is hidden from assistive technology and ignores the pointer.
export function Backdrop() {
  return (
    <div className="backdrop" aria-hidden="true">
      <div className="backdrop__base" />
      <Suspense fallback={null}>
        <AuroraLayer />
      </Suspense>
      <NetworkField />
      <div className="backdrop__grid" />
      <CursorLight />
      <div className="backdrop__vignette" />
    </div>
  );
}
