// Drawings of the girl student: GIRL_FACES[scene][mood], the same shape as FACES in faces.js.
// She shares Chintu's face and expressions. Only the hair, earrings and clothes are hers.

const BACK_HAIR = {
  school: `<path d="M50 126 Q38 28 120 26 Q202 28 190 126 L182 136 H58z" fill="#1b1420"/>`,
  office: `<path d="M46 140 Q34 26 120 24 Q206 26 194 140 Q198 186 186 214 Q120 236 54 214 Q42 186 46 140z" fill="#1b1420"/>`,
};

const CLOTHES = {
  // The same uniform as Chintu, with a navy pinafore over the shirt.
  school: `<path d="M34 262 Q36 204 92 194 L148 194 Q204 204 206 262z" fill="#e9f2fb"/>
    <path d="M74 262 L80 198 L98 193 L102 236 H138 L142 193 L160 198 L166 262z" fill="#23417a"/>
    <path d="M92 192 L120 216 L104 230 L82 200z M148 192 L120 216 L136 230 L158 200z" fill="#fff" stroke="#b8cbe0" stroke-width="2"/>
    <path d="M114 214 h12 l4 22 h-20z" fill="#c4314b"/>`,
  // A teal kurta and an ID card.
  office: `<path d="M34 262 Q36 204 92 194 L148 194 Q204 204 206 262z" fill="#14807a"/>
    <path d="M94 192 L120 240 L146 192z" fill="#8a4f2c"/>
    <path d="M90 193 L120 246 L150 193" fill="none" stroke="#ffc233" stroke-width="6" stroke-linejoin="round"/>
    <path d="M80 198 L110 250 M160 198 L130 250" stroke="#16263d" stroke-width="5"/>
    <rect x="102" y="242" width="36" height="24" rx="4" fill="#fff"/>
    <circle cx="112" cy="253" r="5" fill="#a8623a"/>
    <path d="M122 250 h10 M122 257 h8" stroke="#4c5d74" stroke-width="3"/>`,
};

const HEAD = `<path d="M104 170 h32 v24 q-16 16 -32 0z" fill="#8a4f2c"/>
    <circle cx="56" cy="118" r="17" fill="#a8623a"/>
    <circle cx="184" cy="118" r="17" fill="#a8623a"/>
    <path d="M51 112 q9 5 4 13 M189 112 q-9 5 -4 13" fill="none" stroke="#7d4526" stroke-width="3.5" stroke-linecap="round"/>
    <rect x="60" y="48" width="120" height="136" rx="56" fill="#a8623a"/>`;

const FRONT_HAIR = {
  // A centre parting and two plaits, folded up and tied with red ribbons.
  school: `<path d="M120 34 Q50 26 52 112 Q61 106 64 94 Q80 54 120 45 Q160 54 176 94 Q179 106 188 112 Q190 26 120 34z" fill="#1b1420"/>
    <path d="M120 31 V46" stroke="#a8623a" stroke-width="3" stroke-linecap="round"/>
    <g><path d="M44 132 Q24 140 26 166 Q22 190 32 206 Q44 214 54 204 Q62 188 56 166 Q60 146 54 134z" fill="#1b1420"/>
    <path d="M30 158 q12 10 26 -2 M28 178 q14 10 29 -2 M31 197 q12 8 24 -3" fill="none" stroke="#4a3b52" stroke-width="3" stroke-linecap="round"/>
    <path d="M46 136 Q22 116 20 134 Q20 152 46 138 Q70 154 72 138 Q70 120 46 136z" fill="#e23d56"/>
    <circle cx="46" cy="137" r="6" fill="#b3263e"/></g>
    <g transform="matrix(-1 0 0 1 240 0)"><path d="M44 132 Q24 140 26 166 Q22 190 32 206 Q44 214 54 204 Q62 188 56 166 Q60 146 54 134z" fill="#1b1420"/>
    <path d="M30 158 q12 10 26 -2 M28 178 q14 10 29 -2 M31 197 q12 8 24 -3" fill="none" stroke="#4a3b52" stroke-width="3" stroke-linecap="round"/>
    <path d="M46 136 Q22 116 20 134 Q20 152 46 138 Q70 154 72 138 Q70 120 46 136z" fill="#e23d56"/>
    <circle cx="46" cy="137" r="6" fill="#b3263e"/></g>`,
  // Loose hair with a side parting, tucked behind her ears.
  office: `<path d="M92 32 Q48 40 52 112 Q61 106 64 96 Q74 58 94 44 Q160 46 176 94 Q179 106 188 112 Q194 22 92 32z" fill="#1b1420"/>
    <circle cx="54" cy="137" r="4.5" fill="#ffc233"/><circle cx="186" cy="137" r="4.5" fill="#ffc233"/>`,
};

