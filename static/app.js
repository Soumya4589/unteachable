import { closeExam, openExam, writePaper } from "./exam.js";
import { FACES } from "./faces.js";
import { record, said, saveTranscripts, transcriptName } from "./transcript.js";

const $ = (selector) => document.querySelector(selector);
const appEl = $("#app");
const micEl = $("#mic");
const statusEl = $("#status");

// Sarvam accepts up to 30 seconds per recording, so stop just before that.
const MAX_RECORDING_MS = 28_000;
const LESSON_MS = 3 * 60_000; // Only the teacher's own talking time counts.
const MAX_MESSAGES = 19; // Enough for him to remember a whole lesson. The server allows 20.

const HELLO = {
  tanglish: { say: "வணக்கம் teacher! Notebook ready. இன்னைக்கு என்ன topic?", show: "Vanakkam teacher! Notebook ready. Innaikku enna topic?", english: "Hello teacher! My notebook is ready. What’s today’s topic?" },
  tamil: { say: "வணக்கம் டீச்சர்! நோட்டு ரெடி. இன்னைக்கு என்ன பாடம்?", show: "வணக்கம் டீச்சர்! நோட்டு ரெடி. இன்னைக்கு என்ன பாடம்?", english: "Hello teacher! My notebook is ready. What’s today’s lesson?" },
  english: { say: "Hello teacher! My notebook is ready. What are we learning today?", show: "Hello teacher! My notebook is ready. What are we learning today?", english: "" },
};

let languages = [];
let lesson = null; // The current lesson, or null on the first screen.
let recorder = null;

// ---------- Server ----------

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

// ---------- Voice ----------

const player = new Audio();
let analyser = null;
let talker = $("#face"); // Whose mouth moves: the lesson's Chintu, the exam's, or nobody (null).

function prepareSound() {
  // Browsers allow sound only after a tap, so this runs from the first button.
  if (analyser) return;
  const context = new AudioContext();
  analyser = context.createAnalyser();
  analyser.fftSize = 512;
  context.createMediaElementSource(player).connect(analyser);
  analyser.connect(context.destination);
}

function moveMouth() {
  const face = talker;
  const mouth = face?.querySelector(".talk");
  if (player.paused || player.ended || !mouth) {
    document.querySelectorAll(".talking").forEach((spot) => spot.classList.remove("talking"));
    return;
  }
  const wave = new Uint8Array(analyser.fftSize);
  analyser.getByteTimeDomainData(wave);
  const loudness = Math.sqrt(wave.reduce((sum, v) => sum + ((v - 128) / 128) ** 2, 0) / wave.length);
  mouth.setAttribute("ry", Math.min(15, 2 + loudness * 75).toFixed(1));
  requestAnimationFrame(moveMouth);
}

player.addEventListener("playing", () => {
  talker?.classList.add("talking");
  moveMouth();
});

const getVoice = (text, voice) => postJson("/api/speak", { language: lesson.language, voice, text });

async function speak(text) {
  const current = lesson;
  const { audio } = await getVoice(text, current.voice);
  if (lesson !== current || current.inExam) return; // The player moved on while the voice was loading.
  talker = $("#face");
  player.src = `data:audio/wav;base64,${audio}`;
  await player.play();
}

// Play a voice from getVoice, and finish when it ends or is stopped.
async function play({ audio }, face) {
  talker = face;
  player.src = `data:audio/wav;base64,${audio}`;
  const stopped = new Promise((resolve) => player.addEventListener("pause", resolve, { once: true }));
  await player.play();
  await stopped;
}

// ---------- Drawing ----------

function showReply({ show, english, mood }) {
  $("#line").textContent = show;
  $(".bubble").classList.toggle("long", show.length > 90);
  $("#english").textContent = lesson.language === "english" ? "" : english;
  $("#face").innerHTML = FACES[lesson.scene][mood];
}

