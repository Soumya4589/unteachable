import { closeExam, openExam, writeBasics } from "./exam.js";
import { back, hello } from "./lines.js";
import { missedOnes, openMissed, pastExam, showMissed } from "./missed.js";
import { askToWait, clearMaterial, material, preparing, prepareTopic } from "./prepare.js";
import { endRound, sendWithPass, startRound } from "./round.js";
import { face, fill, showStudent, STUDENTS } from "./student.js";
import { record, said, saveTranscripts, transcriptName } from "./transcript.js";

const $ = (selector) => document.querySelector(selector);
const appEl = $("#app");
const micEl = $("#mic");
const statusEl = $("#status");

// Sarvam accepts up to 30 seconds per recording, so stop just before that.
const MAX_RECORDING_MS = 28_000;
const WARNING_MS = 8_000; // Count down this long before a recording stops by itself.
const LESSON_MS = 3 * 60_000; // Only the teacher's own talking time counts.
const LAST_MS = 3_000; // With this little time left, the student asks nothing more.
const MAX_MESSAGES = 19; // Enough for him to remember a whole lesson. The server allows 20.

let languages = [];
let lesson = null; // The current lesson, or null on the first screen.
let recorder = null;

// ---------- Server ----------

async function send(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(typeof body.detail === "string" ? body.detail : "Something went wrong. Try again.");
    throw Object.assign(error, { status: response.status });
  }
  return body;
}

const request = (path, options) => sendWithPass(send, path, options);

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
  const mouth = talker?.querySelector(".talk");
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
async function play({ audio }, spot) {
  talker = spot;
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
  $("#face").innerHTML = face(lesson.student, lesson.scene, mood);
}

function showNotes() {
  $("#notes").replaceChildren(
    ...lesson.notes.map(({ text, local, gone, fresh }) => {
      const item = document.createElement("li");
      item.textContent = (lesson.translated && local) || text;
      item.classList.toggle("gone", gone);
      item.classList.toggle("new", fresh);
      return item;
    }),
  );
  const notebook = $(".notebook");
  notebook.scrollTop = notebook.scrollHeight;
}

// The notebook is kept in English, because the exam works best that way. This shows it in the
// lesson's language instead, and translates only the lines that are new.
async function translateNotes() {
  const current = lesson;
  $("#translate").setAttribute("aria-pressed", Boolean(current.translated));
  $("#translate").textContent = current.translated ? "Show in English" : `Show in ${current.words.label}`;
  const waiting = current.translated ? current.notes.filter(({ local }) => !local) : [];
  if (!waiting.length) return showNotes();
  try {
    const { lines } = await postJson("/api/translate", { language: current.language, lines: waiting.map(({ text }) => text) });
    waiting.forEach((note, n) => (note.local = lines[n]));
  } catch (error) {
    if (lesson === current) statusEl.textContent = error.message;
  }
  if (lesson === current) showNotes();
}

// What the player said, two lines at first. "Read more" opens the rest.
function openHeard(open) {
  $("#heard").classList.toggle("open", open);
  $("#heard").tabIndex = open ? 0 : -1; // So that the keyboard can scroll it.
  $("#more").textContent = open ? "Show less" : "Read more";
  $("#more").setAttribute("aria-expanded", open);
}

function showHeard(text) {
  const spot = $("#heard");
  spot.textContent = text;
  spot.scrollTop = 0;
  openHeard(false);
  $("#more").hidden = true; // Measure the text without the button beside it.
  // Letters can stick out by a few pixels, so look for at least half a hidden line.
  $("#more").hidden = spot.scrollHeight - spot.clientHeight < 10;
}

function showTime() {
  const seconds = Math.ceil(lesson.left / 1000);
  $("#time").textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")} left`;
}

const say = (text) => fill(text, lesson.student);

