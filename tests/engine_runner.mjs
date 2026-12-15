// Runs web/engine.js under Node, for tests/test_engine.py.
//   node tests/engine_runner.mjs SITE_FOLDER < questions.json
// Prints, for each question: the number of pages found, the best ten as [page, score],
// and the words of the question as the engine reads them.
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [site] = process.argv.slice(2);
const { createEngine } = await import(pathToFileURL(join(import.meta.dirname, "..", "web", "engine.js")));
const engine = createEngine(async (path) => JSON.parse(await readFile(join(site, path), "utf-8")));

let input = "";
for await (const chunk of process.stdin) input += chunk;
const answers = [];
for (const question of JSON.parse(input)) {
  const ranked = await engine.search(question);
  const first = await engine.answer(question);
  answers.push({ total: ranked.length, best: ranked.slice(0, 10).map(([score, doc]) => [doc, score]),
                 shown: first.results.map((result) => result.title), words: first.results[0]?.words ?? [] });
}
process.stdout.write(JSON.stringify(answers));