function showNotes() {
  $("#notes").replaceChildren(
    ...lesson.notes.map(({ text, gone, fresh }) => {
      const item = document.createElement("li");
      item.textContent = text;
      item.classList.toggle("gone", gone);
      item.classList.toggle("new", fresh);
      return item;
    }),
  );
  const notebook = $(".notebook");
  notebook.scrollTop = notebook.scrollHeight;
}

function showTime() {
  const seconds = Math.ceil(lesson.left / 1000);
  $("#time").textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")} left`;
}

function yourTurn() {
  const over = lesson.left <= 0;
  micEl.disabled = over;
  statusEl.textContent = over ? "Time’s up. Exam next." : "Your turn. Tap and explain.";
}

// ---------- One turn ----------

async function startRecording() {
  const current = lesson;
  player.pause();
  micEl.disabled = true;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    statusEl.textContent = "Allow the microphone, then try again.";
    micEl.disabled = false;
    return;
  }
  if (lesson !== current) {
    stream.getTracks().forEach((track) => track.stop());
    return;
  }
  const chunks = [];
  const started = performance.now();
  const before = current.left;
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = ({ data }) => chunks.push(data);

  const ticker = setInterval(() => {
    const spent = performance.now() - started;
    current.left = Math.max(0, before - spent);
    showTime();
    if (current.left === 0 || spent > MAX_RECORDING_MS) recorder?.stop();
  }, 200);

  recorder.onstop = () => {
    clearInterval(ticker);
    stream.getTracks().forEach((track) => track.stop());
    const audio = new Blob(chunks, { type: recorder.mimeType });
    recorder = null;
    micEl.classList.remove("recording");
    micEl.setAttribute("aria-label", "Start talking");
    if (lesson === current) takeTurn(audio, before);
  };
  recorder.start();
  micEl.classList.add("recording");
  micEl.setAttribute("aria-label", "Stop and send");
  micEl.disabled = false;
  statusEl.textContent = "Listening. Tap to send.";
}

async function takeTurn(audio, timeBefore) {
  const current = lesson;
  const stillHere = () => lesson === current;
  micEl.disabled = true;
  current.busy = true;
  try {
    statusEl.textContent = "Listening carefully…";
    const form = new FormData();
    form.append("audio", audio, "recording");
    form.append("language", current.language);
    const heard = await request("/api/listen", { method: "POST", body: form });
    if (!stillHere()) return;
    if (!heard.text) {
      current.left = timeBefore; // Silence costs nothing.
      showTime();
      yourTurn();
      statusEl.textContent = "He didn’t hear you. Try again.";
      record(current, "_(Nothing was heard.)_");
      return;
    }
    $("#heard").textContent = `You said: ${heard.text}`;
    current.messages.push({ role: "user", content: heard.text });
    record(current, `**Teacher:** ${heard.text}`);

    statusEl.textContent = "Chintu is thinking…";
    const known = current.notes.filter(({ gone }) => !gone);
    const answer = await postJson("/api/turn", {
      language: current.language,
      topic: current.topic,
      scene: current.scene,
      depth: current.depth,
      notes: known.map(({ text }) => text),
      messages: current.messages.slice(-MAX_MESSAGES), // Odd, so it starts with the player.
    });
    if (!stillHere()) return;
    current.messages.push({ role: "assistant", content: answer.say });
    current.notes.forEach((note) => (note.fresh = false));
    answer.remove.forEach((number) => (known[number - 1].gone = true));
    record(
      current,
      `${said(answer)}\n`,
      ...answer.remove.map((number) => `- Crossed out: ${known[number - 1].text}`),
      ...answer.add.map((text) => `- Wrote: ${text}`),
      !answer.remove.length && !answer.add.length && "- Wrote nothing",
    );
    current.notes.push(...answer.add.map((text) => ({ text, gone: false, fresh: true })));
    showNotes();
    showReply(answer);
    yourTurn();
    current.busy = false; // He has answered, so the exam can start while he is still talking.
    await speak(answer.say);
  } catch (error) {
    if (!stillHere()) return;
    // Drop an unanswered message, so roles keep alternating, and give the time back.
    if (current.messages.at(-1)?.role === "user") {
      current.messages.pop();
      current.left = timeBefore;
      showTime();
    }
    yourTurn();
    record(current, `_(Problem: ${error.message})_`);
    statusEl.textContent = error.name === "NotAllowedError" ? "Tap and explain. (Sound is blocked.)" : error.message;
  } finally {
    current.busy = false;
  }
}

