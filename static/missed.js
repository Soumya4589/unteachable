// The "To fix" page beside the notebook in the second class: each exam question that lost marks,
// what the student said, what was missing, and the full answer behind a tap. It also opens the
// pages of the desk, one of which shows the player's own study material.
import { fill } from "./student.js";

const $ = (selector) => document.querySelector(selector);

export const missedOnes = (lesson) => (lesson.results ?? []).filter(({ marks }) => marks < 2);

// What the server needs so that the student remembers the exam.
export function pastExam(lesson) {
  if (!lesson.results) return null;
  return {
    total: lesson.results.reduce((sum, { marks }) => sum + marks, 0),
    full: lesson.results.length * 2,
    missed: missedOnes(lesson).map(({ question, key, said, answered, marks, covered }) => ({
      question,
      key,
      said,
      answered,
      marks,
      covered: Boolean(covered),
    })),
  };
}

function openPage(name) {
  $("#fix").hidden = name !== "fix";
  $(".notebook").hidden = name !== "notes";
  $("#material").hidden = name !== "material";
  $("#tab-material").setAttribute("aria-pressed", name === "material");
  $("#tab-fix").setAttribute("aria-pressed", name === "fix");
  $("#tab-notes").setAttribute("aria-pressed", name === "notes");
}

function element(tag, text, className = "") {
  const made = document.createElement(tag);
  made.textContent = text;
  made.className = className;
  return made;
}

function row(item, lesson) {
  const made = document.createElement("li");
  made.classList.toggle("covered", Boolean(item.covered));
  const answer = document.createElement("details");
  answer.open = Boolean(item.open);
  answer.addEventListener("toggle", () => (item.open = answer.open)); // Stay open when the list is drawn again.
  answer.append(element("summary", "Show the answer"), element("p", item.key));
  made.append(
    element("h3", item.spoken),
    element("p", item.covered ? "Explained" : `${item.marks}/2`, "state"),
    element("p", fill(`{He} said: ${item.show}`, lesson.student)),
    element("p", `What was missing: ${item.reason}`),
    answer,
  );
  return made;
}

export function showMissed(lesson) {
  const missed = lesson.second ? missedOnes(lesson) : [];
  $("#tabs").hidden = !missed.length && !lesson.material;
  $("#tab-fix").hidden = !missed.length;
  $("#tab-material").hidden = !lesson.material;
  $(".desk").classList.toggle("roomy", missed.length > 0);
  const left = missed.filter(({ covered }) => !covered).length;
  $("#tab-fix").textContent = left ? `To fix (${left})` : "All explained";
  $("#fix ul").replaceChildren(...missed.map((item) => row(item, lesson)));
}

export function openMissed(lesson) {
  showMissed(lesson);
  $("#material").textContent = lesson.material;
  openPage(lesson.second ? "fix" : "notes");
  $("#fix").scrollTop = 0;
}

$("#tab-fix").addEventListener("click", () => openPage("fix"));
$("#tab-notes").addEventListener("click", () => openPage("notes"));
$("#tab-material").addEventListener("click", () => openPage("material"));
