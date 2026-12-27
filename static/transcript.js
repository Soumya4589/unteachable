// Saves what happens in a test round to a file on the server's computer. See app/transcript.py.
import { STUDENTS } from "./student.js";

let on = false;
let queue = Promise.resolve(); // One at a time, so the lines stay in order.

export const saveTranscripts = (isOn) => (on = isOn);

const two = (number) => String(number).padStart(2, "0");

// The file's name is the time the lesson started, such as 2026-12-27_10-45-12.
export function transcriptName(now = new Date()) {
  const date = [now.getFullYear(), two(now.getMonth() + 1), two(now.getDate())].join("-");
  return `${date}_${[now.getHours(), now.getMinutes(), now.getSeconds()].map(two).join("-")}`;
}

export function record(lesson, ...lines) {
  if (!on) return;
  const text = lines.filter(Boolean).join("\n");
  queue = queue
    .then(() =>
      fetch("/api/transcript", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: lesson.transcript, text }),
        keepalive: true, // Finish even if the page is being closed.
      }),
    )
    .then((response) => {
      if (!response.ok) console.warn("The transcript missed a step:", text);
    })
    .catch((error) => console.warn("The transcript missed a step:", error)); // Never disturb the lesson.
}

// What the student said, with the English below it when there is one.
export const said = ({ show, english, mood }, { student }) => `**${STUDENTS[student].name}** (${mood}): ${show}${english ? `  \n_${english}_` : ""}`;
