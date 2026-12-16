import { useLanguage } from "../../context/LanguageContext";

interface LanguageSelectorProps {
  disabled?: boolean;
}

export function LanguageSelector({ disabled = false }: LanguageSelectorProps) {
  const { language, setLanguage } = useLanguage();

  return (
    <select
      value={language}
      disabled={disabled}
      title={disabled ? "Disconnect the active call to change language" : "Select language"}
      aria-label="Select language"
      onChange={(e) =>
        setLanguage(e.target.value as "en" | "hi")
      }
      className="
        rounded-lg
        border
        border-zinc-700
        bg-zinc-900
        px-3
        py-1
        text-sm
        text-white
        outline-none
        disabled:cursor-not-allowed
        disabled:opacity-50
      "
    >
      <option value="en">
        🇬🇧 English
      </option>

      <option value="hi">
        🇮🇳 हिन्दी
      </option>
    </select>
  );
}