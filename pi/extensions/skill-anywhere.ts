import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { readFileSync } from "node:fs";
import { dirname } from "node:path";

const INLINE_SLASH_RE = /(?:^|\s)\/([^/\s]*)$/;
const SKILL_TOKEN_RE = /(^|\s)(\/skill:[^\s]+)/g;

export type SkillRef = {
  name: string;
  filePath: string;
  baseDir: string;
  description: string;
};

type CommandLike = {
  name: string;
  description?: string;
  source: string;
  sourceInfo: { path: string; baseDir?: string };
};

export function collectSkillRefs(commands: CommandLike[]): Map<string, SkillRef> {
  const map = new Map<string, SkillRef>();
  for (const cmd of commands) {
    if (cmd.source !== "skill" || !cmd.name.startsWith("skill:")) continue;
    const name = cmd.name.slice("skill:".length);
    const filePath = cmd.sourceInfo.path;
    map.set(name, {
      name,
      filePath,
      baseDir: dirname(filePath),
      description: cmd.description ?? "",
    });
  }
  return map;
}

export function stripSkillFrontmatter(content: string): string {
  const normalized = content.replace(/^\uFEFF/, "").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  if (!normalized.startsWith("---")) return normalized;
  const endIndex = normalized.indexOf("\n---", 3);
  if (endIndex === -1) return normalized;
  return normalized.slice(endIndex + 4).trim();
}

export function expandSkillTokens(
  text: string,
  skills: Map<string, SkillRef>,
  readSkill: (ref: SkillRef) => string = (ref) => readFileSync(ref.filePath, "utf-8"),
): { text: string; changed: boolean; failed: string[] } {
  const failed: string[] = [];
  let changed = false;
  const result = text.replace(SKILL_TOKEN_RE, (_match, lead: string, token: string) => {
    if (lead.length === 0) return _match;
    const name = token.slice("/skill:".length);
    const ref = skills.get(name);
    if (!ref) return _match;
    try {
      const body = stripSkillFrontmatter(readSkill(ref)).trim();
      changed = true;
      return (
        `${lead}<skill name="${ref.name}" location="${ref.filePath}">\n` +
        `References are relative to ${ref.baseDir}.\n\n${body}\n</skill>`
      );
    } catch {
      failed.push(name);
      return _match;
    }
  });
  return { text: result, changed, failed };
}

export function inlineSlashPrefix(beforeCursor: string): string | null {
  if (atLineCommandToken(beforeCursor)) return null;
  const m = beforeCursor.match(INLINE_SLASH_RE);
  return m ? (m[1] ?? "") : null;
}

export function fuzzyMatch(pattern: string, target: string): boolean {
  if (!pattern) return true;
  let i = 0;
  for (const ch of target) {
    if (ch === pattern[i]) i++;
    if (i === pattern.length) return true;
  }
  return false;
}

export function atLineCommandToken(beforeCursor: string): boolean {
  return beforeCursor.trimStart().startsWith("/") && !/\s/.test(beforeCursor);
}

