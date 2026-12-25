const statusEl = document.querySelector("#status");

try {
  const response = await fetch("/api/health");
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const { key_configured: keyConfigured } = await response.json();
  statusEl.textContent = keyConfigured
    ? "Server is running and the API key is set."
    : "Server is running. Add your API key to .env, then restart it.";
} catch {
  statusEl.textContent = "Could not reach the server.";
}
