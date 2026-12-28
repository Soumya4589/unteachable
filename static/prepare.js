// Getting ready on the first screen: say the topic instead of typing it, or add study material.
// The material is a photo or PDF page. The exam comes from it, and the student never sees it.

const $ = (selector) => document.querySelector(selector);
const MAX_TOPIC_MS = 10_000;
const CHECK_MS = 2_000; // How often to ask if the material has been read.
const MAX_CHECKS = 60;
const HINT = "A photo or PDF page, if you have one. The exam will come from it.";

let text = "";
let reading = null; // The file being read now, or null.
let recorder = null;

export const material = () => text;
export const preparing = () => Boolean(reading || recorder);

const say = (message) => ($("#material-status").textContent = message);

// Start was tapped too early, so show what is still going on.
export function askToWait() {
  if (reading) say("Still reading your material. Wait a moment.");
  $("#topic").scrollIntoView({ block: "center" });
}

export function clearMaterial() {
  text = "";
  reading = null;
  $("#file").value = "";
  $("#add").hidden = false;
  $("#remove").hidden = true;
  say(HINT);
}

async function addMaterial(file, request) {
  clearMaterial();
  reading = file;
  const stillWanted = () => reading === file;
  $("#add").hidden = true;
  $("#remove").hidden = false;
  say("Reading your material…");
  try {
    const form = new FormData();
    form.append("file", file);
    const { job } = await request("/api/material", { method: "POST", body: form });
    for (let n = 0; n < MAX_CHECKS && stillWanted(); n += 1) {
      await new Promise((resolve) => setTimeout(resolve, CHECK_MS));
      if (!stillWanted()) return;
      const result = await request(`/api/material/${job}`);
      if (!stillWanted()) return;
      if (!result.ready) continue;
      reading = null;
      text = result.text;
      if (!$("#topic").value.trim()) $("#topic").value = result.topic;
      say(`Ready: ${file.name}. The exam will come from ${result.cut ? "the first part of it" : "it"}.`);
      return;
    }
    if (stillWanted()) throw new Error("Reading took too long. Try a shorter file.");
  } catch (error) {
    if (!stillWanted()) return;
    clearMaterial();
    say(error.message);
  }
}

async function recordTopic(request, language) {
  const button = $("#say-topic");
  if (recorder) return recorder.stop();
  let stream;
  button.disabled = true;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    $("#topic-status").textContent = "Allow the microphone, or type the topic.";
    return;
  } finally {
    button.disabled = false;
  }
  const chunks = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = ({ data }) => chunks.push(data);
  const limit = setTimeout(() => recorder?.stop(), MAX_TOPIC_MS);
  recorder.onstop = async () => {
    clearTimeout(limit);
    stream.getTracks().forEach((track) => track.stop());
    const form = new FormData();
    form.append("audio", new Blob(chunks, { type: recorder.mimeType }), "recording");
    form.append("language", language());
    recorder = null;
    button.classList.remove("recording");
    button.setAttribute("aria-label", "Say the topic");
    button.disabled = true;
    $("#topic-status").textContent = "Writing down your topic…";
    try {
      const { topic } = await request("/api/topic", { method: "POST", body: form });
      if (topic) $("#topic").value = topic;
      $("#topic-status").textContent = topic ? "" : "Nothing was heard. Try again, or type the topic.";
    } catch (error) {
      $("#topic-status").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };
  recorder.start();
  button.classList.add("recording");
  button.setAttribute("aria-label", "Stop");
  $("#topic-status").textContent = "Say your topic, then tap again.";
}

export function prepareTopic(request, language) {
  $("#file").addEventListener("change", ({ target }) => target.files[0] && addMaterial(target.files[0], request));
  $("#remove").addEventListener("click", clearMaterial);
  $("#say-topic").addEventListener("click", () => recordTopic(request, language));
}
