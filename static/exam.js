// The exam and the report card. app.js runs the lesson and lends this file its voice and server helpers.
import { face, fill } from "./student.js";
import { record, said } from "./transcript.js";

const $ = (selector) => document.querySelector(selector);
const EXAMINER = { school: "Headmaster asks", office: "Senior engineer asks" };
const PASS = 6; // Out of 10.

let sitting = null; // The exam being taken now, or null.

// ---------- The paper ----------

// Ask for the basic questions as soon as the lesson starts, so they can't be bent to fit the teaching.
export function writeBasics(lesson, postJson) {
  const { language, topic, depth, material } = lesson;
  const asking = postJson("/api/exam/basics", { language, topic, depth, material });
  lesson.basics = asking;
  asking.catch(() => {
    if (lesson.basics === asking) lesson.basics = null; // The exam will ask again.
  });
}

// The first exam adds questions on what was taught. A resit keeps the same paper.
async function getPaper({ lesson, tools, notes }) {
  if (lesson.paper) return lesson.paper;
  if (!lesson.basics) writeBasics(lesson, tools.postJson);
  const { language, topic, depth, material } = lesson;
  const basics = await lesson.basics;
  lesson.paper = await tools.postJson("/api/exam/paper", { language, topic, depth, material, notes, basics });
  return lesson.paper;
}

// ---------- The exam ----------

export function openExam(lesson, tools) {
  sitting = {
    lesson,
    tools,
    number: 0, // The question on screen, counting from 0.
    questions: [], // All five on a first exam, or only the missed ones on a resit.
    answers: [], // What gets marked.
    replies: [], // What he said to each question.
    notes: lesson.notes.filter(({ gone }) => !gone).map(({ text }) => text),
  };
  $("#sit").hidden = false;
  $("#report").hidden = true;
  $("#examiner").textContent = EXAMINER[lesson.scene];
  ask();
}

export function closeExam() {
  sitting = null;
  $("#sit").hidden = true;
  $("#report").hidden = true;
}

function showQuestion({ question, spoken }) {
  const { number, questions, lesson } = sitting;
  $("#sit-count").textContent = `${number + 1} of ${questions.length}`;
  $("#sit-steps").replaceChildren(
    ...questions.map((_, n) => {
      const step = document.createElement("i");
      step.classList.toggle("done", n <= number);
      return step;
    }),
  );
  $("#question").textContent = spoken;
  $("#question-english").textContent = spoken === question ? "" : question;
  $(".hall .bubble").hidden = true;
  $("#sit-face").innerHTML = face(lesson.student, lesson.scene, "confused");
  $("#source").textContent = "";
}

function showAnswer({ show, english, mood, lines }) {
  const { lesson } = sitting;
  $(".hall .bubble").hidden = false;
  $(".hall .bubble").classList.toggle("long", show.length > 90);
  $("#answer").textContent = show;
  $("#answer-english").textContent = lesson.language === "english" ? "" : english;
  $("#sit-face").innerHTML = face(lesson.student, lesson.scene, mood);
  $("#source").textContent = lines.slice(0, 2).join(". ") || "Nothing about this.";
  $("#source").classList.toggle("none", !lines.length);
}

function setNext(label, action) {
  $("#next").textContent = label;
  $("#next").disabled = !action;
  $("#next").onclick = action;
}

// One question: the examiner asks, then Chintu answers from his notebook.
async function ask() {
  const current = sitting;
  const { lesson, tools } = current;
  const stillHere = () => sitting === current;
  setNext("Next question", null);
  $("#sit-status").textContent = "You can only listen now.";
  try {
    if (!current.questions.length) {
      $("#question").textContent = "Getting the question paper…";
      $("#question-english").textContent = "";
      $(".hall .bubble").hidden = true;
      $("#sit-face").innerHTML = face(lesson.student, lesson.scene, "panic");
      $("#sit-count").textContent = "";
      $("#source").textContent = "";
      const paper = await getPaper(current);
      if (!stillHere()) return;
      // lesson.results holds the last report, one result for each question on the paper.
      current.questions = paper.filter((_, n) => !lesson.results || lesson.results[n].marks < 2);
      record(lesson, lesson.results ? "## Resit" : "## Exam");
    }
    const asked = current.questions[current.number];
    showQuestion(asked);
    // He thinks while the examiner is still talking, so there is less waiting.
    const thinking = tools.postJson("/api/exam/answer", {
      language: lesson.language,
      topic: lesson.topic,
      scene: lesson.scene,
      student: lesson.student,
      question: asked.question,
      key: asked.key, // Only to check that he doesn't blurt out what he was never taught.
      notes: current.notes,
      earlier: current.replies.map((reply) => reply.say), // So he doesn't repeat a joke.
    });
    const answering = thinking.then(async (answer) => ({
      answer,
      voice: stillHere() ? await tools.getVoice(answer.say, lesson.voice).catch(() => null) : null,
    }));
    answering.catch(() => {}); // Handled below, after the examiner has finished.
    await say(tools.getVoice(asked.spoken, tools.examinerVoice), null, stillHere);
    if (!stillHere()) return;
    const { answer, voice } = await answering;
    if (!stillHere()) return;
    current.answers.push({ question: asked.question, key: asked.key, lines: answer.lines });
    current.replies.push(answer);
    record(
      lesson,
      `**${EXAMINER[lesson.scene]}:** ${asked.spoken}${asked.spoken === asked.question ? "" : `  \n_${asked.question}_`}\n`,
      `${said(answer, lesson)}\n`,
      `- Notebook: ${answer.lines.join(". ") || "nothing about this"}`,
      `- Answer key: ${asked.key}`,
    );
    showAnswer(answer);
    const last = current.number === current.questions.length - 1;
    if (last) mark(); // Starts now, so the marks are usually ready when he stops talking.
    if (voice) await say(voice, $("#sit-face"), stillHere);
    if (!stillHere()) return;
    if (last) setNext(fill("See {his} marks", lesson.student), showMarks);
    else
      setNext("Next question", () => {
        current.number += 1;
        ask();
      });
  } catch (error) {
    if (!stillHere()) return;
    $("#sit-status").textContent = error.message;
    record(lesson, `_(Problem: ${error.message})_`);
    setNext("Try again", ask);
  }
}

