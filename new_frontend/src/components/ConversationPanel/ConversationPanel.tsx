import { memo, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Sparkles } from 'lucide-react';
import { MessageBubble } from './MessageBubble';
import type { Message } from '../../types/message';
import type { AgentState } from '../../types/state';
import { useTranslation } from '../../hooks/useTranslation';

interface ConversationPanelProps {
  messages: Message[];
  agentState: AgentState;
}

function ConversationPanelInner({ messages, agentState }: ConversationPanelProps) {
  const t = useTranslation();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, agentState]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: 0.25 }}
      className="mx-auto w-full max-w-2xl"
    >
      <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#0b0e1a]/70 shadow-[0_0_50px_-14px_rgba(139,92,246,0.22)] backdrop-blur-xl">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-violet-400/40 to-transparent"
        />

        <div className="max-h-[38vh] overflow-y-auto p-4 scrollbar-thin sm:max-h-[42vh] sm:p-6">
          {messages.length === 0 && (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="flex flex-col items-center justify-center py-4 text-center sm:py-6"
            >
              <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl border border-violet-400/20 bg-violet-500/10 text-violet-300">
                <Sparkles className="h-5 w-5" />
              </div>

              <p className="mb-4 text-sm font-medium text-zinc-200">{t.greeting}</p>

              <div className="mb-5 flex flex-wrap items-center justify-center gap-2">
                {t.flowSteps.map((step) => (
                  <span
                    key={step}
                    className="rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-[11px] text-zinc-400"
                  >
                    {step}
                  </span>
                ))}
              </div>

              <div className="w-full max-w-lg">
                <p className="mb-2 text-[11px] font-medium uppercase tracking-widest text-zinc-500">
                  {t.trySayingLabel}
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2">
                  {t.samplePrompts.map((prompt) => (
                    <span
                      key={prompt}
                      className="rounded-xl border border-white/10 bg-white/[0.04] px-3 py-1.5 text-xs text-zinc-300"
                    >
                      {prompt}
                    </span>
                  ))}
                </div>
              </div>
            </motion.div>
          )}

          <AnimatePresence mode="popLayout">
            {messages.map((message) => (
              <motion.div
                key={message.id}
                layout
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -12 }}
                className="mb-3 last:mb-0"
              >
                <MessageBubble message={message} />
              </motion.div>
            ))}
          </AnimatePresence>

          {agentState === 'thinking' && (
            <motion.div
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="mt-3 flex justify-start"
            >
              <div className="inline-flex items-center gap-2.5 rounded-2xl border border-amber-400/20 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
                <span className="flex items-center gap-1" aria-hidden="true">
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-amber-300 [animation-delay:0ms]" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-amber-300 [animation-delay:150ms]" />
                  <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-amber-300 [animation-delay:300ms]" />
                </span>
                <span>{t.thinkingBubble}</span>
              </div>
            </motion.div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>
    </motion.div>
  );
}

export const ConversationPanel = memo(ConversationPanelInner);
