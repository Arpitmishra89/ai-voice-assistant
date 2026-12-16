import { useMemo } from 'react';
import { motion } from 'framer-motion';
import type { AgentState } from '../../types/state';

interface WaveformProps {
  isActive: boolean;
  audioLevel: number;
  agentState?: AgentState;
}

const RING_COUNT = 4;

function getRingRgba(agentState: AgentState, opacity: number): string {
  switch (agentState) {
    case 'speaking':
      return `rgba(56, 189, 248, ${opacity})`;
    case 'thinking':
      return `rgba(251, 191, 36, ${opacity})`;
    default:
      return `rgba(139, 92, 246, ${opacity})`;
  }
}

export function Waveform({ isActive, audioLevel, agentState = 'idle' }: WaveformProps) {
  const rings = useMemo(
    () =>
      Array.from({ length: RING_COUNT }, (_, i) => ({
        id: i,
        baseScale: 1 + (i + 1) * 0.28,
        baseOpacity: 0.24 - i * 0.045,
        delay: i * 0.16,
      })),
    [],
  );

  return (
    <div className="pointer-events-none absolute inset-0 flex items-center justify-center" aria-hidden="true">
      {rings.map((ring) => {
        const scale = isActive ? ring.baseScale + audioLevel * 0.55 : ring.baseScale;
        const opacity = isActive ? Math.min(0.7, ring.baseOpacity + audioLevel * 0.35) : ring.baseOpacity * 0.7;

        return (
          <motion.div
            key={ring.id}
            className="absolute rounded-full border"
            style={{
              width: 120,
              height: 120,
              borderColor: getRingRgba(agentState, opacity),
            }}
            animate={{
              scale: [scale, scale + 0.08, scale],
              opacity: [opacity, Math.min(0.85, opacity + 0.12), opacity],
            }}
            transition={{
              duration: isActive ? 1.6 + ring.id * 0.35 : 2.6 + ring.id * 0.5,
              repeat: Infinity,
              ease: 'easeInOut',
              delay: ring.delay,
            }}
          />
        );
      })}
    </div>
  );
}
