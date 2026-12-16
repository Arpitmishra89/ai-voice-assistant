import { memo, useMemo } from 'react';
import { motion } from 'framer-motion';
import type { Message } from '../../types/message';
import { useTranslation } from '../../hooks/useTranslation';

interface MessageBubbleProps {
  message: Message;
}

const ONES: Record<string, number> = {
  zero: 0, oh: 0, one: 1, two: 2, three: 3, four: 4,
  five: 5, six: 6, seven: 7, eight: 8, nine: 9,
  ten: 10, eleven: 11, twelve: 12, thirteen: 13, fourteen: 14,
  fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19,
};

const TENS: Record<string, number> = {
  twenty: 20, thirty: 30, forty: 40, fifty: 50,
  sixty: 60, seventy: 70, eighty: 80, ninety: 90,
};

function formatMessageContent(text: string): string {
  const numberWords: Record<string, string> = {
    'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
    'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
    'oh': '0'
  };

  // 1. Convert compound numbers like "twenty two" / "twenty-two" -> "22"
  let result = text.replace(
    /\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[\s-]+(one|two|three|four|five|six|seven|eight|nine)\b/gi,
    (_, tensWord: string, onesWord: string) => {
      const t = TENS[tensWord.toLowerCase()] ?? 0;
      const o = ONES[onesWord.toLowerCase()] ?? 0;
      return String(t + o);
    },
  );

  // 2. Convert standalone single-number utterances (e.g., "Twenty.", "Eighteen.") or age phrases
  const trimmedMatch = result.trim().match(/^([a-z]+(?:[\s-]+[a-z]+)?)([.?!]*)$/i);
  if (trimmedMatch) {
    const wordKey = (trimmedMatch[1] ?? '').toLowerCase();
    const punct = trimmedMatch[2] ?? '';
    const val = ONES[wordKey] ?? TENS[wordKey];
    if (val !== undefined) {
      return `${val}${punct}`;
    }
  }

  result = result.replace(
    /\b(age\s+(?:is\s+)?|i\s+am\s+|i'm\s+)(zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\b/gi,
    (_, prefix: string, numWord: string) => {
      const val = ONES[numWord.toLowerCase()] ?? TENS[numWord.toLowerCase()];
      return val !== undefined ? `${prefix}${val}` : `${prefix}${numWord}`;
    },
  );

  // 3. Convert runs of 3+ consecutive single-digit words (e.g. dictated phone numbers)
  const digitSequenceRegex = /\b(?:zero|one|two|three|four|five|six|seven|eight|nine|oh)(?:\s+(?:zero|one|two|three|four|five|six|seven|eight|nine|oh)){2,}\b/gi;
  result = result.replace(digitSequenceRegex, (match) =>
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
