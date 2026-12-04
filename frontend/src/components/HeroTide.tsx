"use client";

import { useEffect, useRef } from "react";

/**
 * The home hero's background: a calm sea of contour lines in perspective, swelling slowly, with
 * the Landfall sun rising on the horizon and its reflection glittering on the water. The pointer
 * lifts the swell a little where it passes.
 *
 * Layout-aware: the horizon and sun sit on top of the element marked `data-tide-anchor` (the
 * "Today on Landfall" card), so on every screen size the sun rises just above it and the water
 * stays clear of the headline. Theme-aware: colours come from the CSS tokens (--fg, --accent) and
 * follow light/dark switches.
 *
 * Cheap by design, so it never slows the page: it starts only once the browser is idle, draws on
 * one 2D canvas (no libraries), caps at 30 fps and 1.5x pixel density, and stops while the hero is
 * off-screen or the tab is hidden. With reduced motion it paints one still frame.
 */

const FRAME_MS = 1000 / 30;
const MAX_DPR = 1.5;
const STEP = 8; // px between sampled points along a line

type Colors = { ink: string; accent: string; boost: number };

function readColors(): Colors {
  const s = getComputedStyle(document.documentElement);
  const bg = s.getPropertyValue("--bg").trim() || "#f6f4ee";
  const n = parseInt(bg.replace("#", "").slice(0, 6), 16);
  const luminance = (0.2126 * ((n >> 16) & 255) + 0.7152 * ((n >> 8) & 255) + 0.0722 * (n & 255)) / 255;
  return {
    ink: s.getPropertyValue("--fg").trim() || "#15171a",
    accent: s.getPropertyValue("--accent").trim() || "#0e5a47",
    boost: luminance < 0.4 ? 1.7 : 1, // thin light lines need more presence on a dark page
  };
}

