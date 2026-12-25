const $ = (selector) => document.querySelector(selector);
const languageEl = $("#language");
const voiceEl = $("#voice");
const recordEl = $("#record");
const statusEl = $("#status");
const conversationEl = $("#conversation");
const playerEl = $("#player");

// Sarvam accepts up to 30 seconds per recording, so stop just before that.
const MAX_RECORDING_MS = 28_000;
const MAX_MESSAGES = 11;

let languages = [];
let messages = [];
let recorder = null;
let stopTimer = null;

async function request(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "Something went wrong. Try again.");
  }
  return body;
}

const postJson = (path, data) =>
  request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });

function addMessage(role, content) {
  messages.push({ role, content });
  const item = document.createElement("li");
  item.textContent = `${role === "user" ? "You" : "AI"}: ${content}`;
  conversationEl.append(item);
}

function showVoices() {
  const { voices } = languages.find(({ id }) => id === languageEl.value);
  voiceEl.replaceChildren(...voices.map((voice) => new Option(voice.split("_").join(" "), voice)));
}

function setBusy(busy) {
  recordEl.disabled = busy;
  languageEl.disabled = busy;
  voiceEl.disabled = busy;
}

async function startRecording() {
  playerEl.pause();
  setBusy(true);
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    statusEl.textContent = "Allow the microphone in your browser, then try again.";
    setBusy(false);
    return;
  }
  const chunks = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = ({ data }) => chunks.push(data);
  recorder.onstop = () => {
    clearTimeout(stopTimer);
    stream.getTracks().forEach((track) => track.stop());
    const audio = new Blob(chunks, { type: recorder.mimeType });
    recorder = null;
    recordEl.textContent = "Start talking";
    takeTurn(audio);
  };
  recorder.start();
  stopTimer = setTimeout(() => recorder?.stop(), MAX_RECORDING_MS);
  recordEl.textContent = "Stop and send";
  recordEl.disabled = false;
  statusEl.textContent = "Listening…";
}

async function takeTurn(audio) {
  setBusy(true);
  const language = languageEl.value;
  try {
    statusEl.textContent = "Understanding…";
    const form = new FormData();
    form.append("audio", audio, "recording");
    form.append("language", language);
    const heard = await request("/api/listen", { method: "POST", body: form });
    if (!heard.text) {
      statusEl.textContent = "I didn't catch that. Try again.";
      return;
    }
    addMessage("user", heard.text);

    statusEl.textContent = "Thinking…";
    // An odd number of messages, so the list always starts with the user.
    const recent = messages.slice(-MAX_MESSAGES);
    const reply = await postJson("/api/reply", { language, messages: recent });
    addMessage("assistant", reply.text);

    statusEl.textContent = "Preparing the voice…";
    const speech = await postJson("/api/speak", { language, voice: voiceEl.value, text: reply.text });
    playerEl.src = `data:audio/wav;base64,${speech.audio}`;
    playerEl.hidden = false;
    statusEl.textContent = "Your turn.";
    await playerEl.play().catch(() => {
      statusEl.textContent = "Press play to hear the reply.";
    });
  } catch (error) {
    // Drop an unanswered message, so roles keep alternating on the next turn.
    if (messages.at(-1)?.role === "user") messages.pop();
    statusEl.textContent = error.message;
  } finally {
    setBusy(false);
  }
}

recordEl.addEventListener("click", () => (recorder ? recorder.stop() : startRecording()));
languageEl.addEventListener("change", () => {
  showVoices();
  messages = [];
  conversationEl.replaceChildren();
});

try {
  const health = await request("/api/health");
  languages = await request("/api/languages");
  languageEl.replaceChildren(...languages.map(({ id, label }) => new Option(label, id)));
  showVoices();
  recordEl.disabled = !health.key_configured;
  statusEl.textContent = health.key_configured
    ? "Ready. Press the button and speak."
    : "Add your API key to .env, then restart the server.";
} catch {
  statusEl.textContent = "Could not reach the server.";
}
