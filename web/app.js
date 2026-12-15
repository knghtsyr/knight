import { createStage } from "./rider.js";
import { createTactics } from "./tactics.js";
import { createEngine } from "./engine.js";

const $ = (selector) => document.querySelector(selector);
const input = $("#q"), list = $("#results"), status = $("#status"), more = $("#more");
const langButtons = [...document.querySelectorAll("nav button")];
let request; // the search in flight, cancelled when a newer one starts

// The address bar holds the state, so Back, reload and shared links all work.
const read = () => {
  const params = new URLSearchParams(location.search);
  return { q: (params.get("q") || "").trim(), lang: params.get("lang") || "" };
};
function go(q, lang) {
  const params = new URLSearchParams({ q });
  if (lang) params.set("lang", lang);
  history.pushState(null, "", "?" + params);
  render();
}

// Page text is always added as text, never as HTML, so a crawled page can't inject code.
function make(tag, props = {}, ...children) {
  const element = Object.assign(document.createElement(tag), props);
  element.append(...children);
  return element;
}

// How strong a match is next to the best one, as one rank of a chess board, and in words.
let best = 1;
function strength(score) {
  const filled = Math.max(1, Math.round((score / best) * 8));
  const rank = make("span", { className: "rank", ariaHidden: "true" });
  for (let i = 0; i < 8; i++) rank.append(make("i", { className: i < filled ? "on" : "" }));
  const words = filled >= 6 ? "تطابق قوي" : filled >= 3 ? "تطابق متوسط" : "تطابق ضعيف";
  return make("span", { className: "strength" }, rank, words);
}

// Dates in the months people use here, with the digits of the rest of the page.
const day = new Intl.DateTimeFormat("ar-SY-u-nu-latn", { day: "numeric", month: "long", year: "numeric" });
const dated = (iso) => day.format(new Date(iso + "T12:00:00"));

function when(result) {
  if (result.updated) {
    const years = (Date.now() - new Date(result.updated)) / 3.156e10;
    return make("span", { className: years >= 4 ? "old" : "", title: years >= 4
      ? "الصفحة ما تعدّلت من زمان، فممكن معلوماتها تكون قديمة" : "التاريخ يلي كاتبه الموقع على الصفحة" },
      `آخر تعديل ${dated(result.updated)}`);
  }
  return result.fetched &&
    make("span", { title: "الموقع ما كتب تاريخ على الصفحة، فهاد اليوم يلي نزّلناها فيه" }, `نزّلناها ${dated(result.fetched)}`);
}

