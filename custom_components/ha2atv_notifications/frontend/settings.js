/* The HA2ATV Notifications settings page. Plain browser code, with nothing to build. */

const DOMAIN = "ha2atv_notifications";
const ROWS = {
  appearance: [
    ["text_size"],
    ["icon_size"],
    ["icon_color", "icon_color_note"],
    ["background"],
    ["time", "time_note"],
    ["door_note", "door_note_note"],
  ],
  notifications: [
    ["details", "details_note"],
    ["show_notifications", "show_notifications_note"],
    ["show_sign_ins", "show_sign_ins_note"],
    ["keep_copy", "keep_copy_note"],
  ],
};
/* Each ready-made automation, with its icon and color. */
const READY = {
  appliance_finished: ["mdi:washing-machine", "blue"],
  low_batteries: ["mdi:battery-alert", "orange"],
  car_charged: ["mdi:ev-station", "green"],
  left_open: ["mdi:fridge-alert", "red"],
  camera_picture: ["mdi:cctv", "blue"],
  now_playing: ["mdi:music", "green"],
  reminder: ["mdi:clock-outline", "purple"],
};
const BLUEPRINTS = "/config/blueprint/dashboard";
const HELP = "https://ha2atv.info/notifications/#help";
const NETWORKS =
  "https://github.com/nomi-digital/ha2atv-notifications/blob/main/docs/guide.md#separate-networks-and-vlans";
/* How often to look for a new pairing while the page waits for one. */
const LOOK_AGAIN = 5000;
const TEST_TIMEOUT = 6000;

