import fs from "node:fs";
import path from "node:path";

const root = process.cwd();
const assets = path.join(root, "assets");
const pub = path.join(root, "public");
const pubAssets = path.join(pub, "assets");

fs.mkdirSync(pubAssets, { recursive: true });

const audioExts = new Set([".mp3", ".wav", ".ogg", ".flac"]);
const entries = fs.existsSync(assets) ? fs.readdirSync(assets, { withFileTypes: true }) : [];
const songs = [];

for (const entry of entries) {
  if (!entry.isFile() || entry.name === ".gitkeep") continue;
  const from = path.join(assets, entry.name);
  const to = path.join(pubAssets, entry.name);
  fs.copyFileSync(from, to);
  const ext = path.extname(entry.name).toLowerCase();
  if (audioExts.has(ext) && entry.name.toLowerCase() !== "hit.wav") {
    songs.push({ file: entry.name });
  }
}

songs.sort((a, b) => a.file.localeCompare(b.file));
fs.writeFileSync(path.join(pub, "songs.json"), JSON.stringify(songs, null, 2) + "\n", "utf8");

const notes = path.join(root, "notes.txt");
if (fs.existsSync(notes)) {
  fs.copyFileSync(notes, path.join(pub, "notes.txt"));
}

// per-song charts: <song-stem>.txt in the project root -> public root
for (const song of songs) {
  const stem = path.basename(song.file, path.extname(song.file));
  const chart = path.join(root, `${stem}.txt`);
  if (fs.existsSync(chart)) {
    fs.copyFileSync(chart, path.join(pub, `${stem}.txt`));
  }
}

console.log(`[sync-assets] ${songs.length} song(s) -> public/`);
