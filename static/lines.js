// The fixed lines the student says at the start of a class. Everything else comes from the server.

// What the student calls you. The Tamil voices say "Pal" like "Paul", so mixed and Tamil lines use
// "partner". Keep these the same as "address" in app/prompts/character.json.
const ADDRESS = {
  school: { tanglish: "teacher", tamil: "டீச்சர்", english: "teacher" },
  office: { tanglish: "partner", tamil: "பார்ட்னர்", english: "Pal" },
};

const HELLO = {
  tanglish: { say: "வணக்கம் {you}! Notebook ready. இன்னைக்கு என்ன topic?", show: "Vanakkam {you}! Notebook ready. Innaikku enna topic?", english: "Hello {You}! My notebook is ready. What’s today’s topic?" },
  tamil: { say: "வணக்கம் {you}! நோட்டு ரெடி. இன்னைக்கு என்ன பாடம்?", english: "Hello {You}! My notebook is ready. What’s today’s lesson?" },
  english: { say: "Hello {you}! My notebook is ready. What are we learning today?" },
};

// The start of the second class: the marks, and the question that went worst.
const BACK = {
  tanglish: { say: "{you}, exam-ல {full}-க்கு {total} தான்! “{question}”-ன்னு கேட்டாங்க, சரியா சொல்ல தெரியல. அத திரும்ப சொல்லி குடுங்க!", show: "{you}, exam-la {full}-kku {total} dhaan! “{question}”-nnu kettaanga, sariyaa solla theriyala. Adha thirumba solli kudunga!", english: "{You}, I got only {total} out of {full} in the exam! They asked that, and I couldn’t answer it well. Please teach me that again!" },
  tamil: { say: "{you}, பரீட்சையில {full}-க்கு {total} தான்! “{question}”-ன்னு கேட்டாங்க, சரியா சொல்ல தெரியல. அத திரும்ப சொல்லி குடுங்க!", english: "{You}, I got only {total} out of {full} in the exam! They asked that, and I couldn’t answer it well. Please teach me that again!" },
  english: { say: "{you}, I got only {total} out of {full} in the exam! They asked, “{question}” and I couldn’t answer it well. Can you teach me that again?" },
};

function line(lines, { scene, language }, values = {}) {
  const words = { you: ADDRESS[scene][language], You: ADDRESS[scene].tanglish, ...values };
  const put = (text = "") => {
    const done = text.replace(/\{(\w+)\}/g, (_, word) => words[word]);
    return done.charAt(0).toUpperCase() + done.slice(1);
  };
  const { say, show, english } = lines[language];
  return { say: put(say), show: put(show ?? say), english: put(english) };
}

export const hello = (lesson) => ({ ...line(HELLO, lesson), mood: "happy" });
export const back = (lesson, values) => ({ ...line(BACK, lesson, values), mood: "sad" });