/* Whether this device gets any answer at all. What it says stays hidden from the page. */
async function reaches(address) {
  const waiting = new AbortController();
  const timer = setTimeout(() => waiting.abort(), TEST_TIMEOUT);
  try {
    await fetch(address, { mode: "no-cors", cache: "no-store", signal: waiting.signal });
    return true;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/* Finds an element in the page, also inside other components. */
function find(tag, root = document) {
  const found = root.querySelector(tag);
  if (found) return found;
  for (const some of root.querySelectorAll("*")) {
    const inside = some.shadowRoot && find(tag, some.shadowRoot);
    if (inside) return inside;
  }
  return undefined;
}

function visit(path) {
  history.pushState(null, "", path);
  window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
}

/* Opens a new automation from Home Assistant's list of blueprints, as a click on its row
   does. If that list ever changes, it stays open and the row is still there to click. */
async function choose(path) {
  const id = `automation/${path}`;
  for (let tries = 0; tries < 50 && location.pathname === BLUEPRINTS; tries++) {
    const table = find("hass-tabs-subpage-data-table");
    if (table?.data?.some((row) => row.fullpath === id)) {
      table.dispatchEvent(new CustomEvent("row-click", { detail: { id } }));
      return;
    }
    await new Promise((done) => setTimeout(done, 100));
  }
}

const STYLE = `
  :host {
    display: block;
    min-height: 100%;
    background: var(--primary-background-color);
    color: var(--primary-text-color);
    font-family: var(--ha-font-family-body, Roboto, system-ui, sans-serif);
    font-size: 16px;
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }
  * { box-sizing: border-box; }
  header {
    position: sticky;
    top: 0;
    z-index: 2;
    display: flex;
    align-items: center;
    gap: 8px;
    height: var(--header-height, 56px);
    padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff);
    border-bottom: var(--app-header-border-bottom, none);
  }
  h1 { margin: 0; font-size: 20px; font-weight: 400; }
  .back {
    display: grid;
    place-items: center;
    width: 48px;
    height: 48px;
    border-radius: 50%;
    color: inherit;
  }
  [dir="rtl"] .back svg { transform: scaleX(-1); }
  main {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 24px;
    align-items: start;
    max-width: 1040px;
    margin: 0 auto;
    padding: 24px 16px 40px;
  }
  .card {
    background: var(--ha-card-background, var(--card-background-color, #fff));
    border: 1px solid var(--ha-card-border-color, var(--divider-color));
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .column { display: grid; gap: 24px; min-width: 0; }
  .preview { padding: 16px; }
  .preview .top { margin-top: -8px; }
  .screen {
    position: relative;
    aspect-ratio: 16 / 9;
    padding: 3.5% 3.5% 0;
    border: 6px solid #0b0b0c;
    border-radius: 12px;
    background: #22344a;
    overflow: hidden;
  }
  .scene { position: absolute; inset: 0; width: 100%; height: 100%; }
  .popup {
    position: relative;
    width: 60%;
    margin-left: auto;
    border-radius: 16px;
    overflow: hidden;
    background: rgb(118 128 140 / 85%);
    box-shadow: 0 8px 24px rgb(0 0 0 / 35%);
  }
  .popup[hidden], .full[hidden] { display: none; }
  .full { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .popup img { display: block; width: 100%; min-height: 40px; }
  .door {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 8px 16px;
    color: #fff;
    font-size: 13px;
    font-weight: 500;
  }
  .top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; margin-bottom: 8px; }
  h2 { margin: 0; font-size: 16px; font-weight: 500; }
  /* Tabs for the picture, kept unlike the settings so they don't read as one. */
  .views { display: flex; gap: 20px; }
  .views label { font-size: 14px; }
  .views input { width: 100%; height: 100%; }
  .views span {
    display: grid;
    place-items: center;
    min-height: 40px;
    color: var(--secondary-text-color);
    border-bottom: 2px solid transparent;
  }
  .views input:checked + span { color: var(--primary-text-color); border-color: var(--primary-color); }
  .test { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; margin-top: 16px; }
  button {
    min-height: 40px;
    padding: 8px 20px;
    border: 0;
    border-radius: 20px;
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font: inherit;
    font-size: 14px;
    font-weight: 500;
    cursor: pointer;
  }
  button[aria-disabled="true"] { opacity: 0.6; cursor: default; }
  .status { display: flex; align-items: center; gap: 6px; font-size: 14px; color: var(--secondary-text-color); }
  .status.sent { color: var(--primary-text-color); }
  .status.sent svg { flex: none; color: var(--success-color, #43a047); }
  .help { flex-basis: 100%; font-size: 14px; color: var(--primary-color); }
  .error { color: var(--error-color); }
  fieldset { min-width: 0; margin: 0; padding: 16px; border: 0; }
  .group > h2 { padding: 16px 16px 0; }
  fieldset + fieldset, fieldset + .switches { border-top: 1px solid var(--divider-color); }
  legend { float: left; width: 100%; padding: 0; margin-bottom: 8px; font-weight: 500; }
  .segments, .swatches, .note { clear: both; }
  .words { display: block; margin-top: 8px; }
  .words[hidden] { display: none; }
  .words input {
    position: static;
    box-sizing: border-box;
    width: 100%;
    min-height: 44px;
    padding: 8px 12px;
    border: 1px solid var(--secondary-text-color);
    border-radius: 10px;
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color);
    font: inherit;
    font-size: 16px;
    opacity: 1;
    cursor: text;
  }
  .note { margin: 8px 0 0; font-size: 14px; color: var(--secondary-text-color); }
  .segments {
    display: flex;
    gap: 4px;
    padding: 4px;
    border-radius: 10px;
    background: var(--secondary-background-color);
  }
  label { position: relative; cursor: pointer; }
  input { position: absolute; inset: 0; margin: 0; opacity: 0; cursor: pointer; }
  .segments label { flex: 1 1 0; text-align: center; font-size: 14px; }
  .segments span {
    display: grid;
    place-items: center;
    height: 100%;
    min-height: 36px;
    padding: 4px 8px;
    border-radius: 7px;
  }
  .segments input { width: 100%; height: 100%; }
  .dark .segments { background: rgb(255 255 255 / 8%); }
  .dark .segments input:checked + span { background: rgb(255 255 255 / 20%); }
  .segments input:checked + span {
    background: var(--card-background-color, #fff);
    box-shadow: 0 1px 3px rgb(0 0 0 / 25%);
    font-weight: 500;
  }
  .none { margin: 0; padding: 12px 16px 0; font-size: 14px; }
  .switches { padding: 0 16px; }
  .switches label:not(.words) {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    min-height: 56px;
    padding: 12px 0;
  }
  .switches label + label { border-top: 1px solid var(--divider-color); }
  .switches input[type="checkbox"] { width: 100%; height: 100%; }
  .switches div { min-width: 0; overflow-wrap: anywhere; }
  .switches b { display: block; font-weight: 500; }
  .switches small { display: block; font-size: 14px; color: var(--secondary-text-color); }
  .switches .words { margin: 0; padding-bottom: 16px; border: 0; }
  .group > .note { margin: 0; padding: 0 16px 16px; }
  .none + .note { padding-top: 4px; }
  .switches span {
    position: relative;
    order: 1;
    flex: none;
    width: 44px;
    height: 26px;
    border-radius: 13px;
    background: var(--secondary-background-color);
    box-shadow: inset 0 0 0 2px var(--secondary-text-color);
  }
  .switches span::after {
    content: "";
    position: absolute;
    inset-inline-start: 6px;
    top: 6px;
    width: 14px;
    height: 14px;
    border-radius: 50%;
    background: var(--secondary-text-color);
  }
  .switches input:checked + span { background: var(--primary-color); box-shadow: none; }
  .switches input:checked + span::after {
    inset-inline-start: 21px;
    top: 4px;
    width: 18px;
    height: 18px;
    background: #fff;
  }
  .swatches { display: flex; flex-wrap: wrap; gap: 4px; margin-left: -4px; }
  .swatches label { width: 44px; height: 44px; padding: 4px; }
  .swatches input { width: 44px; height: 44px; }
  .swatches span { display: grid; place-items: center; width: 36px; height: 36px; border-radius: 9px; color: #fff; }
  .swatches svg { opacity: 0; }
  .swatches input:checked + span svg { opacity: 1; }
  .times { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; padding: 0 16px 16px; }
  .times label { font-size: 14px; color: var(--secondary-text-color); }
  .times input {
    /* Safari on iPhone gives a time a width of its own. */
    -webkit-appearance: none;
    appearance: none;
    min-width: 0;
    position: static;
    display: flex;
    align-items: center;
    width: 100%;
    min-height: 44px;
    margin-top: 4px;
    padding: 8px 12px;
    border: 1px solid var(--secondary-text-color);
    border-radius: 10px;
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color);
    color-scheme: light;
    font: inherit;
    font-size: 16px;
    opacity: 1;
  }
  .times input::-webkit-date-and-time-value { text-align: start; }
  .dark .times input { color-scheme: dark; }
  .times[hidden], .times[hidden] + fieldset { display: none; }
  .times + fieldset { border-top: 1px solid var(--divider-color); }
  .ready .lead { margin: 0; padding: 4px 16px 0; font-size: 14px; color: var(--secondary-text-color); }
  .ready .status { margin: 0; padding: 0 16px 16px; }
  .ready .status:empty { display: none; }
  .ready ul { list-style: none; margin: 8px 0 0; padding: 0 16px; }
  .ready li { display: flex; flex-wrap: wrap; align-items: center; gap: 14px; min-height: 60px; padding: 10px 0; }
  .ready li + li { border-top: 1px solid var(--divider-color); }
  .ready li > div { flex: 1; min-width: 0; }
  .ready li > .update {
    display: flex;
    flex: 1 0 100%;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    box-sizing: border-box;
    padding-left: 50px;
    font-size: 14px;
  }
  .ready .update button { border-color: transparent; background: var(--primary-color); color: var(--text-primary-color, #fff); }
  dialog {
    box-sizing: border-box;
    width: min(400px, calc(100vw - 32px));
    padding: 24px;
    border: 0;
    border-radius: 24px;
    background: var(--card-background-color, #fff);
    color: var(--primary-text-color);
  }
  dialog::backdrop { background: rgb(0 0 0 / 50%); }
  dialog p { margin: 0 0 24px; font-size: 14px; color: var(--secondary-text-color); }
  dialog h2 { margin: 0 0 16px; }
  dialog .news { margin-bottom: 16px; color: var(--primary-text-color); }
  dialog form > div { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
  dialog button:first-child { background: none; color: var(--primary-color); }
  .ready b { display: block; font-weight: 500; }
  .ready small { display: block; font-size: 14px; color: var(--secondary-text-color); }
  .tile {
    display: grid;
    place-items: center;
    flex: none;
    width: 36px;
    height: 36px;
    border-radius: 9px;
    color: #fff;
    --mdc-icon-size: 22px;
  }
  .ready button {
    flex: none;
    padding: 8px 16px;
    border: 1px solid var(--divider-color);
    background: none;
    color: var(--primary-color);
  }
  .pairing { grid-column: 1 / -1; }
  .pairing > div, .pairing summary { padding: 16px; }
  .pairing summary { cursor: pointer; list-style: none; }
  .pairing summary::-webkit-details-marker { display: none; }
  .pairing details > div { padding: 0 16px 16px; }
  .pairing p { margin: 0; font-size: 14px; color: var(--secondary-text-color); }
  .state { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .state span { display: flex; align-items: center; gap: 8px; font-size: 14px; color: var(--secondary-text-color); }
  .state span::before { content: ""; flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--warning-color, #ffa600); }
  .state .done::before { background: var(--success-color, #43a047); }
  .state + p { margin-top: 4px; }
  .check { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; margin-top: 16px; }
  .check p { flex: 1 1 300px; }
  .result { margin-top: 12px; font-size: 14px; color: var(--secondary-text-color); }
  .result:empty { display: none; }
  .result strong { display: flex; align-items: center; gap: 8px; font-weight: 500; color: var(--primary-text-color); }
  .result strong::before { content: ""; flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--secondary-text-color); }
  .result .works::before { background: var(--success-color, #43a047); }
  .result .fails::before { background: var(--error-color, #db4437); }
  .stuck[hidden] { display: none; }
  .button {
    display: inline-grid;
    place-items: center;
    min-height: 40px;
    padding: 8px 20px;
    border: 0;
    border-radius: 20px;
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font-family: inherit;
    font-size: 14px;
    font-weight: 500;
    text-decoration: none;
    cursor: pointer;
  }
  .stuck { margin-top: 16px; padding-top: 16px; border-top: 1px solid var(--divider-color); }
  h3 { margin: 0 0 4px; font-size: 14px; font-weight: 500; }
  dl { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 12px 0; font-size: 14px; }
  dl div { padding: 12px; border-radius: 10px; background: var(--secondary-background-color); }
  dt { font-weight: 500; }
  dd { margin: 2px 0 0; overflow-wrap: anywhere; }
  .dark dl div { background: rgb(255 255 255 / 8%); }
  .rules a { font-size: 14px; color: var(--primary-color); }
  input:focus-visible + span, button:focus-visible, summary:focus-visible, a:focus-visible {
    outline: 2px solid var(--primary-text-color);
    outline-offset: 2px;
  }
  @media (max-width: 960px) {
    main { grid-template-columns: minmax(0, 1fr); gap: 16px; max-width: 600px; padding-top: 16px; }
    /* Only the picture stays in view while the settings scroll under it. */
    .column, .preview { display: contents; }
    .ready { order: 1; }
    .screen {
      position: sticky;
      top: calc(var(--header-height, 56px) + 8px);
      z-index: 1;
      box-shadow: 0 0 0 8px var(--primary-background-color);
    }
    dl { grid-template-columns: minmax(0, 1fr); }
    .popup { border-radius: 14px; }
    .door { padding: 5px 12px; font-size: 12px; }
    .preview .top { margin-bottom: -8px; }
    .preview .note, .test { margin-top: 0; }
    .segments span { padding: 4px; }
    /* Longer words get more of the width. */
    .segments label { flex: 1 1 auto; }
  }
  /* On a phone held sideways, a pinned picture would cover the settings. */
  @media (max-width: 960px) and (max-height: 640px) {
    .screen { position: relative; top: 0; }
  }
`;

const icon = (path, size = 24) =>
  `<svg viewBox="0 0 24 24" width="${size}" height="${size}" aria-hidden="true"><path fill="currentColor" d="${path}"/></svg>`;
const BACK = icon("M20 11v2H8l5.5 5.5-1.42 1.42L4.16 12l7.92-7.92L13.5 5.5 8 11z");
const CHECK = icon("M21 7 9 19l-5.5-5.5 1.41-1.41L9 16.17 19.59 5.59z", 20);
/* An evening view for the television, drawn here so the page loads nothing from outside. */
const SCENE = `<svg class="scene" viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
  <defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#1b2c46"/><stop offset=".55" stop-color="#5a6484"/><stop offset=".8" stop-color="#d99a78"/></linearGradient></defs>
  <path fill="url(#sky)" d="M0 0h320v180H0z"/>
  <path fill="#5f6381" d="m0 128 40-22 34 16 46-34 40 28 36-18 44 26 38-20 42 22v54H0z"/>
  <path fill="#3b4663" d="m0 146 52-20 48 18 54-24 58 26 50-18 58 20v32H0z"/>
  <path fill="#1d2940" d="M0 164q60-22 126-8t194-6v30H0z"/>
</svg>`;
const CAMERA = icon(
  "M12 2a8 8 0 0 0-3 15.42V20H7v2h10v-2h-2v-2.58A8 8 0 0 0 12 2m0 2a6 6 0 1 1 0 12 6 6 0 0 1 0-12m0 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
);

const element = (tag, properties = {}, ...children) => {
  const made = Object.assign(document.createElement(tag), properties);
  made.append(...children);
  return made;
};

class AlertsSettings extends HTMLElement {
  #hass;
  #ready = false;
  #sample = "one";
  #saving = Promise.resolve();
  #asked = {};
  #newest = 0;
  #pairing;
  #seen;
  #timer;
  #tested;
  #retell;
  #full = element("img", { className: "full", alt: "", hidden: true });

  constructor() {
    super();
    this.attachShadow({ mode: "open" });
  }

  /* Home Assistant sets this again on every change in the house. */
  set hass(hass) {
    const first = !this.#hass;
    this.#hass = hass;
    if (first) this.#start();
  }

  connectedCallback() {
    if (this.#ready) this.#look();
  }

  disconnectedCallback() {
    clearTimeout(this.#timer);
  }

  async #start() {
    this.shadowRoot.append(element("style", { textContent: STYLE }));
    try {
      await this.#hass.loadBackendTranslation("selector", DOMAIN);
      this.localize = await this.#hass.loadBackendTranslation("config_panel", DOMAIN);
      this.data = await this.#ask("settings");
      this.#build();
      this.#look();
      await this.#draw();
    } catch (error) {
      console.error("HA2ATV Notifications:", error);
      if (this.#ready) this.#say("no_answer", true);
      else {
        const text = this.#text("load_failed") || "Settings could not load. Reload the page.";
        this.shadowRoot.append(element("p", { textContent: text, style: "padding: 24px" }));
      }
    }
  }

  #ask(command, rest = {}) {
    return this.#hass.callWS({ type: `${DOMAIN}/${command}`, ...rest });
  }

  #text(key, values) {
    return this.localize?.(`component.${DOMAIN}.config_panel.${key}`, values);
  }

  #choice(setting, value) {
    const name = setting === "icon_color" ? "color" : setting;
    return this.localize(`component.${DOMAIN}.selector.${name}.options.${value}`);
  }

  #build() {
    const page = element("div", {
      dir: getComputedStyle(this).direction,
      className: this.#hass.themes?.darkMode ? "dark" : "",
    });
    const back = element("a", {
      className: "back",
      href: `/config/integrations/integration/${DOMAIN}`,
      innerHTML: BACK,
    });
    back.setAttribute("aria-label", this.#text("back"));
    back.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      visit(back.getAttribute("href"));
    });

    this.picture = element("img", { alt: "" });
    this.status = element("span", { className: "status" });
    this.status.setAttribute("role", "status");
    const door = element("div", { className: "door", innerHTML: CAMERA });
    door.append(element("span", { textContent: this.#text("someone") }));
    const views = this.#segments("sample", ["one", "list", "opened"], "one", (value) =>
      this.#text(value === "one" ? "one_notification" : value),
    );
    views.className = "views";
    views.setAttribute("role", "radiogroup");
    views.setAttribute("aria-label", this.#text("preview"));
    views.addEventListener("change", (event) => {
      this.#sample = event.target.value;
      this.#say("");
      this.#redraw();
    });
    this.test = element("button", { type: "button", textContent: this.#text("send_test") });
    this.test.addEventListener("click", () => this.#test());

    const preview = element(
      "section",
      { className: "card preview" },
      element(
        "div",
        { className: "top" },
        element("h2", { textContent: this.#text("preview") }),
        views,
      ),
      element(
        "div",
        { className: "screen", innerHTML: SCENE },
        (this.popup = element("div", { className: "popup" }, this.picture, door)),
        this.#full,
      ),
      element("p", { className: "note", textContent: this.#text("someone_note") }),
      element(
        "div",
        { className: "test" },
        this.test,
        this.status,
        element("a", {
          className: "help",
          href: HELP,
          target: "_blank",
          rel: "noopener",
          textContent: this.#text("no_show"),
        }),
      ),
    );
    const groups = Object.entries(ROWS).map(([name, rows]) => this.#group(name, rows));

    page.append(
      element("header", {}, back, element("h1", { textContent: this.#text("title") })),
      element(
        "main",
        {},
        element("div", { className: "column" }, preview, this.#readyMade()),
        element("div", { className: "column" }, ...groups, this.#quietHours(), this.#categories()),
      ),
    );
    this.shadowRoot.append(page);
    this.#ready = true;
  }

  /* Shows the pairing step until Apple Home has the doorbell, and notices when it does. */
  async #look() {
    clearTimeout(this.#timer);
    let found;
    try {
      found = await this.#ask("connection");
    } catch {
      // The settings work without it, so ask again later.
    }
    if (found && JSON.stringify(found) !== this.#seen) {
      this.#seen = JSON.stringify(found);
      this.#pairing?.remove();
      this.#pairing = this.#connection(found);
      const waits = found.doorbells.some(({ paired }) => paired === false);
      const main = this.shadowRoot.querySelector("main");
      if (this.#pairing) main[waits ? "prepend" : "append"](this.#pairing);
    }
    clearTimeout(this.#timer);
    if (this.isConnected && !found?.doorbells.every(({ paired }) => paired))
      this.#timer = setTimeout(() => this.#look(), LOOK_AGAIN);
  }

  #connection({ addresses, maybe_docker, doorbells }) {
    const before = this.#tested;
    this.#tested = undefined;
    if (!doorbells.length) return undefined;
    // The address this page came from is one that this network can reach.
    const here = location.hostname;
    const address = addresses.includes(here) ? here : addresses[0];
    const docker = maybe_docker && address !== here;
    const card = element("section", { className: "card pairing" });
    const waiting = doorbells.filter(({ paired }) => paired === false);
    const state = (tag, title, words, className = "") =>
      element(
        tag,
        { className: "state" },
        element("h2", { textContent: this.#text(title) }),
        element("span", { className, textContent: this.#text(words) }),
      );
    if (!waiting.length) {
      if (doorbells.some(({ paired }) => !paired)) return undefined;
      const inside = element(
        "div",
        {},
        element("p", { textContent: this.#text("connection_note") }),
        this.#rules(address, doorbells),
      );
      card.append(element("details", {}, state("summary", "connection", "paired", "done"), inside));
      return card;
    }
    const result = element("div", { className: "result", role: "status" });
    const stuck = this.#stuck("stuck", "stuck_note", this.#rules(address, doorbells));
    stuck.hidden = !waiting.some(({ late }) => late);
    const show = (tested) => {
      this.#tested = tested;
      this.#result(result, tested);
      if (tested.outcome === "fails") stuck.hidden = false;
    };
    // Browsers don't let a secure page ask an address like this, so that opens it instead.
    const secure = location.protocol === "https:";
    const tests = waiting.map(({ name, port }) => {
      const href = `http://${address}:${port}/`;
      const textContent = [this.#text("test_connection"), name].filter(Boolean).join(": ");
      if (secure)
        return element("a", {
          className: "button",
          href,
          target: "_blank",
          rel: "noopener noreferrer",
          textContent,
        });
      const button = element("button", { type: "button", className: "button", textContent });
      button.addEventListener("click", async () => {
        const tested = { name, href, outcome: "testing" };
        show(tested);
        const outcome = (await reaches(href)) ? "works" : "fails";
        // Another test may have started, or the card been drawn again, in the meantime.
        if (this.#tested !== tested) return;
        this.#tested = { ...tested, outcome };
        this.#retell();
      });
      return button;
    });
    this.#retell = () => show(this.#tested);
    // A result only counts for the same doorbell at the same address.
    const same = ({ name, port }) =>
      name === before?.name && `http://${address}:${port}/` === before.href;
    if (waiting.some(same)) show(before);
    const inside = element(
      "div",
      {},
      state("div", "pair", "not_paired"),
      element("p", { textContent: this.#text("pair_note") }),
    );
    card.append(inside);
    // Opened at an IP address other than its own, it is behind Docker's network.
    if (docker && /^[\d.]+$/.test(here)) {
      inside.append(this.#stuck("docker", "docker_note"));
      return card;
    }
    inside.append(
      element(
        "div",
        { className: "check" },
        ...tests,
        element("p", {
          textContent: [
            this.#text("test_connection_note"),
            secure && this.#text("test_page_note"),
          ]
            .filter(Boolean)
            .join(" "),
        }),
      ),
      result,
      stuck,
    );
    // Opened by name, there is no telling, so it gets both.
    if (docker) inside.append(this.#stuck("docker", "docker_note"));
    return card;
  }

  #result(place, { name, outcome }) {
    const [title, note] = {
      testing: [this.#text("testing")],
      works: [this.#text("connected"), this.#text("connected_note")],
      fails: [this.#text("not_connected"), this.#text("not_connected_note")],
    }[outcome];
    place.replaceChildren(
      element("strong", {
        className: outcome,
        textContent: [name, title].filter(Boolean).join(": "),
      }),
      ...(note ? [note] : []),
    );
  }

  #stuck(title, words, ...more) {
    return element(
      "div",
      { className: "stuck" },
      element("h3", { textContent: this.#text(title) }),
      element("p", { textContent: this.#text(words) }),
      ...more,
    );
  }

  /* What a firewall between Apple TV and Home Assistant has to let through. */
  #rules(address, doorbells) {
    const rule = (name, words) =>
      element("div", {}, element("dt", { textContent: name }), element("dd", { textContent: words }));
    const port = doorbells.map((doorbell) => doorbell.port).join(", ");
    return element(
      "div",
      { className: "rules" },
      element(
        "dl",
        {},
        rule(this.#text("tcp_port", { port }), this.#text("tcp_note", { address })),
        rule(this.#text("udp_port"), this.#text("udp_note", { address })),
      ),
      element("a", {
        href: NETWORKS,
        target: "_blank",
        rel: "noopener",
        textContent: this.#text("networks_help"),
      }),
    );
  }

  #group(name, rows) {
    const card = element(
      "section",
      { className: "card group" },
      element("h2", { textContent: this.#text(name) }),
    );
    let switches;
    for (const [setting, note] of rows) {
      if (typeof this.data.settings[setting] !== "boolean") {
        card.append(this.#row(setting, note));
        continue;
      }
      if (!switches) card.append((switches = element("div", { className: "switches" })));
      const input = this.#toggle(switches, this.#text(setting), this.data.settings[setting], this.#text(note));
      input.name = setting;
      input.addEventListener("change", () => this.#save(setting, input.checked));
      if (setting === "door_note") switches.append(this.#noteText(input.checked));
    }
    return card;
  }

  #quietHours() {
    const { settings } = this.data;
    const card = element(
      "section",
      { className: "card group" },
      element("h2", { textContent: this.#text("quiet_hours") }),
    );
    const list = element("div", { className: "switches" });
    const input = this.#toggle(list, this.#text("hold"), settings.quiet_hours, this.#text("hold_note"));
    input.name = "quiet_hours";
    const times = element("div", { className: "times", hidden: !settings.quiet_hours });
    for (const setting of ["quiet_from", "quiet_until"]) {
      const time = element("input", { type: "time", name: setting, value: settings[setting] });
      // A time typed digit by digit changes several times, so it is kept once it is complete.
      time.addEventListener("blur", () => {
        if (!time.value) time.value = this.data.settings[setting];
        // An earlier change may not be saved yet, so compare with that one.
        else if (time.value !== (this.#asked[setting] ?? this.data.settings[setting]))
          this.#save(setting, time.value);
      });
      times.append(element("label", {}, this.#text(setting), time));
    }
    this.quietTimes = times;
    input.addEventListener("change", () => this.#save("quiet_hours", input.checked));
    card.append(list, times, this.#row("quiet_after", "quiet_after_note"));
    return card;
  }

  #readyMade() {
    const list = element("ul");
    const rows = {};
    const status = element("p", { className: "status error" });
    status.setAttribute("role", "status");
    for (const [name, [image, color]] of Object.entries(READY)) {
      const tile = element("span", { className: "tile" }, element("ha-icon", { icon: image }));
      tile.style.background = this.data.colors[color];
      const button = element("button", { type: "button", textContent: this.#text("set_up") });
      button.setAttribute("aria-label", `${this.#text("set_up")}: ${this.#text(name)}`);
      button.addEventListener("click", async () => {
        status.textContent = "";
        try {
          await this.#setUp(name);
        } catch (error) {
          console.error("HA2ATV Notifications:", error);
          status.className = "status error";
          status.textContent = this.#text("not_set_up");
        }
      });
      const words = element(
        "div",
        {},
        element("b", { textContent: this.#text(name) }),
        element("small", { textContent: this.#text(`${name}_note`) }),
      );
      const row = element("li", {}, tile, words, button);
      rows[name] = row;
      list.append(row);
    }
    this.#showUpdates(rows, status);
    return element(
      "section",
      { className: "card group ready" },
      element("h2", { textContent: this.#text("ready_made") }),
      element("p", { className: "lead", textContent: this.#text("ready_made_note") }),
      list,
      status,
    );
  }

  /* Offers the newer version of each ready-made automation that was set up before. */
  async #showUpdates(rows, status) {
    let names = [];
    try {
      names = await this.#ask("outdated");
    } catch (error) {
      console.error("HA2ATV Notifications:", error);
    }
    for (const name of names) {
      const title = this.#text(name);
      const button = element("button", { type: "button", textContent: this.#text("update") });
      button.setAttribute("aria-label", `${this.#text("update")}: ${title}`);
      const strip = element(
        "div",
        { className: "update" },
        element(
          "div",
          {},
          element("b", { textContent: this.#text("update_available") }),
          element("small", { textContent: this.#text(`${name}_new`) }),
        ),
        button,
      );
      button.addEventListener("click", async () => {
        status.textContent = "";
        if (!(await this.#mayUpdate(title, this.#text(`${name}_new`)))) return;
        try {
          const { language } = this.#hass;
          const { path, yaml } = await this.#ask("ready_made", { name, language });
          await this.#hass.callWS({
            type: "blueprint/save", domain: "automation", path, yaml, allow_override: true,
          });
          strip.remove();
          status.className = "status";
          status.textContent = this.#text("updated", { name: title });
        } catch (error) {
          console.error("HA2ATV Notifications:", error);
          status.className = "status error";
          status.textContent = this.#text("not_updated");
        }
      });
      rows[name]?.append(strip);
    }
  }

  #mayUpdate(name, news) {
    const cancel = element("button", { value: "", textContent: this.#text("cancel") });
    const update = element("button", { value: "yes", textContent: this.#text("update") });
    const title = element("h2", { id: "update-title", textContent: this.#text("update_title", { name }) });
    const dialog = element(
      "dialog",
      {},
      element(
        "form",
        { method: "dialog" },
        title,
        element("h3", { textContent: this.#text("whats_new") }),
        element("p", { className: "news", textContent: news }),
        element("p", { textContent: this.#text("update_note") }),
        element("div", {}, cancel, update),
      ),
    );
    dialog.setAttribute("aria-labelledby", title.id);
    this.shadowRoot.append(dialog);
    dialog.showModal();
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => {
        dialog.remove();
        resolve(dialog.returnValue === "yes");
      });
    });
  }

  /* Adds the automation to Home Assistant's blueprints, and opens a new one made from it. */
  async #setUp(name) {
    const { language } = this.#hass;
    const { path, yaml } = await this.#ask("ready_made", { name, language });
    try {
      await this.#hass.callWS({ type: "blueprint/save", domain: "automation", path, yaml });
    } catch (error) {
      // The one already there may have the owner's own changes, so it stays.
      if (error?.code !== "already_exists") throw error;
    }
    visit(BLUEPRINTS);
    await choose(path);
  }

  #toggle(list, name, on, note) {
    const input = element("input", { type: "checkbox", checked: on });
    input.setAttribute("role", "switch");
    const words = element("div", {}, element("b", { textContent: name }));
    if (note) words.append(element("small", { textContent: note }));
    list.append(element("label", {}, input, element("span"), words));
    return input;
  }

  #row(setting, note) {
    const choices = this.data.choices[setting];
    const now = this.data.settings[setting];
    const controls =
      setting === "icon_color"
        ? this.#swatches(setting, choices, now)
        : this.#segments(setting, choices, now, (value) => this.#choice(setting, value));
    const row = element(
      "fieldset",
      {},
      element("legend", { textContent: this.#text(setting) }),
      controls,
    );
    if (note) row.append(element("p", { className: "note", textContent: this.#text(note) }));
    row.addEventListener("change", (event) =>
      this.#save(setting, choices.find((value) => String(value) === event.target.value)),
    );
    return row;
  }

  /* The owner's own words. Left empty, it goes back to the ones it came with. */
  #noteText(shown) {
    const setting = "door_note_text";
    const { text, longest } = this.data.door_note;
    const input = element("input", {
      type: "text",
      name: setting,
      value: this.data.settings[setting],
      placeholder: text,
      maxLength: longest,
    });
    input.setAttribute("aria-label", this.#text(setting));
    input.addEventListener("change", (event) => {
      event.stopPropagation();
      input.value = input.value.trim() || text;
      this.#save(setting, input.value);
    });
    this.noteText = element("label", { className: "words", hidden: !shown }, input);
    return this.noteText;
  }

  #categories() {
    const card = element(
      "section",
      { className: "card group" },
      element("h2", { textContent: this.#text("categories") }),
    );
    const some = this.data.categories;
    if (some.length) {
      const list = element("div", { className: "switches" });
      for (const { name, on } of some) {
        const input = this.#toggle(list, name, on);
        input.addEventListener("change", () => this.#switch(name, input));
      }
      card.append(list);
    } else {
      card.append(element("p", { className: "none", textContent: this.#text("no_categories") }));
    }
    const note = this.#text(some.length ? "categories_note" : "no_categories_note");
    card.append(element("p", { className: "note", textContent: note }));
    return card;
  }

  #switch(name, input) {
    const on = input.checked;
    this.#say("");
    this.#saving = this.#saving
      .then(() => this.#ask("category", { name, on }))
      .catch((error) => {
        this.#fail(error, "failed");
        input.checked = !on;
      });
  }

  #segments(name, choices, now, label) {
    const group = element("div", { className: "segments" });
    for (const value of choices) {
      group.append(
        element(
          "label",
          {},
          element("input", { type: "radio", name, value: String(value), checked: value === now }),
          element("span", { textContent: label(value) }),
        ),
      );
    }
    return group;
  }

  #swatches(name, choices, now) {
    const group = element("div", { className: "swatches" });
    for (const value of choices) {
      const input = element("input", { type: "radio", name, value, checked: value === now });
      input.setAttribute("aria-label", this.#choice(name, value));
      const swatch = element("span", { innerHTML: CHECK });
      swatch.style.background = this.data.colors[value];
      group.append(element("label", { title: this.#choice(name, value) }, input, swatch));
    }
    return group;
  }

  /* Saves go one after another, so quick clicks cannot finish out of order. */
  #save(setting, value) {
    this.#asked[setting] = value;
    this.#say("");
    this.#saving = this.#saving
      .then(() => this.#ask("save", { settings: { [setting]: value } }))
      .then(() => {
        this.data.settings[setting] = value;
        if (setting === "door_note") this.noteText.hidden = !value;
        if (setting === "quiet_hours") this.quietTimes.hidden = !value;
        this.#redraw();
      })
      .catch((error) => {
        this.#fail(error, "failed");
        if (this.#asked[setting] === value) delete this.#asked[setting];
        const kept = String(this.data.settings[setting]);
        for (const input of this.shadowRoot.querySelectorAll(`input[name="${setting}"]`))
          if (["text", "time"].includes(input.type)) {
            // Words typed since then are still waiting to be saved.
            if (input.value === value) input.value = kept;
          } else if (input.type === "checkbox") input.checked = this.data.settings[setting];
          else input.checked = input.value === kept;
      });
  }

  async #draw() {
    const turn = ++this.#newest;
    const sample = this.#sample;
    const { image } = await this.#ask("preview", { sample });
    if (turn !== this.#newest) return;
    const opened = sample === "opened";
    const picture = opened ? this.#full : this.picture;
    picture.src = image;
    picture.alt = this.#text(sample === "one" ? "one_notification" : sample);
    this.#full.hidden = !opened;
    this.popup.hidden = opened;
  }

  #redraw() {
    this.#draw().catch((error) => this.#fail(error, "no_answer"));
  }

  async #test() {
    if (this.testing) return;
    this.testing = true;
    this.test.setAttribute("aria-disabled", "true");
    this.#say("");
    try {
      await this.#saving;
      const { waiting } = await this.#ask("test", { details: this.#sample === "opened" });
      this.#say(waiting ? "waiting" : "sent");
    } catch (error) {
      this.#fail(error, "no_answer");
    } finally {
      this.testing = false;
      this.test.removeAttribute("aria-disabled");
    }
  }

  #fail(error, key) {
    console.error("HA2ATV Notifications:", error);
    this.#say(key, true);
  }

  #say(key, wrong = false) {
    this.status.textContent = key ? this.#text(key) : "";
    this.status.classList.toggle("error", wrong);
    this.status.classList.toggle("sent", key === "sent");
    if (key === "sent") this.status.insertAdjacentHTML("afterbegin", CHECK);
  }
}

if (!customElements.get("ha2atv-notifications-settings"))
  customElements.define("ha2atv-notifications-settings", AlertsSettings);
