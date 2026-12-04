import { useEffect, useRef } from "react";

import { useReducedMotion } from "motion/react";

// A faint field of nodes joined by short links, drawn on a 2D canvas.
// The idea follows the tsparticles "links" preset and Magic UI Particles, but
// the code is written for this application: a few dozen nodes, one batched
// stroke per brightness level, about 30 frames per second, and no work at all
// while the tab is hidden or when the user asks for reduced motion.

type Node = { x: number; y: number; vx: number; vy: number; r: number };

const FRAME_MS = 1000 / 30;

export function NetworkField() {
  const ref = useRef<HTMLCanvasElement>(null);
  const reduceMotion = useReducedMotion();

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    let width = 0;
    let height = 0;
    let nodes: Node[] = [];
    let frame = 0;
    let last = 0;
    let running = !document.hidden;

    const linkDistance = () => Math.min(170, Math.max(110, width * 0.11));

    const draw = () => {
      ctx.clearRect(0, 0, width, height);
      const reach = linkDistance();
      const near: number[] = [];
      const far: number[] = [];
      for (let i = 0; i < nodes.length; i += 1) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j += 1) {
          const b = nodes[j];
          const dx = a.x - b.x;
          const dy = a.y - b.y;
          if (Math.abs(dx) > reach || Math.abs(dy) > reach) continue;
          const distance = Math.hypot(dx, dy);
          if (distance >= reach) continue;
          (distance < reach * 0.55 ? near : far).push(a.x, a.y, b.x, b.y);
        }
      }
      ctx.lineWidth = 1;
      ctx.strokeStyle = "rgba(120, 170, 255, 0.09)";
      ctx.beginPath();
      for (let i = 0; i < far.length; i += 4) {
        ctx.moveTo(far[i], far[i + 1]);
        ctx.lineTo(far[i + 2], far[i + 3]);
      }
      ctx.stroke();
      ctx.strokeStyle = "rgba(130, 185, 255, 0.2)";
      ctx.beginPath();
      for (let i = 0; i < near.length; i += 4) {
        ctx.moveTo(near[i], near[i + 1]);
        ctx.lineTo(near[i + 2], near[i + 3]);
      }
      ctx.stroke();

      ctx.fillStyle = "rgba(165, 208, 255, 0.55)";
      ctx.beginPath();
      for (const node of nodes) {
        ctx.moveTo(node.x + node.r, node.y);
        ctx.arc(node.x, node.y, node.r, 0, Math.PI * 2);
      }
      ctx.fill();
    };

    const resize = () => {
      const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      if (width === 0 || height === 0) return;
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      const count = width < 700 ? 18 : width < 1200 ? 30 : 42;
      nodes = Array.from({ length: count }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.24,
        vy: (Math.random() - 0.5) * 0.24,
        r: 0.8 + Math.random() * 1.1,
      }));
      draw();
    };

    const step = (now: number) => {
      frame = requestAnimationFrame(step);
      if (!running || now - last < FRAME_MS) return;
      last = now;
      for (const node of nodes) {
        node.x += node.vx;
        node.y += node.vy;
        if (node.x < 0 || node.x > width) node.vx *= -1;
        if (node.y < 0 || node.y > height) node.vy *= -1;
      }
      draw();
    };

    const onVisibility = () => {
      running = !document.hidden;
    };

    resize();
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", onVisibility);
    // With reduced motion the field is drawn once and then left alone.
    if (!reduceMotion) frame = requestAnimationFrame(step);

    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [reduceMotion]);

  return <canvas ref={ref} className="backdrop__network" />;
}
