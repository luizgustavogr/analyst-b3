import { useState } from "react";

const KEY = "analista-b3-nickname";

function read(): string {
  try {
    return localStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

/** The forum nickname, typed once and remembered in this browser. */
export function useNicknameState() {
  const [nickname, setNickname] = useState(read);
  return [
    nickname,
    (value: string) => {
      setNickname(value);
      try {
        localStorage.setItem(KEY, value);
      } catch {
        // Private mode: just not remembered.
      }
    },
  ] as const;
}
