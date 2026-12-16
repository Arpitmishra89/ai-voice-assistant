import { useEffect, useRef } from 'react';
import type { AgentState } from '../../types/state';

interface ConstellationBackgroundProps {
  audioLevel: number;
  agentState: AgentState;
  isActive: boolean;
}

interface StarNode {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  baseAlpha: number;
  twinkleOffset: number;
}

function getPalette(agentState: AgentState): { nodeRgb: string; lineRgb: string } {
  switch (agentState) {
    case 'speaking':
      return { nodeRgb: '56, 189, 248', lineRgb: '45, 212, 191' }; // sky / teal
    case 'thinking':
      return { nodeRgb: '251, 191, 36', lineRgb: '167, 139, 250' }; // amber / violet
    default:
      return { nodeRgb: '167, 139, 250', lineRgb: '129, 140, 248' }; // violet / indigo
  }
}

export function ConstellationBackground({
  audioLevel,
  agentState,
  isActive,
}: ConstellationBackgroundProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const stateRef = useRef({ audioLevel, agentState, isActive });
  stateRef.current = { audioLevel, agentState, isActive };

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const pointer = { x: -9999, y: -9999, active: false };

    let width = window.innerWidth;
    let height = window.innerHeight;
    let nodes: StarNode[] = [];
    let rafId = 0;

    const createNodes = (w: number, h: number): StarNode[] => {
      const count = Math.min(90, Math.max(42, Math.floor((w * h) / 18000)));
      return Array.from({ length: count }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.28,
        vy: (Math.random() - 0.5) * 0.28,
        radius: 0.9 + Math.random() * 1.6,
        baseAlpha: 0.28 + Math.random() * 0.52,
        twinkleOffset: Math.random() * Math.PI * 2,
      }));
    };

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      nodes = createNodes(width, height);
    };

    const onPointerMove = (e: PointerEvent) => {
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      pointer.active = true;
    };

    const onPointerLeave = () => {
      pointer.active = false;
    };

    resize();
    window.addEventListener('resize', resize);
    window.addEventListener('pointermove', onPointerMove, { passive: true });
    window.addEventListener('pointerleave', onPointerLeave);

    const drawFrame = (timeMs: number) => {
      const { audioLevel: level, agentState: currentAgentState, isActive: active } = stateRef.current;
      const { nodeRgb, lineRgb } = getPalette(currentAgentState);
      const energy = active ? Math.min(1, level * 1.4) : 0;
      const speedFactor = 1 + energy * 1.6;
      const maxDist = width < 640 ? 110 : 145;
      const pointerDist = 175;
      const t = timeMs * 0.0012;

      ctx.clearRect(0, 0, width, height);

      for (let i = 0; i < nodes.length; i++) {
        const node = nodes[i]!;
        if (!prefersReducedMotion) {
          node.x += node.vx * speedFactor;
          node.y += node.vy * speedFactor;

          if (node.x < -20) node.x = width + 20;
          else if (node.x > width + 20) node.x = -20;
          if (node.y < -20) node.y = height + 20;
          else if (node.y > height + 20) node.y = -20;
        }

        const twinkle = prefersReducedMotion ? 1 : 0.78 + 0.22 * Math.sin(t + node.twinkleOffset);
        const alpha = Math.min(1, (node.baseAlpha + energy * 0.25) * twinkle);

        ctx.beginPath();
        ctx.arc(node.x, node.y, node.radius + energy * 0.6, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${nodeRgb}, ${alpha})`;
        ctx.fill();

        if (pointer.active) {
          const dxp = pointer.x - node.x;
          const dyp = pointer.y - node.y;
          const distP = Math.hypot(dxp, dyp);
          if (distP < pointerDist) {
            const lineAlpha = (1 - distP / pointerDist) * (0.34 + energy * 0.2);
            ctx.beginPath();
            ctx.moveTo(node.x, node.y);
            ctx.lineTo(pointer.x, pointer.y);
            ctx.strokeStyle = `rgba(${lineRgb}, ${lineAlpha})`;
            ctx.lineWidth = 0.85;
            ctx.stroke();
          }
        }

        for (let j = i + 1; j < nodes.length; j++) {
          const other = nodes[j]!;
          const dx = node.x - other.x;
          const dy = node.y - other.y;
          const dist = Math.hypot(dx, dy);

          if (dist < maxDist) {
            const lineAlpha = (1 - dist / maxDist) * (0.16 + energy * 0.16);
            ctx.beginPath();
            ctx.moveTo(node.x, node.y);
            ctx.lineTo(other.x, other.y);
            ctx.strokeStyle = `rgba(${lineRgb}, ${lineAlpha})`;
            ctx.lineWidth = 0.7;
            ctx.stroke();
          }
        }
      }

      if (!prefersReducedMotion) {
        rafId = requestAnimationFrame(drawFrame);
      }
    };

    if (prefersReducedMotion) {
      drawFrame(0);
    } else {
      rafId = requestAnimationFrame(drawFrame);
    }

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
      window.removeEventListener('pointermove', onPointerMove);
      window.removeEventListener('pointerleave', onPointerLeave);
    };
  }, []);

  return (
    <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden" aria-hidden="true">
      <div
        className="absolute inset-0"
        style={{
          background:
            'radial-gradient(ellipse 80% 55% at 50% -10%, rgba(109, 40, 217, 0.22), transparent 70%), radial-gradient(ellipse 60% 45% at 85% 85%, rgba(14, 165, 233, 0.10), transparent 70%), radial-gradient(ellipse 55% 45% at 15% 80%, rgba(168, 85, 247, 0.10), transparent 70%), #05070e',
        }}
      />
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />
    </div>
  );
}

