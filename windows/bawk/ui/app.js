"use strict";

// Everything shown comes from the program. Text is only ever set as text, never as HTML.
const page = document.getElementById("page");
let now = null;      // the last answer of the program
let cleanup = [];    // timers and the like of the page that is open

function el(kind, props = {}, ...inside) {
  const node = document.createElement(kind);
  for (const [name, value] of Object.entries(props)) {
    if (name === "class") node.className = value;
    else if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name in node && typeof value !== "string") node[name] = value;
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...inside.flat().filter((x) => x != null && x !== false));
  return node;
}
const ask = (name, ...values) => window.pywebview.api[name](...values);
const note = (text, extra = "") => el("p", { class: `note ${extra}` }, text);
const button = (text, onclick, kind = "") => el("button", { class: kind, type: "button", onclick }, text);
const every = (ms, work) => { const id = setInterval(work, ms); cleanup.push(() => clearInterval(id)); };

let hiding;
function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.classList.add("shown");
  clearTimeout(hiding);
  hiding = setTimeout(() => box.classList.remove("shown"), 4000);
}

/** Keeps the new state, or says what went wrong. */
function took(answer, then) {
  if (answer.problem) return toast(answer.problem), false;
  if (answer.settings) { now = answer; dress(); }
  if (then) then();
  return true;
}

function dress() {
  const wanted = now.settings.theme;
  const light = wanted === "light" || (wanted === "system" && matchMedia("(prefers-color-scheme: light)").matches);
  document.documentElement.dataset.theme = light ? "light" : "dark";
  document.getElementById("version").textContent = now.version;
}

const keys = (combination) => combination.split("+").map((k) => k.length > 1 ? k[0].toUpperCase() + k.slice(1) : k.toUpperCase());
const shortcut = () => el("kbd", {}, keys(now.settings.hotkey).join(" + "));

// ---- parts used on more than one page ----

function switchLine(title, text, checked, change) {
  return el("label", { class: "switch" },
    el("span", {}, el("strong", {}, title), text && el("span", { class: "note" }, text)),
    el("input", { type: "checkbox", role: "switch", checked, onchange: (e) => change(e.target.checked) }));
}
const setting = (title, text, name) =>
  switchLine(title, text, now.settings[name], async (on) => took(await ask("save", name, on)));

function microphonePicker() {
  const list = el("select", { "aria-label": "Microphone", onchange: async (e) => {
    took(await ask("save", "microphone", e.target.value));
    if (levelIsOn) levelIsOn();
  } }, el("option", { value: "" }, "The one Windows uses"));
  let levelIsOn = null;
  ask("microphones").then((names) => {
    const mine = now.settings.microphone;
    if (mine && !names.includes(mine)) names.push(mine);
    for (const name of names) list.append(el("option", { value: name }, name));
    list.value = mine;
  });
  const bars = [...Array(9)].map((_, i) => el("i", { style: `height:${8 + i * 3}px` }));
  const said = note("Say something. The bars should move.");
  const problem = el("span", {});
  const start = async () => {
    const wrong = await ask("listen", true);
    if (wrong) {
      said.replaceChildren(wrong, " ", button("Open Windows' settings", () => ask("open", "MICROPHONE"), "small"));
      said.classList.add("problem");
    }
  };
  const meter = el("div", { hidden: true }, el("div", { class: "level", "aria-hidden": "true" }, bars), said);
  const check = button("Check it", () => {
    if (levelIsOn) return;
    levelIsOn = start;
    meter.hidden = false;
    check.hidden = true;
    start();
    every(120, async () => {
      const { level, heard } = await ask("level");
      bars.forEach((bar, i) => bar.classList.toggle("on", i < level));
      if (heard) { said.textContent = "Bawk hears you."; said.className = "note good"; }
    });
    cleanup.push(() => ask("listen", false));
  }, "small");
  return el("div", { class: "choices" }, el("div", { class: "row" }, el("div", { class: "grow" }, list), check), meter, problem);
}

