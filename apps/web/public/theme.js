// The page is dark unless light was chosen. Runs before the first paint, so nothing flashes.
try {
  if (localStorage.getItem("theme") === "light")
    document.documentElement.dataset.theme = "light";
} catch {
  // Storage is blocked. The page starts dark.
}
