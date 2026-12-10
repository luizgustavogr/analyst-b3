import { pick } from "../i18n";
import { forumTexts } from "../i18n/forum";

export function NicknameField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const t = pick(forumTexts);
  return (
    <label className="block">
      <span className="label">{t.nickname}</span>
      <input
        className="mt-1 block w-full border border-line-strong bg-panel px-3 py-2 text-ink transition-colors duration-150 placeholder:text-faint focus:border-accent focus:outline-none"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        maxLength={30}
        placeholder={t.nicknamePlaceholder}
        autoComplete="nickname"
      />
    </label>
  );
}