function shortcutPicker() {
  const shown = el("span", {}, shortcut());
  const help = note(now.hotkeyProblem, now.hotkeyProblem ? "problem" : "");
  const change = button("Change", () => {
    shown.textContent = "Press the keys together…";
    change.disabled = true;
    const names = { " ": "space", Insert: "insert", Pause: "pause", Home: "home", End: "end" };
    const take = async (e) => {
      e.preventDefault();
      if (["Control", "Alt", "Shift", "Meta", "AltGraph"].includes(e.key)) return;
      removeEventListener("keydown", take, true);
      const last = names[e.key] || (/^F\d+$/.test(e.key) ? e.key.toLowerCase() : e.code.replace(/^(Key|Digit)/, "").toLowerCase());
      const held = [e.ctrlKey && "ctrl", e.altKey && "alt", e.shiftKey && "shift", e.metaKey && "win"].filter(Boolean);
      change.disabled = false;
      if (e.key === "Escape") return shown.replaceChildren(shortcut());
      const answer = await ask("save", "hotkey", [...held, last].join("+"));
      if (took(answer)) {
        // The part in the background tries it out, and says so within a second.
        setTimeout(async () => {
          now = await ask("state");
          help.textContent = now.hotkeyProblem || "Works. Press it anywhere to talk.";
          help.className = `note ${now.hotkeyProblem ? "problem" : "good"}`;
        }, 1500);
      }
      shown.replaceChildren(shortcut());
    };
    addEventListener("keydown", take, true);
    cleanup.push(() => removeEventListener("keydown", take, true));
  }, "small");
  return el("div", { class: "choices" }, el("div", { class: "row" }, shown, change), help);
}

function modelLoader(ready) {
  const box = el("div", { class: "choices" });
  let before = "";
  const show = ({ state, part, problem }) => {
    if (state === "done") { if (before !== "done") { before = state; ready(); } return; }
    if (state !== before || state === "missing") {
      before = state;
      box.replaceChildren(...{
        missing: [problem && note(problem, "problem"), el("div", {}, button("Download speech model", go, "main")), note("501 MB, once. After that Bawk needs no internet.")],
        loading: [el("div", { class: "bar" }, el("i")), el("div", { class: "row ends" }, el("span", { class: "data" }), button("Pause", async () => show(await ask("download", false)), "small")), note("Keep this window open until it is done.")],
        unpacking: [el("div", { class: "bar" }, el("i")), note("Checking and unpacking. This takes about a minute.")],
      }[state].filter(Boolean));
    }
    const fill = box.querySelector(".bar > i");
    if (fill) fill.style.transform = `scaleX(${part})`;
    const count = box.querySelector(".data");
    if (count) count.textContent = `${Math.round(part * 501)} of 501 MB`;
  };
  const go = async () => { show(await ask("download", true)); };
  show(now.model);
  every(400, async () => { if (before === "loading" || before === "unpacking") show(await ask("model")); });
  return box;
}

const SAYINGS = [
  ["Make it formal", "Changes the text you selected, or what you just said. “Make it casual” works too."],
  ["Undo", "Goes one step back, as often as you like. Or select something Bawk typed and undo just that."],
  ["Coffee at 2, no, 3", "Only the last time is kept."],
  ["New line, new paragraph", "Breaks the line."],
  ["Number one milk, number two eggs", "Makes a list."],
  ["I'm on my way, press send", "Sends it too. Only in chats."],
  ["Abbreviate talk to you soon as T T Y S", "Adds a short form for the Texting style."],
  ["Camel case user name", "Writes userName. Snake, kebab and pascal case work too."],
  ["Type it again", "Types the last text once more."],
];

// ---- pages ----

