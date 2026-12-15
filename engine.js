// Knight's search in the browser, for when there is no Python server, as on GitHub Pages.
// The same steps as knight/text.py and knight/search.py, over the index that
// knight/publish.py cuts into small files: a question only downloads the files of its words.
// tests/test_engine.py checks that both give the same answers.

const PAGE_SIZE = 10;
// Python's \w, and its \b before "c++" and "c#".
const WORD = /(?<![\p{L}\p{N}_])c\+\+|(?<![\p{L}\p{N}_])c#|[\p{L}\p{N}_]+/gu;
const encoder = new TextEncoder();
// The files are plain objects: a word like "constructor" must not find what every object has.
const own = (object, key) => (Object.hasOwn(object, key) ? object[key] : undefined);

// Which file holds a word: FNV-1a over its UTF-8 bytes, as shard() in publish.py.
function shard(word, files) {
  let number = 0x811c9dc5;
  for (const byte of encoder.encode(word)) number = Math.imul(number ^ byte, 0x01000193) >>> 0;
  return (number % files).toString(16).padStart(2, "0");
}

// `read(path)` gives the parsed JSON of a file of the index, like "index/docs.json".
export function createEngine(read) {
  let setup;
  const files = new Map(); // path -> promise of its content, so each file is read once

  function file(path) {
    if (!files.has(path)) {
      files.set(path, read(path).catch((error) => {
        files.delete(path); // try again next time
        throw error;
      }));
    }
    return files.get(path);
  }

  function start() {
    setup ||= Promise.all([file("index/docs.json"), file("index/text.json")]).then(([index, rules]) =>
      ({ ...index, ...makeText(rules, index) }));
    setup.catch(() => { setup = null; });
    return setup;
  }

  function makeText(rules, index) {
    const marks = new RegExp(rules.marks, "gu");
    const front = new RegExp(`^(?:${rules.front})`, "u");
    const wholeFront = new RegExp(`^(?:${rules.front})$`, "u");
    const ignored = new Set(rules.ignored);
    const pairStarts = new Set(Object.keys(rules.pairs).map((pair) => pair.split(" ")[0]));
    const forms = new Map();
    const seen = async (word) =>
      own(await file(`index/v/${shard(word, index.vocabularyFiles)}.json`), word) ?? 0;

    const simple = (text) => text.replace(marks, "").toLowerCase().match(WORD) || [];
    const spell = (word) => {
      word = [...word].map((letter) => own(rules.letters, letter) ?? letter).join("");
      return word.endsWith("اء") && word.length >= 4 ? word.slice(0, -1) : word;
    };
    const bare = (word) => (word.startsWith("ال") && word.length >= 2 + rules.shortest ? word.slice(2) : word);
    const isIgnored = (word) => {
      word = spell(word);
      return ignored.has(word) || ("وف".includes(word[0]) && ignored.has(word.slice(1)));
    };

    async function stem(word) {
      const shortest = rules.shortest;
      let stem = bare(word);
      const longest = stem.match(front)[0].length;
      let common = stem, most = -1;
      for (let cut = 1; cut <= longest; cut++) {
        if (stem.length - cut >= shortest && wholeFront.test(stem.slice(0, cut))) {
          const count = await seen(stem.slice(cut));
          if (count > most) [common, most] = [stem.slice(cut), count]; // the first of the best, as max()
        }
      }
      if (most >= 0 && most >= Math.max(1, await seen(stem))) stem = common;
      for (const ending of rules.endings) {
        const rest = stem.endsWith(ending) ? stem.slice(0, -ending.length) : stem;
        if (shortest <= rest.length && rest.length < stem.length && await seen(rest) >= Math.max(1, await seen(stem))) {
          stem = rest;
          break;
        }
      }
      if (stem.endsWith("ات") && stem.length > shortest) stem = stem.slice(0, -2) + "ه";
      if (stem.endsWith("ه") && stem.length > shortest) stem = stem.slice(0, -1);
      return stem;
    }

    function form(word) {
      if (!forms.has(word)) forms.set(word, stem(spell(word)));
      return forms.get(word);
    }

    // The words of a question, as [[word of the index, as it was typed]].
    async function query(text) {
      let typed = simple(text);
      const kept = typed.filter((word) => !isIgnored(word));
      if (kept.length) typed = kept;
      const words = await Promise.all(simple(typed.join(" ")).map(form));
      const found = [];
      for (let place = 0; place < words.length;) {
        const pair = pairStarts.has(words[place]) && place + 1 < words.length && own(rules.pairs, `${words[place]} ${words[place + 1]}`);
        const count = pair ? 2 : 1;
        found.push([pair || (own(rules.meanings, words[place]) ?? words[place]), typed.slice(place, place + count).join(" ")]);
        place += count;
      }
      return found;
    }

    return { query, arabic: new RegExp(rules.arabic, "u"), rules };
  }

  async function postings(index, word) {
    const flat = own(await file(`index/p/${shard(word, index.postingFiles)}.json`), word) || [];
    const found = [];
    for (let i = 0, doc = 0; i < flat.length; i += 2) found.push([(doc += flat[i]), flat[i + 1]]);
    return found;
  }

  // BM25, as search() in search.py: [[score, page, Map(word -> its share)]], best first.
  async function search(index, text) {
    const { k1, b, sameLanguage } = index.rules;
    const words = await index.query(text);
    const times = new Map();
    for (const [word] of words) times.set(word, (times.get(word) || 0) + 1);
    const lists = await Promise.all([...times.keys()].map((word) => postings(index, word)));
    const arabic = index.arabic.test(text);
    const shares = new Map();
    [...times].forEach(([word, repeat], i) => {
      const found = lists[i];
      const rarity = Math.log(1 + (index.count - found.length + 0.5) / (found.length + 0.5));
      for (const [doc, count] of found) {
        const length = index.docs[doc][3];
        const penalty = 1 - b + b * length / index.averageLength;
        let share = repeat * (rarity * count * (k1 + 1) / (count + k1 * penalty));
        if (arabic && index.docs[doc][2] === "ar") share *= sameLanguage;
        if (!shares.has(doc)) shares.set(doc, new Map());
        shares.get(doc).set(word, share);
      }
    });
    const ranked = [...shares].map(([doc, parts]) => [[...parts.values()].reduce((sum, share) => sum + share, 0), doc, parts]);
    ranked.sort((x, y) => y[0] - x[0] || x[1] - y[1]);
    return { ranked, typed: new Map(words) };
  }

  // The same answer as Engine.answer() in server.py, but with the first lines of each page.
  async function answer(text, lang = "", from = 0) {
    const started = performance.now();
    const index = await start();
    let { ranked, typed } = await search(index, text);
    if (lang) ranked = ranked.filter(([, doc]) => index.docs[doc][2] === lang);
    const results = ranked.slice(from, from + PAGE_SIZE).map(([score, doc, parts]) => {
      const [url, title, language, , minutes, updated, fetched, lines] = index.docs[doc];
      let address = url;
      try { address = decodeURIComponent(url); } catch { /* keep it as it is */ }
      return {
        title, url, lang: language, address: address.replace(/^https:\/\//, ""),
        score: Math.round(score * 1e4) / 1e4, minutes, updated, fetched,
        words: [...parts].map(([word, share]) => [typed.get(word), Math.round(share * 100) / 100])
          .sort((x, y) => y[1] - x[1]),
        snippet: lines ? [[lines, false]] : [],
      };
    });
    return { total: ranked.length, pages: index.count, results, ms: Math.round((performance.now() - started) * 10) / 10 };
  }

  return { answer, search: async (text) => (await search(await start(), text)).ranked };
}
