import { useState, useCallback, useEffect, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Navbar } from "./components/Navbar/Navbar";
import { MicButton } from "./components/MicButton/MicButton";
import { ConversationPanel } from "./components/ConversationPanel/ConversationPanel";
import { AudioControls } from "./components/AudioControls/AudioControls";
import { ErrorToast } from "./components/ErrorToast/ErrorToast";
import { ConstellationBackground } from "./components/ConstellationBackground/ConstellationBackground";
import { useMicrophone } from "./hooks/useMicrophone";
import { useLiveKit } from "./hooks/useLiveKit";
import { useAgentState } from "./hooks/useAgentState";
import { useConversation } from "./hooks/useConversation";
import { useLanguage } from "./context/LanguageContext";
import { useTranslation } from "./hooks/useTranslation";
import type { ListeningStatus } from "./types/voice";

const TECH_STACK = [
  "LiveKit WebRTC",
  "Deepgram Nova-2",
  "Groq LLM",
  "Sarvam TTS",
  "AWS Lambda & DynamoDB",
];

function App() {
  const conversation = useConversation();
  const agentStateHook = useAgentState();
  const { language } = useLanguage();
  const t = useTranslation();

  const [localError, setLocalError] = useState<string | null>(null);

  const onDataEvent = useCallback(
    (event: { type: string; content?: string; state?: string; is_final?: boolean }) => {
      switch (event.type) {
        case "user_message":
          if (event.content) {
            conversation.updateOrAddUserMessage(event.content, event.is_final !== false);
          }
          break;
        case "assistant_message":
          if (event.content) {
            conversation.updateOrAddAssistantMessage(event.content, event.is_final !== false);
          }
          break;
        case "agent_state":
          if (event.state) {
            agentStateHook.setFromString(event.state);
          }
          break;
      }
    },
    [conversation, agentStateHook],
  );

  const livekit = useLiveKit(onDataEvent);

  // Use LiveKit's local audio track for mic visualization (avoids dual getUserMedia)
  const audio = useMicrophone(livekit.localAudioTrack);

  const [isMuted, setIsMuted] = useState(false);
  const mutedRef = useRef(false);
  const [sessionDuration, setSessionDuration] = useState(0);
  const sessionStartRef = useRef<number | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const isSessionActive =
    livekit.connectionStatus === "connected" ||
    livekit.connectionStatus === "reconnecting";

  const displayError = localError || livekit.error;

  const startSession = useCallback(async () => {
    setLocalError(null);
    livekit.clearError();
    setIsMuted(false);
    mutedRef.current = false;
    try {
      await livekit.connect(language);
      try {
        await livekit.setMicEnabled(true);
      } catch (micErr) {
        await livekit.disconnect();
        throw micErr;
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to start session";
      setLocalError(msg);
      return;
    }
  }, [livekit, language]);

  const stopSession = useCallback(async () => {
    try {
      await livekit.setMicEnabled(false);
    } catch {
      // Proceed with room disconnect even if mic cleanup fails
    }
    await livekit.disconnect();
    setIsMuted(false);
    mutedRef.current = false;
    agentStateHook.reset();
  }, [livekit, agentStateHook]);

  const resetSession = useCallback(async () => {
    await stopSession();
    conversation.clear();
    setSessionDuration(0);
    setLocalError(null);
    livekit.clearError();
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    sessionStartRef.current = null;
  }, [stopSession, conversation, livekit]);

  const handleMicClick = useCallback(async () => {
    if (isSessionActive) {
      await stopSession();
    } else {
      await startSession();
    }
  }, [isSessionActive, startSession, stopSession]);

  const toggleMute = useCallback(async () => {
    if (!isSessionActive) return;
    const nextMuted = !mutedRef.current;
    try {
      await livekit.setMicEnabled(!nextMuted);
      mutedRef.current = nextMuted;
      setIsMuted(nextMuted);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to toggle microphone";
      setLocalError(msg);
    }
  }, [isSessionActive, livekit]);

  const dismissError = useCallback(() => {
    setLocalError(null);
    livekit.clearError();
  }, [livekit]);

  // Session timer tracks active LiveKit call (survives muting)
  useEffect(() => {
    if (isSessionActive) {
      if (sessionStartRef.current === null) {
        sessionStartRef.current = Date.now();
      }
      timerRef.current = setInterval(() => {
        if (sessionStartRef.current) {
          setSessionDuration(Math.floor((Date.now() - sessionStartRef.current) / 1000));
        }
      }, 1000);
    } else {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
      sessionStartRef.current = null;
      setSessionDuration(0);
      setIsMuted(false);
      mutedRef.current = false;
    }

    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [isSessionActive]);

  const listeningStatus: ListeningStatus = !isSessionActive
    ? "idle"
    : agentStateHook.agentState === "thinking"
      ? "processing"
      : isMuted
        ? "idle"
        : "listening";

  return (
    <div className="relative min-h-screen overflow-x-hidden bg-[#05070e] text-white">
      <ConstellationBackground
        audioLevel={audio.audioLevel}
        agentState={agentStateHook.agentState}
        isActive={isSessionActive && !isMuted}
      />

      <Navbar
        connectionStatus={livekit.connectionStatus}
        listeningStatus={listeningStatus}
        disableLanguageSwitch={livekit.connectionStatus !== "disconnected"}
      />

      <ErrorToast message={displayError} onDismiss={dismissError} />

      <main className="relative z-10 flex min-h-screen flex-col items-center justify-between px-4 pb-6 pt-20 sm:px-6">
        <div className="flex w-full max-w-3xl flex-1 flex-col items-center justify-center">
          <motion.header
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: "easeOut" }}
            className="mb-6 text-center sm:mb-8"
          >
            <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-violet-400/20 bg-violet-500/10 px-3.5 py-1 text-[11px] font-medium text-violet-200 backdrop-blur-md">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
              <span>{t.brandBadge}</span>
            </div>

            <h1 className="font-display text-3xl font-bold tracking-tight text-white sm:text-4xl">
              {t.heroTitlePrefix}{" "}
              <span className="bg-gradient-to-r from-violet-400 via-fuchsia-300 to-sky-300 bg-clip-text text-transparent">
                {t.heroTitleAccent}
              </span>{" "}
              <span className="block text-xl font-medium text-zinc-200 sm:mt-1 sm:text-2xl">
                {t.heroTitleSuffix}
              </span>
            </h1>

            <p className="mx-auto mt-3 max-w-xl text-xs leading-relaxed text-zinc-400 sm:text-sm">
              {t.heroSubtitle}
            </p>
          </motion.header>

          <AnimatePresence mode="wait">
            {displayError && (
              <motion.div
                key="error-banner"
                initial={{ opacity: 0, y: -10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                className="mb-5 rounded-xl border border-red-500/25 bg-red-500/10 px-4 py-2.5 text-sm text-red-300 backdrop-blur-md"
              >
                {displayError}
              </motion.div>
            )}
          </AnimatePresence>

          <motion.div
            initial={{ opacity: 0, scale: 0.92 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.55, ease: "easeOut" }}
            className="mb-6 sm:mb-8"
          >
            <MicButton
              isListening={isSessionActive && !isMuted}
              isMuted={isMuted}
              isSessionActive={isSessionActive}
              connectionStatus={livekit.connectionStatus}
              agentState={agentStateHook.agentState}
              audioLevel={audio.audioLevel}
              onClick={handleMicClick}
            />
          </motion.div>

          <div className="mb-5 w-full max-w-2xl">
            <ConversationPanel
              messages={conversation.messages}
              agentState={agentStateHook.agentState}
            />
          </div>

          <AudioControls
            isListening={isSessionActive}
            isMuted={isMuted}
            sessionDuration={sessionDuration}
            onToggleListening={handleMicClick}
            onToggleMute={toggleMute}
            onReset={resetSession}
          />
        </div>

        <footer className="mt-8 flex w-full max-w-3xl flex-wrap items-center justify-center gap-x-3 gap-y-2 border-t border-white/5 pt-4 text-[11px] text-zinc-500">
          {TECH_STACK.map((item) => (
            <span
              key={item}
              className="rounded-full border border-white/5 bg-white/[0.02] px-2.5 py-0.5 font-mono text-[10px] text-zinc-400"
            >
              {item}
            </span>
          ))}
          <a
            href="https://github.com/Arpitmishra89/ai-voice-assistant"
            target="_blank"
            rel="noreferrer"
            className="font-mono text-[10px] text-violet-300/80 underline-offset-4 transition-colors hover:text-violet-200 hover:underline"
          >
            GitHub ↗
          </a>
        </footer>
      </main>
    </div>
  );
}

export default App;