// Losing the sound shouldn't stop the exam, because everything is also on the screen.
async function say(voice, face, stillHere) {
  try {
    const ready = await voice;
    if (stillHere()) await sitting.tools.play(ready, face);
  } catch {
    if (stillHere()) $("#sit-status").textContent = "The sound didn’t play, so read along.";
  }
}

// ---------- The marks ----------

function mark() {
  const { lesson, tools, answers } = sitting;
  const heard = lesson.messages.filter(({ role, aside }) => role === "user" && !aside).map(({ content }) => content);
  sitting.marks = tools.postJson("/api/exam/marks", {
    topic: lesson.topic,
    student: lesson.student,
    answers,
    heard: heard.slice(-60),
    notes: sitting.notes,
  });
  sitting.marks.catch(() => {}); // Shown by showMarks.
}

async function showMarks() {
  const current = sitting;
  setNext("Marking…", null);
  try {
    const { marks } = await current.marks;
    const { paper } = current.lesson;
    // Keep his words with each mark, so the second class can go back to them.
    const results = marks.map((result, n) => ({
      ...result,
      ...current.questions[n],
      said: current.replies[n].say,
      show: current.replies[n].show,
      answered: current.replies[n].lines.length > 0,
    }));
    if (sitting === current) showReport(paper, results);
  } catch (error) {
    if (sitting !== current) return;
    $("#sit-status").textContent = error.message;
    setNext("Try again", () => {
      mark();
      showMarks();
    });
  }
}

// Put new marks in place of the old ones. A resit can't lose marks he already had.
function combine(old, marks) {
  if (!old) return marks;
  const resat = [...marks];
  return old.map((result) => {
    if (result.marks === 2) return result;
    const again = resat.shift();
    return again.marks >= result.marks ? again : result;
  });
}

const addUp = (results) => results.reduce((sum, { marks }) => sum + marks, 0);

function showReport(questions, newMarks) {
  const { lesson, tools } = sitting;
  const before = lesson.results;
  const marks = combine(before, newMarks);
  lesson.results = marks;
  const total = addUp(marks);
  const full = questions.length * 2;
  record(
    lesson,
    `## Report card: ${total}/${full}\n`,
    ...marks.map(({ marks: got, reason }, n) => `- ${got}/2 ${questions[n].question} ${reason}`),
  );
  $("#total").innerHTML = `${total}<small>/${full}</small>`;
  $("#report-face").innerHTML = face(lesson.student, lesson.scene, total === full ? "laugh" : total >= PASS ? "happy" : "sad");
  $("#marks").replaceChildren(
    ...marks.map(({ marks: got, reason }, n) => {
      const row = document.createElement("li");
      const text = document.createElement("div");
      const title = document.createElement("h2");
      title.textContent = questions[n].spoken;
      const why = document.createElement("p");
      why.textContent = reason;
      text.append(title, why);
      const score = document.createElement("b");
      score.textContent = `${got}/2`;
      score.className = `got${got}`;
      row.append(text, score);
      return row;
    }),
  );
  const lost = marks.filter(({ marks: got }) => got < 2);
  const change = before && total > addUp(before) ? `Up from ${addUp(before)}. ` : "";
  const passed = total >= PASS ? "{He} passed! " : `{He} needs ${PASS} to pass. `;
  const next = lost.length === 1 ? "Teach the one that lost marks. {He} resits only that." : `Teach the ${lost.length} that lost marks. {He} resits only those.`;
  $("#advice").textContent = fill(change + (lost.length ? passed + next : "Full marks. You taught all of it."), lesson.student);
  $("#again").hidden = !lost.length;
  $("#again").textContent = lost.length === 1 ? "Teach that again" : "Teach those again";
  $("#again").onclick = () => {
    closeExam();
    tools.teachAgain();
  };
  $("#finish").onclick = tools.leave;
  $("#sit").hidden = true;
  $("#report").hidden = false;
  $("#marks").scrollTop = 0;
}

$("#sit-leave").addEventListener("click", () => {
  sitting?.tools.stop();
  sitting?.tools.leave();
});