export function makeSkillAnywhereProvider(
  current: {
    getSuggestions: (lines: string[], cursorLine: number, cursorCol: number, options: { force?: boolean }) => Promise<unknown>;
    applyCompletion: (...args: unknown[]) => unknown;
    shouldTriggerFileCompletion?: (...args: unknown[]) => boolean;
  },
  getSkills: () => Map<string, SkillRef>,
) {
  return {
    async getSuggestions(lines: string[], cursorLine: number, cursorCol: number, options: { force?: boolean }) {
      const line = lines[cursorLine] ?? "";
      const beforeCursor = line.slice(0, cursorCol);

      if (atLineCommandToken(beforeCursor)) {
        return current.getSuggestions(lines, cursorLine, cursorCol, options);
      }

      const typed = inlineSlashPrefix(beforeCursor);
      if (typed !== null) {
        const skills = getSkills();
        const items = [...skills.values()]
          .filter((s) => fuzzyMatch(typed, `skill:${s.name}`))
          .map((s) => ({
            value: `skill:${s.name}`,
            label: `skill:${s.name}`,
            description: s.description || undefined,
          }));
        if (items.length > 0) return { items, prefix: `/${typed}` };
        if (options.force) return current.getSuggestions(lines, cursorLine, cursorCol, options);
        return null;
      }

      return current.getSuggestions(lines, cursorLine, cursorCol, options);
    },

    applyCompletion(lines: string[], cursorLine: number, cursorCol: number, item: { value?: unknown }, prefix: string) {
      const line = lines[cursorLine] ?? "";
      const beforeCursor = line.slice(0, cursorCol);
      const isMine =
        typeof item.value === "string" &&
        item.value.startsWith("skill:") &&
        !atLineCommandToken(beforeCursor) &&
        inlineSlashPrefix(beforeCursor) !== null;
      if (!isMine) return current.applyCompletion(lines, cursorLine, cursorCol, item, prefix);

      const beforePrefix = line.slice(0, cursorCol - prefix.length);
      const afterCursor = line.slice(cursorCol);
      const newLines = [...lines];
      newLines[cursorLine] = `${beforePrefix}/${item.value} ${afterCursor}`;
      return {
        lines: newLines,
        cursorLine,
        cursorCol: beforePrefix.length + String(item.value).length + 2,
      };
    },

    shouldTriggerFileCompletion(...args: unknown[]) {
      return current.shouldTriggerFileCompletion?.(...args) ?? true;
    },
  };
}

async function installSlashTriggerEditor(ctx: {
  ui: {
    getEditorComponent(): unknown;
    setEditorComponent(factory: unknown): void;
  };
}): Promise<void> {
  if (ctx.ui.getEditorComponent()) return;
  const { CustomEditor } = (await import("@earendil-works/pi-coding-agent")) as {
    CustomEditor: new (
      tui: unknown,
      theme: unknown,
      keybindings: unknown,
      options?: { embedWorkingStatus?: boolean },
    ) => {
      handleInput(data: string): void;
    };
  };

  class SlashTriggerEditor extends CustomEditor {
    handleInput(data: string): void {
      super.handleInput(data);
      if (data !== "/") return;
      const s = (this as unknown as {
        state: { lines: string[]; cursorLine: number; cursorCol: number };
      }).state;
      const line = s.lines[s.cursorLine] ?? "";
      const before = line.slice(0, s.cursorCol);
      if (atLineCommandToken(before)) return;
      if (!/(?:^|\s)\/$/.test(before)) return;
      (this as unknown as { tryTriggerAutocomplete(): void }).tryTriggerAutocomplete();
    }
  }

  ctx.ui.setEditorComponent(
    (tui: unknown, theme: unknown, keybindings: unknown) =>
      new SlashTriggerEditor(tui, theme, keybindings, { embedWorkingStatus: true }),
  );
}

export default function (pi: ExtensionAPI) {
  const getSkills = () => collectSkillRefs(pi.getCommands() as CommandLike[]);

  pi.on("input", async (event, ctx) => {
    if (!event.text.includes("/skill:")) return;
    const skills = getSkills();
    if (skills.size === 0) return;
    const { text, changed, failed } = expandSkillTokens(event.text, skills);
    if (failed.length > 0 && ctx.hasUI) {
      ctx.ui.notify(`[skill-anywhere] 读取 skill 失败: ${failed.join(", ")}`, "error");
    }
    if (!changed) return;
    return { action: "transform", text };
  });

  pi.on("session_start", async (_event, ctx) => {
    if (ctx.mode !== "tui") return;
    ctx.ui.addAutocompleteProvider((current) =>
      makeSkillAnywhereProvider(
        current as Parameters<typeof makeSkillAnywhereProvider>[0],
        getSkills,
      ),
    );
    await installSlashTriggerEditor(ctx as Parameters<typeof installSlashTriggerEditor>[0]);
  });
}
