import { pick } from "../i18n";
import { ask } from "../i18n/ask";
import { type Command, type CommandContext, SLASH_MENU_ID, optionId } from "../lib/commands";

/**
 * The list under the question field while a "/command" is being typed. Focus stays
 * in the field (the field points at the highlighted option with
 * aria-activedescendant), so typing keeps filtering and the arrows move the highlight.
 */
export function SlashMenu({
  commands,
  active,
  ctx,
  onPick,
  onHover,
}: {
  commands: Command[];
  active: number;
  ctx: CommandContext;
  onPick: (command: Command) => void;
  onHover: (index: number) => void;
}) {
  const t = pick(ask).commands;
  return (
    <div className="card absolute inset-x-0 top-full z-30 mt-1 overflow-hidden shadow-[0_12px_32px_var(--shadow)]">
      <div className="card-head">
        <span className="label text-ink">{t.menu}</span>
        <span className="label hidden sm:inline">{t.keys}</span>
      </div>
      {commands.length === 0 ? (
        <p className="px-4 py-3 text-sm text-muted">{t.none}</p>
      ) : (
        <ul id={SLASH_MENU_ID} role="listbox" aria-label={t.menu} className="max-h-80 overflow-y-auto py-1">
          {commands.map((command, i) => {
            const groupStart = i === 0 || commands[i - 1].group !== command.group;
            return (
              <li key={command.name} role="presentation">
                {groupStart && (
                  <div className="label px-4 pt-2 pb-1" aria-hidden>
                    {t.groups[command.group]}
                  </div>
                )}
                <div
                  id={optionId(command.name)}
                  role="option"
                  aria-selected={i === active}
                  // mousedown, not click: the field keeps its focus.
                  onMouseDown={(e) => {
                    e.preventDefault();
                    onPick(command);
                  }}
                  onMouseEnter={() => onHover(i)}
                  className={`flex cursor-pointer items-baseline gap-3 border-l-2 px-4 py-1.5 text-sm ${
                    i === active ? "border-accent bg-accent-soft" : "border-transparent"
                  }`}
                >
                  <span className={`num w-24 shrink-0 font-semibold ${i === active ? "text-accent" : "text-ink"}`}>
                    /{command.name}
                  </span>
                  <span className="truncate text-muted">{command.describe(ctx)}</span>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
