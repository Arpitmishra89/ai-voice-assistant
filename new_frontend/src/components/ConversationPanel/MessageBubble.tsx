import { memo, useMemo } from 'react';
import { motion } from 'framer-motion';
import type { Message } from '../../types/message';

interface MessageBubbleProps {
  message: Message;
}

function formatMessageContent(text: string): string {
  const numberWords: Record<string, string> = {
    'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
    'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
    'oh': '0'
  };

  let result = text;
  Object.keys(numberWords).forEach(word => {
    const regex = new RegExp(`\\b${word}\\b`, 'gi');
    result = result.replace(regex, numberWords[word] || '');
  });
  
  // Collapse spaces between digits
  result = result.replace(/(\d)\s+(?=\d)/g, '$1');
  return result;
}

function MessageBubbleInner({ message }: MessageBubbleProps) {
  const isUser = message.role === 'user';
  const displayContent = useMemo(() => {
    return isUser ? formatMessageContent(message.content) : message.content;
  }, [isUser, message.content]);

  return (
    <motion.div
      initial={{ opacity: 0, y: 12, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.3, ease: 'easeOut' }}
      className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
    >
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-3 sm:max-w-[75%] ${
          isUser
            ? 'bg-gradient-to-br from-violet-600 to-fuchsia-600 text-white'
            : 'bg-white/5 text-zinc-200 backdrop-blur-sm'
        }`}
      >
        <p className="text-sm leading-relaxed sm:text-base">{displayContent}</p>
        <span
          className={`mt-1 block text-[10px] sm:text-xs ${
            isUser ? 'text-white/60' : 'text-zinc-500'
          }`}
        >
          {new Date(message.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
        </span>
      </div>
    </motion.div>
  );
}

export const MessageBubble = memo(MessageBubbleInner);
