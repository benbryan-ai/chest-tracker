// The counting rules for the console page. They are kept apart from the page so they can be tested.
// Messages match what the Windows app posts, so the group's bot reads them the same way.

const HOOK = /^https:\/\/(?:(?:ptb|canary)\.)?discord(?:app)?\.com\/api\/webhooks\/\d+\/[\w-]+$/;

function validHook(url) { return HOOK.test(url); }

// "📦 chests (+1)"
function deltaMessage(amount) {
  return "\u{1F4E6} chests (" + (amount >= 0 ? "+" : "-") + Math.abs(amount) + ")";
}

// "📊 <t:START:f> · 5 chests · 3 opened · 2 broken · 0 treasures"
function statsMessage(startSeconds, chests, broken) {
  const b = Math.min(broken, chests);
  const noun = (n, word) => n + " " + word + (n === 1 ? "" : "s");
  return "\u{1F4CA} <t:" + Math.floor(startSeconds) + ":f> · " + noun(chests, "chest") + " · " +
    (chests - b) + " opened · " + b + " broken · 0 treasures";
}

// The state is { total, taps: ["o","b",...] for the match in progress, start: seconds or null, pending: change not yet
// sent, lines: finished-match lines not yet sent }.
function emptyState() { return { total: 0, taps: [], start: null, pending: 0, lines: [] }; }

function tap(state, kind, nowSeconds) {
  if (!state.taps.length) state.start = nowSeconds;
  state.taps.push(kind === "b" ? "b" : "o");
  state.total += 1;
  state.pending += 1;
  return state;
}

function undo(state) {
  if (!state.taps.length) return state;
  state.taps.pop();
  state.total = Math.max(0, state.total - 1);
  state.pending -= 1;
  if (!state.taps.length) state.start = null;
  return state;
}

// Finish the match: queue its stats line (a match with no chests isn't sent) and start a fresh one.
function endMatch(state) {
  const chests = state.taps.length;
  if (chests >= 1 && chests <= 600 && state.start !== null) {
    state.lines.push(statsMessage(state.start, chests, state.taps.filter(t => t === "b").length));
  }
  state.taps = [];
  state.start = null;
  return state;
}

// What to send next: the change in chests first, then any finished-match lines.
function nextMessage(state) {
  if (state.pending !== 0) {
    const amount = state.pending;  // taps made while this is sending stay pending
    return { content: deltaMessage(amount), done: s => { s.pending -= amount; } };
  }
  if (state.lines.length) { const line = state.lines[0]; return { content: line, done: s => { s.lines.shift(); } }; }
  return null;
}

if (typeof module !== "undefined") {
  module.exports = { validHook, deltaMessage, statsMessage, emptyState, tap, undo, endMatch, nextMessage };
}
