// Applies the saved theme before the first paint, so a dark page never flashes light.
// A file, not an inline <script>: the Content-Security-Policy (nginx.conf) allows
// scripts from this site only, and an inline script would be blocked.
try {
  const theme = localStorage.getItem("analista-b3-theme");
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
} catch {}
