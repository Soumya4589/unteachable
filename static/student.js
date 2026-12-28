// Who is being taught. To add a student: draw their faces like faces.js, add them here, and add the
// same id with their name and pronouns to "students" in app/prompts/character.json.
import { GIRL_FACES } from "./faces-girl.js";
import { FACES } from "./faces.js";

export const STUDENTS = {
  chintu: { name: "Chintu", he: "he", him: "him", his: "his", voices: "boy", faces: FACES },
  chinni: { name: "Chinni", he: "she", him: "her", his: "her", voices: "girl", faces: GIRL_FACES },
};

const capital = (word) => word[0].toUpperCase() + word.slice(1);

// Put the student's name and pronouns into a text, such as "{He} resits only {his} missed ones."
export function fill(text, id) {
  const { name, he, him, his } = STUDENTS[id];
  const words = { name, he, him, his, He: capital(he), His: capital(his) };
  return text.replace(/\{(\w+)\}/g, (all, word) => words[word] ?? all);
}

export const face = (id, scene, mood) => STUDENTS[id].faces[scene][mood];

// Fill every element that has a data-say text, and every picture spot on the first screen.
export function showStudent(id) {
  document.querySelectorAll("[data-say]").forEach((spot) => (spot.textContent = fill(spot.dataset.say, id)));
  document.querySelectorAll("[data-face]").forEach((spot) => {
    spot.innerHTML = face(id, ...spot.dataset.face.split(" "));
  });
}
