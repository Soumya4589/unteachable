// The fixed lines the student says at the start of a class. Everything else comes from the server.
// The words themselves are in app/prompts/languages, one file for each language.

const ADDRESS = { school: "teacher", office: "partner" }; // What the English translation calls you.

function line(name, { scene, words: texts }, values = {}) {
  const words = { you: texts.address[scene], You: ADDRESS[scene], ...values };
  const put = (text = "") => {
    const done = text.replace(/\{(\w+)\}/g, (_, word) => words[word]);
    return done.charAt(0).toUpperCase() + done.slice(1);
  };
  const { say, show, english } = texts[name];
  return { say: put(say), show: put(show ?? say), english: put(english) };
}

export const hello = (lesson) => ({ ...line("hello", lesson), mood: "happy" });
export const back = (lesson, values) => ({ ...line("back", lesson, values), mood: "sad" });
