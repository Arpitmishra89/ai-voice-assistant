import { motion } from 'framer-motion';
import { Mic, MicOff, RotateCcw, Phone, PhoneOff } from 'lucide-react';
import { useTranslation } from '../../hooks/useTranslation';

interface AudioControlsProps {
  isListening: boolean;
  isMuted: boolean;
  sessionDuration: number;
  onToggleListening: () => void;
  onToggleMute: () => void;
  onReset: () => void;
}

function formatDuration(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
}

export function AudioControls({
  isListening,
  isMuted,
  sessionDuration,
  onToggleListening,
  onToggleMute,
  onReset,
}: AudioControlsProps) {
  const t = useTranslation();
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay: 0.2 }}
      className="inline-flex items-center justify-center gap-2.5 rounded-2xl border border-white/10 bg-[#0b0e1a]/75 p-2 shadow-xl backdrop-blur-xl"
    >
      <motion.button
        whileHover={{ scale: 1.05 }}
        whileTap={{ scale: 0.95 }}
        onClick={onToggleMute}
        disabled={!isListening}
        title={isMuted ? t.unmuteMic : t.muteMic}
        className={`flex h-10 w-10 items-center justify-center rounded-xl border transition-colors disabled:cursor-not-allowed disabled:opacity-30 ${
          isMuted && isListening
            ? 'border-amber-400/30 bg-amber-500/15 text-amber-300 hover:bg-amber-500/25'
            : 'border-white/10 bg-white/5 text-zinc-300 hover:bg-white/10 hover:text-white'
        }`}
        aria-label={isMuted ? t.unmuteMic : t.muteMic}
      >
        {isMuted ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
      </motion.button>

      <motion.button
        whileHover={{ scale: 1.03 }}
        whileTap={{ scale: 0.97 }}
        onClick={onToggleListening}
        className={`flex h-10 items-center gap-2 rounded-xl px-5 text-sm font-medium transition-all ${
          isListening
            ? 'border border-red-400/30 bg-red-500/20 text-red-300 hover:bg-red-500/30'
            : 'bg-gradient-to-r from-violet-600 to-fuchsia-600 text-white shadow-lg shadow-violet-900/40 hover:from-violet-500 hover:to-fuchsia-500'
        }`}
        aria-label={isListening ? t.stop : t.start}
      >
        {isListening ? <PhoneOff className="h-4 w-4" /> : <Phone className="h-4 w-4" />}
        {isListening ? t.stop : t.start}
      </motion.button>

      <motion.button
        whileHover={{ scale: 1.05 }}
        whileTap={{ scale: 0.95 }}
        onClick={onReset}
        title={t.resetSession}
        className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-white/5 text-zinc-300 transition-colors hover:bg-white/10 hover:text-white"
        aria-label={t.resetSession}
      >
        <RotateCcw className="h-4 w-4" />
      </motion.button>

      {isListening && (
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          className="flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/[0.04] px-3 py-2 font-mono text-xs text-zinc-300"
        >
          <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
          {formatDuration(sessionDuration)}
        </motion.div>
      )}
    </motion.div>
  );
}