// Everything that changes with the mood: nose, eyes, brows, mouth and the talking mouth.
const MOODS = {
  confused: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="96" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="100" cy="107" r="5.5" fill="#1b1420"/>
    <ellipse cx="144" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="148" cy="107" r="5.5" fill="#1b1420"/>
    <path d="M82 92 Q96 86 108 93 M132 82 Q146 72 158 82" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><path d="M106 152 q8 -7 15 0 t15 -2" fill="none" stroke="#1b1420" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>`,
  happy: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="96" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="96" cy="111" r="5.5" fill="#1b1420"/>
    <ellipse cx="144" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="144" cy="111" r="5.5" fill="#1b1420"/>
    <path d="M84 88 Q96 80 108 88 M132 88 Q144 80 156 88" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><path d="M98 143 Q120 172 142 143 Z" fill="#1b1420"/>
    <path d="M103 145 h34 l-4 6 h-26z" fill="#fff"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>`,
  laugh: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <path d="M84 114 Q96 100 108 114 M132 114 Q144 100 156 114" fill="none" stroke="#1b1420" stroke-width="5" stroke-linecap="round"/>
    <path d="M84 90 Q96 80 108 88 M132 88 Q144 80 156 90" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><path d="M92 138 Q120 184 148 138 Z" fill="#1b1420"/>
    <path d="M97 140 h46 l-5 8 h-36z" fill="#fff"/>
    <path d="M108 159 q12 -9 24 0 q-12 11 -24 0z" fill="#e0697a"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>`,
  sigh: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="96" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="96" cy="116" r="5.5" fill="#1b1420"/>
    <ellipse cx="144" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="144" cy="116" r="5.5" fill="#1b1420"/>
    <path d="M83 110 a13 14 0 0 1 26 0z M131 110 a13 14 0 0 1 26 0z" fill="#8a4f2c"/>
    <path d="M84 92 L108 94 M132 94 L156 92" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><path d="M108 152 h24" fill="none" stroke="#1b1420" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M146 158 q12 -6 20 2 q10 -5 14 3" fill="none" stroke="#8fb7c9" stroke-width="4" stroke-linecap="round"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>`,
  whisper: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="96" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="90" cy="112" r="5.5" fill="#1b1420"/>
    <ellipse cx="144" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="138" cy="112" r="5.5" fill="#1b1420"/>
    <path d="M84 91 Q96 85 108 91 M132 91 Q144 85 156 91" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><ellipse cx="108" cy="150" rx="7" ry="6" fill="#1b1420"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>
    <path d="M124 176 q-6 -26 4 -38 q6 -4 9 3 q8 -7 12 2 q8 -3 9 6 q3 20 -12 32z" fill="#b06a3f" stroke="#7d4526" stroke-width="3"/>`,
  panic: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="96" cy="112" rx="13" ry="16" fill="#fff"/>
    <circle cx="96" cy="112" r="3.5" fill="#1b1420"/>
    <ellipse cx="144" cy="112" rx="13" ry="16" fill="#fff"/>
    <circle cx="144" cy="112" r="3.5" fill="#1b1420"/>
    <path d="M80 90 Q92 76 108 80 M132 80 Q148 76 160 90" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><rect x="99" y="143" width="42" height="17" rx="7" fill="#fff" stroke="#1b1420" stroke-width="4"/>
    <path d="M109 144 v15 M120 144 v15 M131 144 v15" stroke="#1b1420" stroke-width="2.5"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>
    <path d="M170 78 q11 16 0 21 q-11 -5 0 -21z" fill="#6db9ea"/>`,
  sad: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="96" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="96" cy="116" r="5.5" fill="#1b1420"/>
    <ellipse cx="144" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="144" cy="116" r="5.5" fill="#1b1420"/>
    <path d="M82 94 L106 84 M134 84 L158 94" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><path d="M104 158 Q120 143 136 158" fill="none" stroke="#1b1420" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>`,
  angry: `<path d="M117 122 q-8 14 4 15" fill="none" stroke="#7d4526" stroke-width="4" stroke-linecap="round"/>
    <ellipse cx="96" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="96" cy="113" r="5.5" fill="#1b1420"/>
    <ellipse cx="144" cy="112" rx="11" ry="13" fill="#fff"/>
    <circle cx="144" cy="113" r="5.5" fill="#1b1420"/>
    <path d="M84 84 L108 94 M132 94 L156 84" fill="none" stroke="#1b1420" stroke-width="6" stroke-linecap="round"/>
    <g class="mouth"><path d="M105 154 Q120 146 135 154" fill="none" stroke="#1b1420" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
    </g><ellipse class="talk" cx="120" cy="152" rx="15" ry="5" fill="#1b1420"/>`,
};

const draw = (scene, mood) =>
  `<svg role="img" aria-label="Student looking ${mood}" viewBox="0 0 240 262" preserveAspectRatio="xMidYMax meet">
    ${BACK_HAIR[scene]}
    ${CLOTHES[scene]}
    ${HEAD}
    ${FRONT_HAIR[scene]}
    ${MOODS[mood]}
  </svg>`;

const scene = (name) => Object.fromEntries(Object.keys(MOODS).map((mood) => [mood, draw(name, mood)]));

export const GIRL_FACES = { school: scene("school"), office: scene("office") };
