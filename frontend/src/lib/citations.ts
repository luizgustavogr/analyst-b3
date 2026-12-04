/** Scrolls to a source card and flashes it, so the reader sees what backs a sentence. */
export function jumpToCitation(id: string) {
  const target = document.getElementById(`cite-${id}`);
  if (!target) return;
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  target.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "center" });
  // Restart the highlight even if this card was the last one clicked.
  target.classList.remove("cited");
  void target.offsetWidth;
  target.classList.add("cited");
  target.focus({ preventScroll: true });
}