function yourTurn() {
  const over = lesson.left <= 0;
  const covered = lesson.second && missedOnes(lesson).every((item) => item.covered);
  micEl.disabled = over;
  $("#exam").textContent = lesson.second ? "Resit exam" : "Start exam";
  $("#exam").classList.toggle("ready", Boolean(over || covered || lesson.done));
  if (over) statusEl.textContent = "Time’s up. Exam next.";
  else if (lesson.done) statusEl.textContent = say("{He}’s ready for the exam.");
  else if (covered) statusEl.textContent = say("{He}’s got it. Add more, or resit.");
  else if (lesson.cutOff) statusEl.textContent = "Time limit reached. Carry on from there.";
  else statusEl.textContent = "Your turn. Tap and explain.";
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
    const rest = Math.min(MAX_RECORDING_MS - spent, current.left);
    if (rest <= WARNING_MS) {
      micEl.classList.add("ending");
      statusEl.textContent = `Finish up. Sending in ${Math.max(1, Math.ceil(rest / 1000))}…`;
    }
    if (rest <= 0) {
      current.cutOff = true;
      recorder?.stop();
    }
  }, 200);

  recorder.onstop = () => {
    clearInterval(ticker);
    stream.getTracks().forEach((track) => track.stop());
    const audio = new Blob(chunks, { type: recorder.mimeType });
    recorder = null;
    micEl.classList.remove("recording", "ending");
    micEl.setAttribute("aria-label", "Start talking");
    if (lesson === current) takeTurn(audio, before);
  };
  current.cutOff = false;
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
      statusEl.textContent = say("{He} didn’t hear you. Try again.");
      record(current, "_(Nothing was heard.)_");
      return;
    }
    showHeard(`You said: ${heard.text}`);
    current.messages.push({ role: "user", content: heard.text });
    record(current, `**Teacher:** ${heard.text}`);

    statusEl.textContent = say("{name} is thinking…");
    const known = current.notes.filter(({ gone }) => !gone);
    const answer = await postJson("/api/turn", {
      language: current.language,
      topic: current.topic,
      scene: current.scene,
      depth: current.depth,
      student: current.student,
      exam: current.second ? pastExam(current) : null,
      done: Boolean(current.done) || current.left <= LAST_MS,
      check_topic: !current.second && !current.notes.length && !current.material,
      notes: known.map(({ text }) => text),
      messages: current.messages.slice(-MAX_MESSAGES), // Odd, so it starts with the player.
    });
    if (!stillHere()) return;
    current.messages.push({ role: "assistant", content: answer.say });
    current.done = answer.done;
    const missed = missedOnes(current); // The server numbers them in this order.
    answer.right.forEach((number) => (missed[number].covered = true));
    if (answer.topic) {
      // The player is teaching something else, so the exam must be about that too.
      current.topic = answer.topic;
      $("#title").textContent = answer.topic;
      writeBasics(current, postJson);
      record(current, `_(The topic is now: ${answer.topic}.)_`);
    }
    current.notes.forEach((note) => (note.fresh = false));
    answer.remove.forEach((number) => (known[number - 1].gone = true));
    record(
      current,
      `${said(answer, current)}\n`,
      ...answer.answered.map((number) => `- ${answer.right.includes(number) ? "Explained" : "Answered differently from the key"}: ${missed[number].question}`),
      answer.done && "- The topic is finished, so no more questions",
      ...answer.remove.map((number) => `- Crossed out: ${known[number - 1].text}`),
      ...answer.add.map((text) => `- Wrote: ${text}`),
      !answer.remove.length && !answer.add.length && "- Wrote nothing",
    );
    current.notes.push(...answer.add.map((text) => ({ text, gone: false, fresh: true })));
    showNotes();
    if (current.translated) translateNotes();
    showMissed(current);
    showReply(answer);
    yourTurn();
    if (answer.topic) statusEl.textContent = `Topic changed to “${answer.topic}”.`;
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
    student: form.get("student"),
    words: languages.find(({ id }) => id === form.get("language")),
    material: material(),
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
    `Student: ${lesson.student}. World: ${lesson.scene}. Depth: ${lesson.depth}. Language: ${lesson.language}. Voice: ${lesson.voice}.\n`,
    lesson.material && "The exam comes from study material that the player added.\n",
    "## Lesson",
  );
  appEl.dataset.scene = lesson.scene;
  writeBasics(lesson, postJson); // Before any teaching.
  $("#pick").hidden = true;
  $("#teach").hidden = false;
  $("#title").textContent = lesson.topic;
  showHeard("");
  const greeting = hello(lesson);
  showReply(greeting);
  $("#translate").hidden = !lesson.words.translates;
  translateNotes();
  openMissed(lesson);
  showTime();
  yourTurn();
  greet(greeting);
}

function greet({ say: words }) {
  speak(words).catch((error) => {
    if (lesson && error.name !== "AbortError") statusEl.textContent = error.message;
  });
}

