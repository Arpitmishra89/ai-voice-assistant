import { useCallback } from 'react';
import { motion } from 'framer-motion';
import { Mic, MicOff, Loader2, Sparkles, Volume2 } from 'lucide-react';
import { Waveform } from '../Waveform/Waveform';
import { useTranslation } from '../../hooks/useTranslation';
import type { AgentState, ConnectionStatus } from '../../types/state';

interface MicButtonProps {
  isListening: boolean;
  isMuted: boolean;
  isSessionActive: boolean;
  connectionStatus: ConnectionStatus;
  agentState: AgentState;
  audioLevel: number;
  onClick: () => void;
}

export function MicButton({
  isListening,
  isMuted,
  isSessionActive,
  connectionStatus,
  agentState,
  audioLevel,
  onClick,
}: MicButtonProps) {
  const t = useTranslation();
  const isConnecting = connectionStatus === 'connecting' || connectionStatus === 'reconnecting';

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        onClick();
      }
    },
    [onClick],
  );

  const glowColor =
    agentState === 'speaking'
      ? '56, 189, 248'
      : agentState === 'thinking'
        ? '251, 191, 36'
        : isMuted && isSessionActive
          ? '148, 163, 184'
          : '139, 92, 246';

  const orbGradient =
    agentState === 'speaking'
      ? 'linear-gradient(135deg, rgb(14, 165, 233), rgb(20, 184, 166))'
      : agentState === 'thinking'
        ? 'linear-gradient(135deg, rgb(217, 119, 6), rgb(124, 58, 237))'
        : isMuted && isSessionActive
          ? 'linear-gradient(135deg, rgb(51, 65, 85), rgb(71, 85, 105))'
          : 'linear-gradient(135deg, rgb(109, 40, 217), rgb(192, 38, 211))';

  const glowIntensity = isListening || isSessionActive ? 0.55 + audioLevel * 0.45 : 0.2;
  const scale = isListening ? 1 + audioLevel * 0.05 : 1;

  const statusCaption = isConnecting
    ? t.connectingStatus
    : !isSessionActive
      ? t.tapToSpeak
      : isMuted
        ? t.mutedStatus
        : agentState === 'speaking'
          ? t.speakingStatus
          : agentState === 'thinking'
            ? t.thinkingStatus
            : t.listeningStatus;

  return (
    <div className="flex flex-col items-center gap-6">
      <div className="relative flex items-center justify-center py-4">
        <Waveform
          isActive={isListening || agentState === 'speaking' || agentState === 'thinking'}
          audioLevel={audioLevel}
          agentState={agentState}
        />

        {(isSessionActive || isConnecting) && (
          <motion.div
            aria-hidden="true"
            className="pointer-events-none absolute h-28 w-28 rounded-full sm:h-32 sm:w-32"
            style={{
              background: `conic-gradient(from 0deg, transparent 0deg, rgba(${glowColor}, 0.65) 90deg, transparent 180deg, rgba(${glowColor}, 0.35) 270deg, transparent 360deg)`,
              maskImage: 'radial-gradient(farthest-side, transparent calc(100% - 2px), #000 calc(100% - 1px))',
              WebkitMaskImage: 'radial-gradient(farthest-side, transparent calc(100% - 2px), #000 calc(100% - 1px))',
            }}
            animate={{ rotate: 360 }}
            transition={{ duration: isConnecting ? 1.4 : 4, repeat: Infinity, ease: 'linear' }}
          />
        )}

        <motion.button
          onClick={onClick}
          onKeyDown={handleKeyDown}
          role="button"
          tabIndex={0}
          aria-label={isSessionActive ? t.stop : t.start}
          aria-pressed={isSessionActive}
          className="relative z-10 flex h-24 w-24 cursor-pointer items-center justify-center rounded-full border border-white/15 bg-white/[0.04] backdrop-blur-xl outline-none sm:h-28 sm:w-28"
          animate={{
            scale,
            boxShadow:
              isListening || isSessionActive
                ? [
                    `0 0 ${24 + audioLevel * 32}px rgba(${glowColor}, ${glowIntensity * 0.8})`,
                    `0 0 ${38 + audioLevel * 42}px rgba(${glowColor}, ${glowIntensity})`,
                    `0 0 ${24 + audioLevel * 32}px rgba(${glowColor}, ${glowIntensity * 0.8})`,
                  ]
                : `0 0 28px rgba(${glowColor}, 0.25)`,
          }}
          transition={{
            scale: { duration: 0.18, ease: 'easeOut' },
            boxShadow: {
              duration: 1.8,
              repeat: Infinity,
              ease: 'easeInOut',
            },
          }}
          whileHover={{ scale: 1.05 }}
          whileTap={{ scale: 0.94 }}
        >
          <div
            className="absolute inset-2 rounded-full opacity-90 shadow-inner transition-all duration-500"
            style={{ background: orbGradient }}
          />
          <div
            aria-hidden="true"
            className="absolute inset-2 rounded-full bg-gradient-to-t from-transparent via-white/10 to-white/25"
          />

          <motion.div
            className="relative z-10 flex items-center justify-center"
            animate={{
              scale: agentState === 'speaking' ? [1, 1.08, 1] : 1,
            }}
            transition={{ duration: 0.9, repeat: agentState === 'speaking' ? Infinity : 0, ease: 'easeInOut' }}
          >
            {isConnecting ? (
              <Loader2 className="h-8 w-8 animate-spin text-white sm:h-9 sm:w-9" />
            ) : isMuted && isSessionActive ? (
              <MicOff className="h-8 w-8 text-white/80 sm:h-9 sm:w-9" />
            ) : agentState === 'speaking' ? (
              <Volume2 className="h-8 w-8 text-white sm:h-9 sm:w-9" />
            ) : agentState === 'thinking' ? (
              <Sparkles className="h-8 w-8 text-white sm:h-9 sm:w-9" />
            ) : (
              <Mic className="h-8 w-8 text-white sm:h-9 sm:w-9" />
            )}
          </motion.div>
        </motion.button>
      </div>

      <motion.div
        key={statusCaption}
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25 }}
        className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3.5 py-1 text-xs font-medium text-zinc-300 backdrop-blur-md"
      >
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            isConnecting
              ? 'animate-pulse bg-amber-400'
              : !isSessionActive
                ? 'bg-violet-400'
                : isMuted
                  ? 'bg-zinc-400'
                  : agentState === 'speaking'
                    ? 'animate-pulse bg-sky-400'
                    : agentState === 'thinking'
                      ? 'animate-pulse bg-amber-400'
                      : 'animate-pulse bg-emerald-400'
          }`}
        />
        <span>{statusCaption}</span>
      </motion.div>
    </div>
  );
}
