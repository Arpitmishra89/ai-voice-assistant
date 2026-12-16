import { memo, useMemo } from 'react';
import { motion } from 'framer-motion';
import type { Message } from '../../types/message';
import { useTranslation } from '../../hooks/useTranslation';

interface MessageBubbleProps {
  message: Message;
}

function formatMessageContent(text: string): string {
  const numberWords: Record<string, string> = {
    'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
    'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
    'oh': '0'
  };

  // Only convert runs of 3+ consecutive number words (e.g. dictated phone numbers)
  // so ordinary English words like "one", "two", or "oh" are not corrupted.
  const digitSequenceRegex = /\b(?:zero|one|two|three|four|five|six|seven|eight|nine|oh)(?:\s+(?:zero|one|two|three|four|five|six|seven|eight|nine|oh)){2,}\b/gi;
  let result = text.replace(digitSequenceRegex, (match) =>
    match
      .trim()
      .split(/\s+/)
      .map((word) => numberWords[word.toLowerCase()] ?? word)
      .join(''),
  );

  // Collapse spaces between digits
  result = result.replace(/(\d)\s+(?=\d)/g, '$1');
  return result;
}

function MessageBubbleInner({ message }: MessageBubbleProps) {
  const t = useTranslation();
  const isUser = message.role === 'user';
  const displayContent = useMemo(() => {
    return isUser ? formatMessageContent(message.content) : message.content;
  }, [isUser, message.content]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 12, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.28, ease: 'easeOut' }}
      className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
    >
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-3 sm:max-w-[78%] ${
          isUser
            ? 'border border-violet-400/25 bg-gradient-to-br from-violet-600/90 to-fuchsia-600/85 text-white shadow-lg shadow-violet-950/30'
            : 'border border-white/10 bg-white/[0.05] text-zinc-100 backdrop-blur-md'
        }`}
      >
        <div className="mb-1 flex items-center justify-between gap-4">
          <span
            className={`text-[10px] font-semibold uppercase tracking-wider ${
              isUser ? 'text-violet-100/80' : 'text-sky-300/90'
            }`}
          >
            {isUser ? t.youLabel : t.assistantLabel}
          </span>
          <span
            className={`font-mono text-[10px] ${
              isUser ? 'text-white/60' : 'text-zinc-500'
            }`}
          >
            {new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
          </span>
        </div>
        <p className="text-sm leading-relaxed sm:text-[15px]">{displayContent}</p>
      </div>
    </motion.div>
  );
}

export const MessageBubble = memo(MessageBubbleInner);