const PAGES = {
  home() {
    const { model, settings, running } = now;
    const ready = model.state === "done";
    const tryBox = el("textarea", { placeholder: "Click here, start, and talk", "aria-label": "Try it here", oninput: async () => {
      if (!settings.set_up && ready) { took(await ask("save", "set_up", true)); }
    } });
    const step = (mark, title, done, ...inside) => el("li", { "data-mark": done ? "✓" : mark, class: done ? "done" : "" }, el("h2", {}, title), ...inside);
    const top = settings.set_up
      ? [el("h1", {}, "Talk instead of typing"), el("p", { class: "lead" }, "Press ", shortcut(), " in any program, talk, and press it again. Or hold it while you talk.")]
      : [el("h1", {}, "Three steps, then talk"), el("p", { class: "lead" }, "Bawk types what you say into any program. Your voice never leaves this PC.")];
    const steps = el("section", {}, el("ol", { class: "steps" },
      step("1", "Get the speech model", ready, ready ? note("Ready. It runs on this PC, without the internet.") : modelLoader(async () => { now = await ask("state"); open(); })),
      step("2", "Check your microphone", false, microphonePicker()),
      step("3", "Try it", settings.set_up, el("p", {}, "Click in the box. Press ", shortcut(), ", say something, and press it again."), tryBox, shortcutPicker())));
    return [
      ...top,
      !running && el("section", {}, note("Bawk is not running in the background, so the shortcut does nothing. Close this window and open Bawk again.", "problem")),
      settings.set_up && ready
        ? el("section", {}, el("h2", {}, "Try it here"), tryBox)
        : steps,
      el("section", {}, el("h2", {}, "Things you can say"), el("table", {}, el("tbody", {}, SAYINGS.map(([say, does]) => el("tr", {}, el("td", {}, `“${say}”`), el("td", {}, does)))))),
      el("section", {}, el("h2", {}, "Good to know"), note("Press Esc while talking to throw it away. Bawk does not listen or type in a box for a password, PIN or code, and it stays off in games unless you change that in Settings.")),
    ];
  },

  style() {
    const names = { casual: "Casual", texting: "Texting", very_casual: "Very casual", formal: "Formal", excited: "Excited" };
    const kinds = {
      personal: ["Personal chats", "Discord, WhatsApp, Telegram, Messages and the like"],
      work: ["Work chats", "Slack, Teams, Google Chat"],
      email: ["Email", "Outlook, Thunderbird, Gmail and others in a browser"],
      other: ["Everything else", "Documents, notes, websites"],
    };
    const programs = [...new Set([...now.known, ...Object.keys(now.settings.programs)])].sort();
    return [
      el("h1", {}, "Style"),
      el("p", { class: "lead" }, "Bawk writes the way the place asks for. The examples are what it would type."),
      Object.entries(kinds).map(([kind, [title, where]]) => {
        const chosen = now.settings.styles[kind] || now.styles[kind][0];
        return el("section", { role: "radiogroup", "aria-label": title }, el("h2", {}, title), note(where),
          el("div", { class: "choices" }, now.styles[kind].map((style) => el("label", { class: "choice" },
            el("input", { type: "radio", name: kind, checked: style === chosen, onchange: async () => took(await ask("put", "styles", kind, style)) }),
            el("strong", {}, names[style]), el("span", {}, now.examples[kind][style])))));
      }),
      el("section", {}, el("h2", {}, "Programs"), programs.length
        ? el("ul", { class: "list" }, programs.map((program) => {
          const pick = el("select", { "aria-label": `Style for ${program}`, onchange: async (e) => took(await ask("put", "programs", program, e.target.value || null)) },
            [["", "Automatic"], ...Object.entries(kinds).map(([k, [t]]) => [k, t]), ["off", "Bawk is off here"]].map(([value, text]) => el("option", { value }, text)));
          pick.value = now.settings.programs[program] || "";
          return el("li", {}, el("div", {}, el("strong", {}, program)), el("div", {}, pick));
        }))
        : note("Programs you dictate in show up here, so you can pick a style for one, or turn Bawk off in it.")),
    ];
  },

  words() {
    const { words, snippets, shorts, without_shorts: off } = now.settings;
    const word = el("input", { type: "text", id: "word", maxlength: "60", placeholder: "Kathryn" });
    const sounds = el("input", { type: "text", id: "sounds", maxlength: "200", placeholder: "Catherine, Katherine" });
    let old = "";
    const split = (text) => text.split(",").map((s) => s.trim()).filter(Boolean);
    const wordRows = () => Object.entries(now.settings.words).sort().map(([name, like]) => el("li", {},
      el("div", {}, el("strong", {}, name), like.length ? note(`Sounds like ${like.join(", ")}`) : null),
      el("div", { class: "row" }, button("Edit", () => { old = name; word.value = name; sounds.value = like.join(", "); word.focus(); }, "small"),
        button("Remove", async () => took(await ask("put_word", name, null), open), "small"))));
    const wordList = el("ul", { class: "list" }, wordRows());
    const pairs = (kind, values, first, second, long) => {
      const key = el("input", { type: "text", maxlength: "80" });
      const value = el(long ? "textarea" : "input", long ? {} : { type: "text", maxlength: "20" });
      return [
        el("form", { class: "choices", onsubmit: async (e) => { e.preventDefault(); if (!value.value.trim()) return toast("Fill in both boxes."); took(await ask("put", kind, key.value, value.value), open); } },
          el("div", { class: "pair" }, el("label", { class: "field" }, first, key), el("label", { class: "field" }, second, value)),
          el("div", {}, el("button", { class: "small" }, "Add"))),
        el("ul", { class: "list" }, Object.entries(values).sort().map(([k, v]) => el("li", {}, el("div", {}, el("strong", {}, k), el("p", { class: "note typed" }, v)),
          button("Remove", async () => took(await ask("put", kind, k, null), open), "small")))),
      ];
    };
    return [
      el("h1", {}, "Words"),
      el("p", { class: "lead" }, "Names and terms Bawk should know, texts it can type for you, and short forms."),
      el("section", {}, el("h2", {}, "Names and terms"),
        note("Bawk listens for these, and spells them your way. Under “Sounds like” you can add what Bawk types by mistake."),
        el("form", { class: "choices", onsubmit: async (e) => { e.preventDefault(); took(await ask("put_word", word.value, split(sounds.value), old), open); } },
          el("div", { class: "pair" }, el("label", { class: "field" }, "Word", word), el("label", { class: "field" }, "Sounds like (optional)", sounds)),
          el("div", { class: "row" }, el("button", { class: "main" }, "Save"))),
        wordList),
      el("section", {}, el("h2", {}, "Saved texts"), note("Say the name, such as “my address”, and Bawk types the whole text."), pairs("snippets", snippets, "When I say", "Type this", true)),
      el("section", {}, el("h2", {}, "Short forms"), note("Used by the Texting style."), pairs("shorts", shorts, "Instead of", "Write", false),
        setting("The shortest ones too", "u, ur, ppl, plz and b4", "very_short"),
        el("details", {}, el("summary", {}, "Built-in short forms"), now.builtIn.map(([said, short]) =>
          switchLine(short, said, !off.includes(said), async (on) => took(await ask("switch_short", said, on)))))),
    ];
  },

  learned() {
    const { words, shorts, misheard, learned, learn, without_shorts: off } = now.settings;
    const own = (kind) => learned.filter((n) => n.startsWith(`${kind}:`)).map((n) => n.slice(kind.length + 1));
    const rows = [
      ...own("words").filter((w) => words[w]).map((w) => [w, `Typed when it hears ${words[w].join(", ") || "it"}`, () => ask("put_word", w, null)]),
      ...Object.entries(misheard).map(([h, m]) => [m, `Typed when it hears ${h}`, () => ask("forget", h)]),
      ...Object.entries(words).filter(([w]) => !own("words").includes(w)).flatMap(([w, like]) => like.filter((s) => own("sound").includes(`${w}=${s.toLowerCase()}`))
        .map((s) => [w, `Typed when it hears ${s}`, () => ask("put_word", w, like.filter((other) => other !== s))])),
      ...own("off").filter((s) => off.includes(s)).map((s) => [s, "Written in full in the Texting style", () => ask("switch_short", s, true)]),
      ...own("shorts").filter((s) => shorts[s]).map((s) => [shorts[s], `Written for “${s}” in the Texting style`, () => ask("put", "shorts", s, null)]),
    ];
    return [
      el("h1", {}, "What Bawk learned"),
      el("p", { class: "lead" }, "Fix a word Bawk typed, right where it is. After the second time, Bawk gets it right by itself."),
      el("section", {}, setting("Learn from my fixes", "Bawk looks at the text box for 45 seconds after typing. What it learns stays on this PC.", "learn")),
      el("section", {}, rows.length
        ? el("ul", { class: "list" }, rows.map(([what, why, forget]) => el("li", {}, el("div", {}, el("strong", {}, what), note(why)), button("Forget", async () => took(await forget(), open), "small"))))
        : note(learn ? "Nothing yet." : "Learning is off."),
      rows.length ? button("Forget everything Bawk learned", async () => { if (confirm("Forget everything Bawk learned? Words you added yourself stay.")) took(await ask("forget_all"), open); }) : null),
      el("section", {}, el("h2", {}, "Names it keeps getting wrong"), note("Bawk listens harder for a name once it is in your list."), el("a", { href: "#words", class: "note" }, "Add a name under Words")),
    ];
  },

  history() {
    const list = el("ul", { class: "list" });
    const search = el("input", { type: "text", placeholder: "Search", "aria-label": "Search in the history", oninput: () => show() });
    let entries = [];
    const show = () => {
      const wanted = search.value.toLowerCase();
      const found = entries.filter((e) => e.text.toLowerCase().includes(wanted));
      list.replaceChildren(...found.map((e) => el("li", {},
        el("div", {}, el("p", { class: "typed" }, e.text), el("p", { class: "data note" }, `${new Date(Number(BigInt(e.id) / 1000000n)).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}  ${e.program}`)),
        el("div", { class: "row" }, button("Copy", async () => { await navigator.clipboard.writeText(e.text); toast("Copied"); }, "small"),
          button("Delete", async () => { entries = await ask("forget_entry", e.id); show(); }, "small")))));
      if (!found.length) list.replaceChildren(note(entries.length ? "Nothing found." : "Nothing here yet."));
    };
    ask("history").then((all) => { entries = all; show(); });
    return [
      el("h1", {}, "History"),
      el("p", { class: "lead" }, "The last 500 texts, on this PC only."),
      el("section", {}, setting("Keep a history", "Turning this off keeps what is already here.", "keep_history")),
      el("section", {}, el("div", { class: "row" }, el("div", { class: "grow" }, search),
        button("Delete all", async () => { if (confirm("Delete the whole history?")) { entries = await ask("clear_history"); show(); } })), list),
    ];
  },

  settings() {
    const pick = (name, options) => {
      const box = el("select", { onchange: async (e) => took(await ask("save", name, e.target.value), open) }, Object.entries(options).map(([value, text]) => el("option", { value }, text)));
      box.value = now.settings[name];
      return box;
    };
    return [
      el("h1", {}, "Settings"),
      el("section", {}, el("h2", {}, "Shortcut"), note("Press it to start and again to stop, or hold it while you talk."), shortcutPicker()),
      el("section", {}, el("h2", {}, "Microphone"), microphonePicker()),
      el("section", {}, el("h2", {}, "Writing"), el("label", { class: "field" }, "Spelling", pick("spelling", { american: "American", canadian: "Canadian", british: "British" }))),
      el("section", {}, el("h2", {}, "Bawk itself"),
        now.store
          ? el("div", { class: "row ends" }, el("span", {}, "Start with Windows"), button("Open Windows' settings", () => ask("start_with_windows", true), "small"))
          : switchLine("Start with Windows", "", now.startup, async (on) => took(await ask("start_with_windows", on))),
        setting("Show the bar", "The small bar at the bottom of the screen while Bawk listens. Shared screens don't show it, and it never covers a game.", "bar"),
        setting("Show the words while I talk", "In the bar, as Bawk hears them. The text that is typed can still differ a little.", "preview"),
        setting("Stay ready", "Keeps the speech model in memory (about 0.75 GB), so that your words come at once. Bawk lets go of it for a game or when memory runs short, and doesn't keep it on a PC with less than 8 GB.", "stay_ready"),
        setting("Animations", "", "animations"),
        setting("Stay off in games", "Bawk then never types or listens while a game is in front.", "off_in_games"),
        el("label", { class: "field" }, "Colours", pick("theme", { dark: "Dark", light: "Light", system: "Same as Windows" }))),
      el("section", {}, el("h2", {}, "Your data"), note("Settings, words and history are files on this PC. Bawk has no account and sends nothing anywhere."),
        el("div", { class: "row" }, button("Open the folder", () => ask("open_folder"), "small"), button("Privacy", () => ask("open", "PRIVACY"), "small"))),
    ];
  },

  help() {
    const text = el("pre", {});
    return [
      el("h1", {}, "Help"),
      el("p", { class: "lead" }, "These open GitHub in your browser. The form starts empty, and nothing is sent until you press the button there."),
      el("section", {}, el("div", { class: "row" }, button("Report a bug", () => ask("open", "BUG")), button("Request a feature", () => ask("open", "REQUEST")), !now.store && button("Check for a new version", () => ask("open", "VERSIONS")))),
      el("section", {}, el("h2", {}, "When something does not work"), el("table", {}, el("tbody", {}, [
        ["Nothing happens", "Look for the Bawk icon near the clock. Another program may use the same shortcut; Settings says so."],
        ["“The mic is silent”", "Pick another microphone in Settings, or check that it is not switched off."],
        ["“No text box”", "Letters would be shortcuts there, as in a video player. Click a text box and press the shortcut again: Bawk kept the words."],
        ["“Your words are kept”", "Click where the text should go and press the shortcut again. Bawk can't type into programs that run as administrator."],
        ["A name comes out wrong", "Add it under Words. Bawk then listens for it."],
        ["It is slow at first", "The speech model loads when you start talking, and leaves memory again after 10 minutes without use."],
      ].map(([when, what]) => el("tr", {}, el("td", {}, when), el("td", {}, what)))))),
      el("section", {}, el("details", { ontoggle: async (e) => { if (e.target.open && !text.textContent) text.textContent = await ask("notices"); } }, el("summary", {}, "Licences"), text)),
    ];
  },
};