// The site, and under it the path to the page like a trail of folders.
function source(address) {
  const [host, ...path] = address.replace(/[?#].*/, "").split("/").filter(Boolean);
  const name = host.replace(/^www\./, "");
  return make("div", { className: "source" },
    make("span", { className: "badge", ariaHidden: "true" }, name[0].toUpperCase()),
    make("bdi", { className: "site" }, name),
    make("bdi", { className: "path" }, path.slice(-3).map((part) => part.replace(/_/g, " ")).join(" › ")));
}

function card(result) {
  const top = result.words[0]?.[1];
  const bars = make("div", { className: "bars" });
  for (const [word, share] of result.words) {
    const bar = make("i");
    bar.style.width = Math.max(2, (share / top) * 100) + "%";
    bars.append(make("bdi", {}, word), bar, make("b", {}, share.toFixed(2)));
  }
  const why = make("div", { className: "why" }, make("p", {},
    "قديش زادت كل كلمة من سؤالك علامة هالصفحة. الكلمة النادرة بتزيد أكتر، والصفحة الطويلة ما بتربح لأنها طويلة بس."), bars);
  // English cards read from the left as a whole: title, text and strength.
  const facts = make("div", { className: "facts", dir: "rtl" }, when(result) || "",
    make("span", {}, `قراءة ${result.minutes} ${result.minutes > 2 && result.minutes < 11 ? "دقايق" : "دقيقة"}`),
    result.lang === "en" ? make("span", {}, "بالإنكليزي") : "");
  return make("li", { dir: result.lang === "ar" ? "rtl" : "ltr" },
    source(result.address),
    make("h2", { dir: "auto" }, make("a", { href: result.url }, result.title)),
    make("p", { className: "snippet" },
      ...result.snippet.map(([text, hit]) => (hit ? make("mark", {}, text) : text))),
    make("div", { className: "foot", dir: "rtl" }, facts,
      make("details", {}, make("summary", {}, strength(result.score), make("span", { className: "ask" }, "ليش؟")), why)));
}

// Knight runs two ways: with its Python server (python -m knight.server), or as plain files,
// as on GitHub Pages, where the page searches the index by itself with engine.js.
// knight/publish.py marks the page of plain files, so it doesn't ask a server that isn't there.
const server = document.querySelector('meta[name="knight"][content="static"]') ? Promise.resolve(false) : fetch("api/search?q=").then(
  (response) => response.ok && response.headers.get("content-type")?.startsWith("application/json"),
  () => false);
const engine = createEngine(async (path) => {
  const response = await fetch(path);
  if (!response.ok) throw new Error(response.status);
  return response.json();
});
async function ask(q, lang, start, signal) {
  if (!(await server)) {
    const data = await engine.answer(q, lang, start);
    if (signal.aborted) throw new DOMException("A newer search started", "AbortError");
    return data;
  }
  const response = await fetch("api/search?" + new URLSearchParams({ q, lang, start }), { signal });
  if (!response.ok) throw new Error(response.status);
  return response.json();
}

async function load(start) {
  const { q, lang } = read();
  request?.abort();
  const mine = (request = new AbortController());
  list.classList.add("stale");
  try {
    const data = await ask(q, lang, start, mine.signal);
    if (!start) best = data.results[0]?.score || 1;
    const cards = data.results.map(card);
    cards.forEach((element, i) => element.style.setProperty("--i", i));
    start ? list.append(...cards) : list.replaceChildren(...cards);
    // As the engines of the nineties wrote it. The numbers are kept left to right.
    if (data.total) {
      status.replaceChildren("النتائج ", make("bdi", { dir: "ltr" }, `1–${list.children.length}`),
        ` من حوالي ${data.total} (${(data.ms / 1000).toFixed(2)} ثانية)`);
    } else {
      status.textContent = "ما لقينا شي. جرب كلمات أقل، أو اكتب المصطلح بالإنكليزي.";
    }
    more.hidden = list.children.length >= data.total;
    if (start) cards[0]?.querySelector("a").focus();
  } catch (error) {
    if (error.name === "AbortError") return;
    list.replaceChildren();
    more.hidden = true;
    status.textContent = (await server)
      ? "الخادم ما رد. تأكد إنه شغّال بالترمنال، وجرب مرة تانية."
      : "ما قدرنا نحمّل الفهرس. تأكد من الإنترنت، وجرب مرة تانية.";
  }
  if (request === mine) list.classList.remove("stale");
}

// On a wide screen the results line up with the search box, wherever the header puts it.
function align() {
  const box = $("form").getBoundingClientRect();
  document.body.style.setProperty("--lead", innerWidth > 900 && read().q ? `${Math.round(innerWidth - box.right)}px` : "");
}
addEventListener("resize", align);

function render() {
  const { q, lang } = read();
  document.body.className = q ? "results" : "home";
  document.title = q ? `${q} - Knight` : "Knight";
  $("main").hidden = !q;
  align();
  input.value = q;
  input.dir = q ? "auto" : "rtl";
  for (const button of langButtons) button.setAttribute("aria-pressed", button.dataset.lang === lang);
  if (q) {
    stage.leave();
    load(0);
  } else {
    request?.abort();
    resize(); // the window may have changed while the results were open
    // Not on phones, where focusing would open the keyboard over the page.
    if (matchMedia("(pointer: fine)").matches) input.focus();
  }
}

$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  const home = document.body.className === "home";
  const q = input.value.trim() || (home && example);
  if (!q) return input.focus();
  input.blur();
  go(q, read().lang);
});