// ---------- Screens ----------

function startLesson() {
  const form = new FormData($("#pick"));
  prepareSound();
  lesson = {
    topic: $("#topic").value.trim(),
    scene: form.get("scene"),
    depth: form.get("depth"),
    language: form.get("language"),
    voice: $("#voice").value,
    notes: [],
    messages: [],
    left: LESSON_MS,
    transcript: transcriptName(),
  };
  record(
    lesson,
    `# ${lesson.topic}\n`,
    `World: ${lesson.scene}. Depth: ${lesson.depth}. Language: ${lesson.language}. Voice: ${lesson.voice}.\n`,
    "## Lesson",
  );
  appEl.dataset.scene = lesson.scene;
  writePaper(lesson, postJson); // Before any teaching, so the answer key can't be bent to fit it.
  $("#pick").hidden = true;
  $("#teach").hidden = false;
  $("#title").textContent = lesson.topic;
  $("#heard").textContent = "";
  const hello = HELLO[lesson.language];
  showReply({ ...hello, mood: "happy" });
  showNotes();
  showTime();
  yourTurn();
  speak(hello.say).catch((error) => {
    if (lesson && error.name !== "AbortError") statusEl.textContent = error.message;
  });
}

function startExam() {
  if (recorder || lesson.busy) {
    statusEl.textContent = "Let him finish this one first.";
    return;
  }
  if (!lesson.notes.some(({ gone }) => !gone)) {
    statusEl.textContent = "His notebook is empty. Teach him something first.";
    return;
  }
  lesson.inExam = true;
  player.pause();
  $("#teach").hidden = true;
  const { voices } = languages.find(({ id }) => id === lesson.language);
  openExam(lesson, {
    postJson,
    getVoice,
    play,
    stop: () => player.pause(),
    examinerVoice: voices.findLast((voice) => voice !== lesson.voice),
    leave: leaveLesson,
    teachAgain,
  });
}

// Back to the class with the same notebook and exam paper, and a full clock.
function teachAgain(advice) {
  lesson.inExam = false;
  lesson.left = LESSON_MS;
  record(lesson, "## Teaching again");
  $("#teach").hidden = false;
  $("#heard").textContent = advice;
  showTime();
  yourTurn();
}

function leaveLesson() {
  if (lesson) record(lesson, "_(Left the round.)_");
  lesson = null;
  player.pause();
  recorder?.stop();
  closeExam();
  $("#teach").hidden = true;
  $("#pick").hidden = false;
}

function showVoices() {
  const id = new FormData($("#pick")).get("language");
  const { voices } = languages.find((language) => language.id === id);
  $("#voice").replaceChildren(...voices.map((voice) => new Option(voice.split("_").join(" "), voice)));
}

micEl.addEventListener("click", () => (recorder ? recorder.stop() : startRecording()));
$("#leave").addEventListener("click", leaveLesson);
$("#exam").addEventListener("click", startExam);
$("#pick").addEventListener("submit", (event) => {
  event.preventDefault();
  if ($("#topic").value.trim()) startLesson();
});
document.querySelectorAll("[name=language]").forEach((input) => input.addEventListener("change", showVoices));
document.querySelectorAll("[data-face]").forEach((spot) => {
  const [scene, mood] = spot.dataset.face.split(" ");
  spot.innerHTML = FACES[scene][mood];
});

try {
  const health = await request("/api/health");
  languages = await request("/api/languages");
  showVoices();
  saveTranscripts(health.transcripts);
  if (health.transcripts) $("#pick-status").textContent = "Testing: this round’s words are saved in the transcripts folder.";
  if (!health.key_configured) $("#pick-status").textContent = "Add the API key to .env, then restart the server.";
} catch {
  $("#pick-status").textContent = "Could not reach the server.";
}
