import { motion } from 'framer-motion';
import { Settings, Sparkles } from 'lucide-react';
import { StatusIndicator } from '../StatusIndicator/StatusIndicator';
import type { ConnectionStatus, ListeningStatus } from '../../types/voice';
import { LanguageSelector } from '../LanguageSelector/LanguageSelector';

interface NavbarProps {
  connectionStatus: ConnectionStatus;
  listeningStatus: ListeningStatus;
  disableLanguageSwitch?: boolean;
  onSettingsClick?: () => void;
}

export function Navbar({
  connectionStatus,
  listeningStatus,
  disableLanguageSwitch = false,
  onSettingsClick,
}: NavbarProps) {
  return (
    <motion.nav
      initial={{ y: -20, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ duration: 0.5, ease: 'easeOut' }}
      className="fixed top-0 left-0 right-0 z-50 border-b border-white/10 bg-[#05070e]/70 backdrop-blur-xl"
    >
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl border border-violet-400/30 bg-gradient-to-br from-violet-600/80 to-fuchsia-600/80 shadow-md shadow-violet-950/50">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <div className="flex items-center gap-2">
            <span className="font-display text-sm font-semibold tracking-tight text-white">
              Voice Agent
            </span>
            {/* <span className="hidden rounded-full border border-violet-400/20 bg-violet-500/10 px-2 py-0.5 font-mono text-[10px] font-medium text-violet-300 sm:inline-flex">
              Priya AI
            </span> */}
          </div>
        </div>

        <div className="flex items-center gap-3 sm:gap-4">
          <StatusIndicator connectionStatus={connectionStatus} listeningStatus={listeningStatus} />
          <LanguageSelector disabled={disableLanguageSwitch} />
          {onSettingsClick && (
            <motion.button
              whileHover={{ scale: 1.05 }}
              whileTap={{ scale: 0.95 }}
              onClick={onSettingsClick}
              className="flex h-8 w-8 items-center justify-center rounded-lg text-zinc-400 transition-colors hover:bg-white/5 hover:text-white"
              aria-label="Settings"
            >
              <Settings className="h-4 w-4" />
            </motion.button>
          )}
        </div>
      </div>
    </motion.nav>
  );
}
