// Choosing the student's voice. Each one has a saved sample, so listening costs no credits.
// The samples are made by app/samples.py.

const $ = (selector) => document.querySelector(selector);
const PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z" /></svg>';
const STOP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7h10v10H7z" /></svg>';

const sample = new Audio();
let playing = null; // The play button of the sample that can be heard now.

const capital = (word) => word[0].toUpperCase() + word.slice(1);

// "nila_ta_customer" becomes "Nila". Two voices of the same person also show their style.
function nameOf(voice, all) {
  const [name, , style] = voice.split("_");
  const same = all.filter((other) => other.split("_")[0] === name);
  return same.length > 1 ? `${capital(name)} (${style})` : capital(name);
}

export function stopSample() {
  sample.pause();
  if (!playing) return;
  playing.innerHTML = PLAY;
  playing.setAttribute("aria-label", `Play ${playing.dataset.name}`);
  playing = null;
}

async function play(button, file) {
  const wasPlaying = playing === button;
  stopSample();
  $("#voice-status").textContent = "";
  if (wasPlaying) return;
  playing = button;
  button.innerHTML = STOP;
  button.setAttribute("aria-label", `Stop ${button.dataset.name}`);
  sample.src = file;
  try {
    await sample.play();
  } catch (error) {
    // Tapping another voice also ends up here, and that is fine.
    if (error.name === "AbortError" || playing !== button) return;
    stopSample();
    $("#voice-status").textContent = "Could not play that voice. Try again.";
  }
}

sample.addEventListener("ended", stopSample);

// Show the voices of one language, with the first one picked.
export function showVoices(language, voices) {
  stopSample();
  $("#voice-status").textContent = "";
  $("#voices").replaceChildren(
    ...voices.map((voice, n) => {
      const name = nameOf(voice, voices);
      const label = document.createElement("label");
      const input = document.createElement("input");
      Object.assign(input, { type: "radio", name: "voice", value: voice, defaultChecked: n === 0 });
      const text = document.createElement("span");
      text.textContent = name;
      label.append(input, text);

      const button = document.createElement("button");
      button.type = "button";
      button.innerHTML = PLAY;
      button.dataset.name = name;
      button.setAttribute("aria-label", `Play ${name}`);
      button.addEventListener("click", () => play(button, `samples/${language}-${voice}.mp3`));

      const row = document.createElement("div");
      row.append(label, button);
      return row;
    }),
  );
}
