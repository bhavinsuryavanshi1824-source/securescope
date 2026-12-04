import { AuroraBackground } from "@nauverse/react-aurora-background";

// Aurora backdrop: @nauverse/react-aurora-background 2.0.1 by Albert Adler
// (TheNaubit/react-aurora-background), MIT License, Copyright (c) 2022
// Albert Adler | Naucode. Used through its npm package; see
// THIRD_PARTY_NOTICES.md.
//
// One small WebGL shader draws a few soft colour blobs at a low resolution
// (at most 256 px on the longest side) and at a capped frame rate. It stops
// while the tab is hidden, shows a still frame when the user asks for reduced
// motion, and falls back to matching CSS gradients without WebGL.

const smallScreen =
  typeof window !== "undefined" && window.matchMedia("(max-width: 767px)").matches;

export default function AuroraLayer() {
  return (
    <AuroraBackground
      className="backdrop__aurora"
      colors={["#0ea5e9", "#3b82f6", "#7c3aed", "#0891b2"]}
      numBubbles={smallScreen ? 3 : 4}
      animDuration={48}
      blurAmount="36vw"
      bgColor="#050814"
      fps={smallScreen ? 24 : 30}
      respectReducedMotion
    />
  );
}