function open() {
  for (const stop of cleanup.splice(0)) stop();
  const name = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "home";
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === `#${name}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  const at = open.last === name ? page.scrollTop : 0;
  open.last = name;
  page.replaceChildren(...PAGES[name]().flat(2).filter(Boolean));
  page.scrollTop = at;
}

// ---- the title bar ----

const buttons = document.getElementById("buttons");
async function framed() {
  if (!window.pywebview?.api?.frame) return;  // begin() asks again
  const state = await ask("frame");
  document.documentElement.dataset.frame = state;
  const name = state === "maximized" ? "Restore" : "Maximize";
  for (const what of ["title", "aria-label"]) buttons.children.maximize.setAttribute(what, name);
}
let sizing;
addEventListener("resize", () => { clearTimeout(sizing); sizing = setTimeout(framed, 50); });
for (const one of buttons.children) one.addEventListener("click", () => ask("press", one.name));
document.getElementById("edge").addEventListener("pointerdown", (e) => { if (e.button === 0) ask("press", "top"); });

async function begin() {
  framed();
  // The part in the background may still be starting.
  now = await ask("state");
  for (let i = 0; i < 10 && !now.running; i++) {
    await new Promise((done) => setTimeout(done, 300));
    now = await ask("state");
  }
  dress();
  open();
  page.focus();  // so that the keys scroll it
  addEventListener("hashchange", async () => { now = await ask("state"); open(); page.focus(); });
}
// The line around what has the focus is for people who use the keyboard.
addEventListener("keydown", (e) => { if (e.key === "Tab" || e.key.startsWith("Arrow")) document.documentElement.classList.add("keys"); }, true);
addEventListener("pointerdown", () => document.documentElement.classList.remove("keys"), true);
matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => now && dress());
setTimeout(() => {
  if (!now) page.replaceChildren(el("h1", {}, "This page did not load"), note("Close the window and open Bawk again. If that does not help, restart the PC."));
}, 15000);
if (window.pywebview?.api?.state) begin();
else addEventListener("pywebviewready", begin);