/** "#0e5a47" + alpha -> "rgba(14, 90, 71, a)" */
function rgba(hex: string, a: number): string {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${Math.max(0, Math.min(1, a)).toFixed(3)})`;
}

export function HeroTide() {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

    let w = 0, h = 0, horizon = 0, sunX = 0, sunR = 60, compact = false;
    let colors = readColors();
    let visible = true;
    let raf = 0, last = 0, start = 0;
    const pointer = { x: -1e4, y: -1e4, tx: -1e4, ty: -1e4 };

    function layout() {
      const box = canvas!.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, MAX_DPR);
      w = box.width;
      h = box.height;
      canvas!.width = Math.round(w * dpr);
      canvas!.height = Math.round(h * dpr);
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
      compact = w < 768;
      const anchor = canvas!.parentElement?.querySelector<HTMLElement>("[data-tide-anchor]");
      const a = anchor?.getBoundingClientRect();
      if (a && a.width > 0) {
        horizon = a.top - box.top - 4;
        sunX = a.left - box.left + a.width * (compact ? 0.78 : 0.5);
      } else {
        horizon = h * 0.55;
        sunX = w * 0.8;
      }
      sunR = Math.max(40, Math.min(104, w * 0.068));
    }

    function draw(time: number) {
      const t = time / 1000;
      ctx!.clearRect(0, 0, w, h);
      pointer.x += (pointer.tx - pointer.x) * 0.08;
      pointer.y += (pointer.ty - pointer.y) * 0.08;
      const { ink, accent, boost } = colors;
      const depth = Math.max(40, h - horizon + 24);
      const lines = Math.round(Math.max(12, Math.min(34, depth / 13)));
      const rise = Math.sin(t * 0.09) * 5;

      // The sun on the horizon, with slow breathing halos.
      const sy = horizon + rise;
      for (let k = 3; k >= 1; k--) {
        const r = sunR * (1 + k * 0.3) + Math.sin(t * 0.6 + k) * 2;
        ctx!.strokeStyle = rgba(accent, 0.07 * (4 - k) * (compact ? 0.8 : 1) * boost);
        ctx!.lineWidth = 1;
        ctx!.beginPath();
        ctx!.arc(sunX, sy, r, Math.PI, 2 * Math.PI);
        ctx!.stroke();
      }
      ctx!.fillStyle = rgba(accent, 0.07 * boost);
      ctx!.beginPath();
      ctx!.arc(sunX, sy, sunR, Math.PI, 2 * Math.PI);
      ctx!.fill();
      ctx!.strokeStyle = rgba(accent, 0.8);
      ctx!.lineWidth = 1.8;
      ctx!.stroke();

      // The sea: lines in perspective, denser near the horizon. Two strokes per line keep it
      // cheap: the line itself (a horizontal gradient calms it behind the headline column), then
      // the sun's reflection as shimmering dashes on top.
      const calm = ctx!.createLinearGradient(0, 0, w, 0);
      if (compact) {
        calm.addColorStop(0, rgba(ink, 0.75));
        calm.addColorStop(1, rgba(ink, 0.75));
      } else {
        calm.addColorStop(0, rgba(ink, 0.42));
        calm.addColorStop(0.34, rgba(ink, 0.45));
        calm.addColorStop(0.62, rgba(ink, 1));
        calm.addColorStop(1, rgba(ink, 1));
      }
      const xs: number[] = [];
      const ys: number[] = [];
      for (let i = 0; i < lines; i++) {
        const p = (i + 1) / lines; // 0 at the horizon, 1 nearest the viewer
        const y0 = horizon + depth * Math.pow(p, 1.75);
        const amp = 1 + 8.5 * p;
        const fade = Math.min(1, Math.max(0, (h - y0) / 70));
        const k1 = 0.011 / (0.55 + p);
        const k2 = 0.027 / (0.7 + p);
        xs.length = 0;
        ys.length = 0;
        for (let x = -STEP; x <= w + STEP; x += STEP) {
          let y =
            y0 +
            amp * (0.62 * Math.sin(x * k1 + t * 0.7 + i * 0.7) + 0.38 * Math.sin(x * k2 - t * 1.0 + i * 1.3)) +
            4 * p * Math.sin(t * 0.4 + x * 0.0021);
          const dx = x - pointer.x, dy = y - pointer.y;
          y -= 9 * p * Math.exp(-(dx * dx + dy * dy) / (2 * 90 * 90));
          xs.push(x);
          ys.push(y);
        }

        ctx!.setLineDash([]);
        ctx!.globalAlpha = Math.min(1, (0.07 + 0.2 * p) * fade * boost);
        ctx!.strokeStyle = calm;
        ctx!.lineWidth = 0.8 + p * 0.35;
        ctx!.beginPath();
        ctx!.moveTo(xs[0], ys[0]);
        for (let j = 1; j < xs.length; j++) ctx!.lineTo(xs[j], ys[j]);
        ctx!.stroke();

        const half = sunR * (0.9 + p * 1.1);
        const glow = ctx!.createLinearGradient(sunX - half, 0, sunX + half, 0);
        glow.addColorStop(0, rgba(accent, 0));
        glow.addColorStop(0.5, rgba(accent, 0.75));
        glow.addColorStop(1, rgba(accent, 0));
        ctx!.globalAlpha = (0.5 + 0.5 * p) * fade;
        ctx!.strokeStyle = glow;
        ctx!.lineWidth = 1.3 + p * 0.7;
        ctx!.setLineDash([3 + p * 9, 4 + p * 6]);
        ctx!.lineDashOffset = -t * (10 + 14 * p) + i * 7;
        ctx!.beginPath();
        let open = false;
        for (let j = 0; j < xs.length; j++) {
          if (Math.abs(xs[j] - sunX) > half) continue;
          if (open) ctx!.lineTo(xs[j], ys[j]);
          else {
            ctx!.moveTo(xs[j], ys[j]);
            open = true;
          }
        }
        ctx!.stroke();
      }
      ctx!.setLineDash([]);
      ctx!.globalAlpha = 1;
    }

    function frame(now: number) {
      raf = 0;
      if (!visible || document.hidden) return;
      if (now - last >= FRAME_MS) {
        last = now;
        draw(now - start);
      }
      raf = requestAnimationFrame(frame);
    }

    function play() {
      if (reduced.matches) {
        draw(12_000); // one calm still frame
        return;
      }
      if (!raf && visible && !document.hidden) raf = requestAnimationFrame(frame);
    }

    function stop() {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
    }

    const resize = new ResizeObserver(() => {
      layout();
      if (reduced.matches || !raf) draw(performance.now() - start);
    });
    const seen = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) play();
      else stop();
    });
    const themed = new MutationObserver(() => (colors = readColors()));
    const scheme = window.matchMedia("(prefers-color-scheme: dark)");
    const onScheme = () => (colors = readColors());
    const onVisibility = () => (document.hidden ? stop() : play());
    const onMotion = () => {
      stop();
      play();
    };
    const onPointer = (e: PointerEvent) => {
      const box = canvas.getBoundingClientRect();
      pointer.tx = e.clientX - box.left;
      pointer.ty = e.clientY - box.top;
    };
    const onLeave = () => {
      pointer.tx = -1e4;
      pointer.ty = -1e4;
    };

    // Start once the page has settled, so the animation never competes with loading.
    const begin = () => {
      layout();
      start = performance.now();
      resize.observe(canvas);
      seen.observe(canvas);
      themed.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
      scheme.addEventListener("change", onScheme);
      reduced.addEventListener("change", onMotion);
      document.addEventListener("visibilitychange", onVisibility);
      canvas.parentElement?.addEventListener("pointermove", onPointer, { passive: true });
      canvas.parentElement?.addEventListener("pointerleave", onLeave);
      canvas.style.opacity = "1";
      play();
    };
    const idle = window.requestIdleCallback
      ? window.requestIdleCallback(begin, { timeout: 1500 })
      : window.setTimeout(begin, 300);

    return () => {
      if (window.cancelIdleCallback) window.cancelIdleCallback(idle as number);
      else window.clearTimeout(idle as number);
      stop();
      resize.disconnect();
      seen.disconnect();
      themed.disconnect();
      scheme.removeEventListener("change", onScheme);
      reduced.removeEventListener("change", onMotion);
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.parentElement?.removeEventListener("pointermove", onPointer);
      canvas.parentElement?.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 h-full w-full opacity-0 transition-opacity duration-[1400ms] ease-out"
    />
  );
}