// The way out to today's search: Google, with its AI answer (AI Mode). Nothing is sent from
// here, the browser just goes there.
function google(q) {
  location.assign(q ? "https://www.google.com/search?" + new URLSearchParams({ q, udm: "50" }) : "https://www.google.com/");
}

// Hidden below the home page, with only the tip of an arrow showing: it brings up "انطلق".
// The rider strikes that button and takes the question, if one is typed, to Google, the
// search of today.
const askWeb = $("#ask-web"), modes = $(".modes"), peek = $("#peek"), post = $(".post");
function reveal(open) {
  modes.classList.toggle("open", open);
  peek.setAttribute("aria-expanded", open);
  post.inert = !open; // out of reach of the keyboard while it is hidden
}
peek.addEventListener("click", () => reveal(!modes.classList.contains("open")));
let summoned = false;
askWeb.addEventListener("click", () => {
  if (summoned) return; // the rider is on its way
  const q = input.value.trim();
  if (paused) return google(q);
  summoned = true;
  stage.charge(() => {
    modes.classList.add("broken");
    setTimeout(() => google(q), 450); // time to see the strike
  });
});
// Coming back with the back button finds the page as it was left: hide the button again.
addEventListener("pageshow", () => { summoned = false; modes.classList.remove("broken"); reveal(false); });
for (const button of langButtons) button.addEventListener("click", () => go(read().q, button.dataset.lang));
more.addEventListener("click", () => load(list.children.length));
addEventListener("popstate", render);

// --- motion on the home page -------------------------------------------------
const stage = createStage($("#stage"), $(".brand > span"), $(".brand img"), $("#joust"), $("#ask-web"));
const tactics = createTactics($("#tactics"));
const calm = matchMedia("(prefers-reduced-motion: reduce)");
let paused = calm.matches, last = 0;

function frame(now) {
  // A hidden tab resumes where it stopped instead of jumping ahead.
  const seconds = Math.min(0.05, (now - last) / 1000);
  last = now;
  if (!paused && document.body.className === "home") {
    stage.step(seconds);
    tactics.step(seconds);
  }
  requestAnimationFrame(frame);
}
function setPaused(value) {
  paused = value;
  if (value) stage.land(); // a rider on its way gets there at once
  const label = value ? "تشغيل الحركة" : "توقيف الحركة";
  $("#motion").setAttribute("aria-label", label);
  $("#motion").title = label;
}
$("#motion").addEventListener("click", () => setPaused(!paused));
calm.addEventListener("change", () => setPaused(calm.matches));
const resize = () => { stage.resize(); tactics.resize(); };
new ResizeObserver(resize).observe(document.body);
document.fonts.ready.then(resize); // the name has another width in its own font

// --- examples, typed inside the empty search box -------------------------------
// Searching with the box empty runs the example on show.
const EXAMPLES = ["المصفوفات في جافاسكربت", "python json file", "خوارزمية بحث", "event loop"];
const IDLE = "اكتب سؤالك";
let example = "";
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
async function typeExamples() {
  for (let i = 0; ; i = (i + 1) % EXAMPLES.length) {
    input.placeholder = IDLE;
    example = "";
    await sleep(3200);
    example = EXAMPLES[i];
    const letters = [...example];
    for (let n = 1; n <= letters.length; n++) {
      input.placeholder = letters.slice(0, n).join("");
      await sleep(55);
    }
    await sleep(2800);
  }
}
if (!calm.matches) typeExamples();
// Typed text picks its own direction; the empty box stays right-to-left.
const direct = () => { input.dir = input.value ? "auto" : "rtl"; };
input.addEventListener("input", () => {
  direct();
  stage.go();
});

setPaused(paused);
render();
if (paused) {
  stage.settle();
  tactics.seek(5); // a still position, with the threat arrows drawn
}
document.body.dataset.ready = "";
requestAnimationFrame(frame);
