import { useEffect, useRef, useState } from "react";

/**
 * An element's width in CSS pixels, kept current. Charts draw at this width so
 * labels keep their real size on a phone instead of shrinking with a viewBox.
 * `fallback` where ResizeObserver is missing (tests).
 */
export function useWidth<T extends Element>(fallback = 640): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(280, Math.round(entry.contentRect.width))));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}
