// The live link limits how much each visitor can use. The server gives every round a pass, and
// each call that costs credits must show it. When the limits are off, the pass is empty.

const FREE = ["/api/health", "/api/languages", "/api/round"];

let pass = "";
let asking = null; // The current round's pass, on its way or here. Null before the round starts.

async function askForRound(send) {
  // The old pass goes along, so that the server can close that round.
  const { round } = await send("/api/round", { method: "POST", headers: { "X-Round": pass } });
  pass = round;
}

// Adding material or saying the topic already starts the round, and the lesson goes on in it.
export function startRound(send) {
  asking ??= askForRound(send).catch((error) => {
    asking = null;
    throw error;
  });
  return asking;
}

export function endRound() {
  asking = null;
}

// Send a request with the pass. If the server forgot it, such as after a restart, get another once.
export async function sendWithPass(send, path, options = {}) {
  if (FREE.includes(path)) return send(path, options);
  const go = async () => {
    await startRound(send);
    return send(path, { ...options, headers: { ...options.headers, "X-Round": pass } });
  };
  const used = asking;
  try {
    return await go();
  } catch (error) {
    if (error.status !== 401) throw error;
    if (asking === used || !used) endRound(); // Another call may already have asked.
    return go();
  }
}
