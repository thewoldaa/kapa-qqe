#!/usr/bin/env node
/**
 * Group word-level timestamps (Whisper JSON) into subtitle lines.
 *
 * Usage:
 *   node scripts/group-words.mjs words.json captions.json --style=roblox
 *   node scripts/group-words.mjs words.json captions.json --style=pop
 *
 * Accepted input shapes:
 *   { words: [{ word, start, end }] }
 *   { segments: [{ words: [{ word, start, end }] }] }
 *   [{ word, start, end }]
 *   whisper.cpp segments: { transcription: [{ text, offsets: { from, to } }] }
 */
import { readFileSync, writeFileSync } from "node:fs";

const args = process.argv.slice(2);
const files = args.filter((a) => !a.startsWith("--"));
const flags = Object.fromEntries(
  args
    .filter((a) => a.startsWith("--"))
    .map((a) => {
      const [k, v = "true"] = a.replace(/^--/, "").split("=");
      return [k, v];
    }),
);

if (files.length < 2) {
  console.error(
    "usage: node scripts/group-words.mjs <words.json> <captions.json> --style=roblox|pop",
  );
  process.exit(1);
}

const style = flags.style ?? "roblox";
if (!["roblox", "pop"].includes(style)) {
  console.error(`unknown style: ${style}`);
  process.exit(1);
}

const PRESETS = {
  roblox: {
    maxWords: 4,
    maxChars: 22,
    maxDuration: 1.6,
    minDuration: 0.45,
    pause: 0.32,
    highlight: true,
  },
  pop: {
    maxWords: 1,
    maxChars: 14,
    maxDuration: 1.1,
    minDuration: 0.3,
    pause: 0.2,
    highlight: false,
  },
};

const cfg = {
  ...PRESETS[style],
  ...(flags["max-words"] ? { maxWords: Number(flags["max-words"]) } : {}),
  ...(flags["max-chars"] ? { maxChars: Number(flags["max-chars"]) } : {}),
  ...(flags.pause ? { pause: Number(flags.pause) } : {}),
};

const raw = JSON.parse(readFileSync(files[0], "utf8"));

/** Walk any JSON and collect objects that look like a timed word. */
const words = [];
const seen = new Set();
const push = (w) => {
  const text = String(w.word ?? w.text ?? "").trim();
  if (!text) return;
  if (typeof w.start !== "number" || typeof w.end !== "number") return;
  if (w.end <= w.start) return;
  const key = `${w.start}:${w.end}:${text}`;
  if (seen.has(key)) return;
  seen.add(key);
  words.push({ text, start: w.start, end: w.end });
};

const visit = (node) => {
  if (Array.isArray(node)) {
    node.forEach(visit);
    return;
  }
  if (!node || typeof node !== "object") return;

  // whisper.cpp uses offsets in milliseconds
  if (node.offsets?.from !== undefined && typeof node.text === "string") {
    const tokens = node.text.trim().split(/\s+/);
    const from = node.offsets.from / 1000;
    const to = node.offsets.to / 1000;
    const step = (to - from) / Math.max(1, tokens.length);
    tokens.forEach((t, i) =>
      push({ word: t, start: from + i * step, end: from + (i + 1) * step }),
    );
    return;
  }

  // Segment objects carry their own start/end/text PLUS a words[] array:
  // descend into the word timings instead of treating the whole segment
  // as one giant "word" (bug: lines came out as entire sentences).
  if (Array.isArray(node.words) && node.words.length > 0) {
    node.words.forEach(visit);
    return;
  }

  if (
    typeof node.start === "number" &&
    typeof node.end === "number" &&
    (node.word ?? node.text)
  ) {
    push(node);
    return;
  }

  for (const value of Object.values(node)) visit(value);
};

visit(raw);
words.sort((a, b) => a.start - b.start);

if (words.length === 0) {
  console.error("no word timestamps found in", files[0]);
  process.exit(1);
}

const cleanWord = (w) =>
  w
    .replace(/[.,!?;:]+$/g, "")
    .replace(/^["“”']+|["“”']+$/g, "")
    .trim();

const lines = [];
let current = [];

const flush = () => {
  if (current.length === 0) return;
  let start = current[0].start;
  let end = current[current.length - 1].end;
  const text = current.map((w) => cleanWord(w.text)).filter(Boolean).join(" ");
  if (!text) {
    current = [];
    return;
  }
  if (end - start < cfg.minDuration) end = start + cfg.minDuration;
  const line = { start: round(start), end: round(end), text };
  // Word timing per line: renderer memakai ini untuk highlight karaoke
  // (kata biru = kata yang SEDANG dibaca), bukan kata terpanjang statis.
  line.words = current
    .map((w) => ({ text: cleanWord(w.text), start: round(w.start), end: round(w.end) }))
    .filter((w) => w.text);

  if (cfg.highlight) {
    const wordsOnly = text.split(" ");
    let best = -1;
    let bestLen = 0;
    wordsOnly.forEach((w, i) => {
      const len = w.replace(/[^\p{L}\p{N}]/gu, "").length;
      if (len > bestLen && len >= 4) {
        best = i;
        bestLen = len;
      }
    });
    if (best >= 0) line.highlight = wordsOnly[best];
  }

  lines.push(line);
  current = [];
};

const round = (n) => Math.round(n * 1000) / 1000;

for (const word of words) {
  const prev = current[current.length - 1];
  const textLen =
    current.map((w) => cleanWord(w.text)).join(" ").length +
    1 +
    cleanWord(word.text).length;
  const gap = prev ? word.start - prev.end : 0;
  const duration = prev ? word.end - current[0].start : 0;

  const shouldBreak =
    current.length > 0 &&
    (current.length >= cfg.maxWords ||
      textLen > cfg.maxChars ||
      gap > cfg.pause ||
      duration > cfg.maxDuration);

  if (shouldBreak) flush();
  current.push(word);
}
flush();

// never let two lines overlap: a 60 fps Sequence cannot show both cleanly
for (let i = 0; i < lines.length - 1; i++) {
  if (lines[i].end > lines[i + 1].start) {
    lines[i].end = Math.max(lines[i].start + 0.08, lines[i + 1].start);
  }
}

const out = { style, lines };
writeFileSync(files[1], JSON.stringify(out, null, 2) + "\n");
console.log(
  `${files[1]}: ${lines.length} lines, ${words.length} words, style=${style}`,
);