function startExam() {
  if (recorder || lesson.busy) {
    statusEl.textContent = say("Let {him} finish this one first.");
    return;
  }
  if (!lesson.notes.some(({ gone }) => !gone)) {
    statusEl.textContent = say("{His} notebook is empty. Teach {him} something first.");
    return;
  }
  lesson.inExam = true;
  player.pause();
  $("#teach").hidden = true;
  const { boy, girl } = lesson.words.voices;
  openExam(lesson, {
    postJson,
    getVoice,
    play,
    stop: () => player.pause(),
    examinerVoice: [...girl, ...boy].findLast((voice) => voice !== lesson.voice),
    leave: leaveLesson,
    teachAgain,
  });
}

// The second class: the same notebook and exam paper, a full clock, and a student who remembers the exam.
function teachAgain() {
  lesson.inExam = false;
  lesson.second = true;
  lesson.done = false;
  lesson.cutOff = false;
  lesson.left = LESSON_MS;
  missedOnes(lesson).forEach((item) => (item.covered = false));
  const { total, full } = pastExam(lesson);
  const [worst] = missedOnes(lesson).toSorted((a, b) => a.marks - b.marks);
  const opening = back(lesson, { total, full, question: worst.spoken });
  // The chat must go back and forth, so a stage note stands in for the player's turn.
  lesson.messages.push(
    { role: "user", content: "(The exam is over. This is the second class, about the questions that lost marks.)", aside: true },
    { role: "assistant", content: opening.say },
  );
  record(lesson, "## Second class\n", said(opening, lesson));
  $("#title").textContent = "Only the missed parts";
  $("#teach").hidden = false;
  showHeard("");
  showReply(opening);
  showTime();
  yourTurn();
  openMissed(lesson);
  greet(opening);
}

function leaveLesson() {
  if (lesson) record(lesson, "_(Left the round.)_");
  lesson = null;
  endRound();
  player.pause();
  recorder?.stop();
  closeExam();
  $("#teach").hidden = true;
  $("#pick").hidden = false;
  clearMaterial();
  $("#topic").value = ""; // An old topic left here once gave an exam about the wrong subject.
}

function showVoices() {
  const form = new FormData($("#pick"));
  const { voices } = languages.find(({ id }) => id === form.get("language"));
  $("#voice").replaceChildren(...voices[STUDENTS[form.get("student")].voices].map((voice) => new Option(voice.split("_").join(" "), voice)));
}

// One button for each choice, with the first one picked.
function showChoices(spot, name, choices, onChange) {
  spot.replaceChildren(
    ...choices.map(({ value, label }, n) => {
      const choice = document.createElement("label");
      const input = document.createElement("input");
      Object.assign(input, { type: "radio", name, value, defaultChecked: n === 0 });
      input.addEventListener("change", onChange);
      const text = document.createElement("span");
      text.textContent = label;
      choice.append(input, text);
      return choice;
    }),
  );
}

function pickStudent() {
  showStudent(new FormData($("#pick")).get("student"));
  if (languages.length) showVoices();
}

$("#more").addEventListener("click", () => openHeard(!$("#heard").classList.contains("open")));
$("#translate").addEventListener("click", () => {
  lesson.translated = !lesson.translated;
  translateNotes();
});
micEl.addEventListener("click", () => (recorder ? recorder.stop() : startRecording()));
$("#leave").addEventListener("click", leaveLesson);
$("#exam").addEventListener("click", startExam);
$("#pick").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (preparing()) return askToWait();
  if (!$("#topic").value.trim() || !languages.length) return;
  prepareSound(); // Before the wait below, because browsers want this straight after the tap.
  const button = $("#pick .primary");
  button.disabled = true;
  try {
    await startRound(send);
    $("#pick-status").textContent = "";
    startLesson();
  } catch (error) {
    $("#pick-status").textContent = error.message;
    $("#pick-status").scrollIntoView({ block: "center" }); // The button can cover it on a phone.
  } finally {
    button.disabled = false;
  }
});
showChoices($("#students"), "student", Object.entries(STUDENTS).map(([value, { name }]) => ({ value, label: name })), pickStudent);
pickStudent();
prepareTopic(request, () => new FormData($("#pick")).get("language"));

try {
  const health = await request("/api/health");
  languages = await request("/api/languages");
  showChoices($("#languages"), "language", languages.map(({ id, native }) => ({ value: id, label: native })), showVoices);
  showVoices();
  saveTranscripts(health.transcripts);
  if (health.transcripts) $("#pick-status").textContent = "Testing: this round’s words are saved in the transcripts folder.";
  if (!health.key_configured) $("#pick-status").textContent = "Add the API key to .env, then restart the server.";
} catch {
  $("#pick-status").textContent = "Could not reach the server.";
}
