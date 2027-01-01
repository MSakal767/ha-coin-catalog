// Coin Catalog sidebar page. Plain web component, no build step.

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
// A link to an address from another service, only when it is a web address.
// Anything else (javascript: for example) is shown as plain text.
const webLink = (url, text) =>
  /^https?:\/\//i.test(String(url ?? "")) ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>` : esc(text);
const money = (v) =>
  v === null || v === undefined || v === "" ? "–" : Number(v).toLocaleString(undefined, { style: "currency", currency: "USD" });
const DOMAIN = "coin_catalog";
// Short names for where an item's value came from.
const SOURCE_LABELS = { manual: "mine", redbook: "Red Book", pcgs: "pcgs", melt: "melt" };
const srcLabel = (v) => SOURCE_LABELS[v] ?? v ?? "";
// Home Assistant's own icon (mdi) where the page runs inside Home Assistant,
// or a plain character where ha-icon isn't loaded.
const icon = (name, fallback) =>
  customElements.get("ha-icon") ? `<ha-icon icon="${name}" aria-hidden="true"></ha-icon>` : `<span aria-hidden="true">${fallback}</span>`;
const LOGO_URL = new URL("logo.webp" + new URL(import.meta.url).search, import.meta.url).href;
// The version this page was loaded as (Home Assistant adds ?v=VERSION). When
// Home Assistant runs a newer one, the page asks to be reloaded.
const PANEL_VERSION = new URL(import.meta.url).searchParams.get("v");
const VERSION_CHECK_MS = 10 * 60 * 1000;
const PCGS_DETAIL_FIELDS = ["mintage", "obverse_designer", "edge", "variety", "series", "composition", "fineness", "weight_g", "diameter_mm"];
// Values only a PCGS lookup writes; saved with the coin when it is saved.
const PCGS_VALUE_KEYS = ["pcgs_value", "pcgs_value_date", "pcgs_link"];
// NGC's own cert check. An NGC holder's QR code links straight to the coin's page there.
// NGC has no public data feed, so the app only opens NGC's page; nothing is fetched.
const NGC_LOOKUP = "https://www.ngccoin.com/certlookup/";
const NGC_PAGE = /^https:\/\/(www\.)?ngccoin\.com\/certlookup\/[^\s"'<>]+$/i;
// An NGC cert number as NGC prints it, like 1234567-001. Ten digits typed
// without the dash get it back; anything that isn't a cert number gives null.
const ngcCert = (v) => {
  const s = String(v ?? "").replace(/\s+/g, "");
  if (/^\d{10}$/.test(s)) return `${s.slice(0, 7)}-${s.slice(7)}`;
  return /^\d{5,10}(-\d{1,4})?$/.test(s) ? s : null;
};
// NGC's results page for a cert number and its numeric grade (NGC asks for both):
// https://www.ngccoin.com/certlookup/<cert>/<grade>/
const ngcVerifyUrl = (cert, grade) => {
  const c = ngcCert(cert);
  const g = Number(grade);
  return c && Number.isInteger(g) && g >= 1 && g <= 70 ? `${NGC_LOOKUP}${encodeURIComponent(c)}/${g}/` : null;
};
const PCGS_PAGE = /^https:\/\/(www\.)?pcgs\.com\/[^\s"'<>]*$/i;
// The help topic the Help button opens from each tab.
// Rows drawn at a time in a list; more come as you scroll.
const LIST_PAGE = 150;
// Phone layout below this width.
const PHONE_QUERY = "(max-width: 600px)";
const HELD = ["owned", "for_trade", "duplicate"];
const STATUS_FILTERS = [["held", "In my collection"], ["owned", "Owned"], ["for_trade", "For trade"], ["duplicate", "Duplicate"], ["sold", "Sold"], ["all", "All, sold too"]];
const VALUE_FILTERS = [["", "Any value"], ["own_none", "No value of my own"], ["none", "No value at all"]];
const NO_ANSWER = "__none__";
const compact = (v) => String(v).toLowerCase().replace(/[\s-]+/g, "");
const HELP_FOR_TAB = { collection: "coins", mintsets: "mintsets", wanted: "wanted", sets: "goals", grading: "grading", reports: "reports", io: "io", gaps: "ai" };
// Fields the AI may fill. It never sets a grade, a value or PCGS data.
const AI_SET_ONLY = ["pieces_in_set", "contents", "mint_product_code"];

class CoinCatalogPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "collection";
    this._search = "";
    this._sort = { key: "title", dir: 1 };
    this._photoUrls = {};
    this._data = null;
    this._schema = null;
    this._editing = null;
    this._range = 365;
    this._report = { group: "year", photos: true, sold: false, location: false, pcgs: false, for: "" };
    this._pcgsFilled = {};
    // Help tab: which topics are open, the help search, and a topic to jump to.
    this._helpOpenIds = new Set();
    this._helpQuery = "";
    this._helpJump = null;
    // Coins, Mint sets and Want list: filters, and how many rows are drawn.
    this._filters = { collection: { status: "held" }, mintsets: { status: "held" }, wanted: {} };
    this._shown = LIST_PAGE;
    this._phoneQuery = window.matchMedia ? window.matchMedia(PHONE_QUERY) : null;
    this._phone = !!this._phoneQuery?.matches;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._load();
  }
  connectedCallback() {
    this._onVisible = () => { if (document.visibilityState === "visible") this._checkVersion(); };
    document.addEventListener("visibilitychange", this._onVisible);
    this._versionTimer = setInterval(() => this._checkVersion(), VERSION_CHECK_MS);
    this._onPhone = () => {
      const phone = !!this._phoneQuery?.matches;
      if (phone === this._phone) return;
      this._phone = phone;
      if (this._data) this._render();
    };
    this._phoneQuery?.addEventListener?.("change", this._onPhone);
  }

  disconnectedCallback() {
    document.removeEventListener("visibilitychange", this._onVisible);
    clearInterval(this._versionTimer);
    this._phoneQuery?.removeEventListener?.("change", this._onPhone);
    this._photoObserver?.disconnect();
  }

  set narrow(v) { this._narrow = v; }
  set panel(v) { this._panel = v; }

  get _admin() { return this._hass?.user?.is_admin; }

  async _ws(type, extra = {}) {
    return this._hass.callWS({ type: `${DOMAIN}/${type}`, ...extra });
  }

  async _load() {
    try {
      if (!this._schema) this._schema = await this._ws("schema");
      this._data = await this._ws("list");
      this._hay = null;
      this._error = null;
      this._noteVersion(this._data.version);
    } catch (err) {
      this._error = err.message || String(err);
    }
    this._render();
  }

  // ---------- reload after an update ----------

  async _checkVersion() {
    if (!this._hass || !PANEL_VERSION) return;
    try {
      const { version } = await this._ws("version");
      if (this._noteVersion(version)) this._showUpdateNotice();
    } catch (err) { /* Home Assistant may be restarting; try again later */ }
  }

  // Returns true when the notice should newly show.
  _noteVersion(version) {
    if (!PANEL_VERSION || !version || version === PANEL_VERSION || this._newVersion === version) return false;
    this._newVersion = version;
    return true;
  }

  // Fills in only the notice, so an open coin window stays as it is.
  _showUpdateNotice() {
    const slot = this.shadowRoot.querySelector("#update-slot");
    if (!slot) return;
    slot.innerHTML = this._updateNotice();
    slot.querySelector("#reload")?.addEventListener("click", () => location.reload());
  }

  _updateNotice() {
    if (!this._newVersion) return "";
    return `<div class="update" role="status"><span>Coin Catalog ${esc(this._newVersion)} is installed, but this page still runs ${esc(PANEL_VERSION)}. Reload the page to use the new version.</span><button id="reload" class="primary">Reload</button></div>`;
  }

  // A message for the user. While an item window is open it shows inside the
  // window, because Home Assistant's own toast sits behind an open window.
  _toast(message, error = false) {
    const box = this.shadowRoot.querySelector("#dlg[open] #lookup");
    if (box) {
      box.innerHTML = `<div class="${error ? "error" : "info"}" role="${error ? "alert" : "status"}">${esc(message)}</div>`;
      box.scrollIntoView?.({ block: "nearest" });
      return;
    }
    const ev = new Event("hass-notification", { bubbles: true, composed: true });
    ev.detail = { message };
    this.dispatchEvent(ev);
  }

  // ---------- rendering ----------

  // The page is redrawn inside #page only. The item windows (#dlg, #zoom) stay
  // as they are, so a redraw behind an open window never closes it.
  _render() {
    const s = this._data?.stats;
    let page = this.shadowRoot.querySelector("#page");
    if (!page) {
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><div id="page"></div>
        <dialog id="dlg"></dialog>
        <dialog id="zoom" aria-label="Photo"></dialog>`;
      page = this.shadowRoot.querySelector("#page");
      this._bindWindow();
    }
    const n = this._narrow;
    page.innerHTML = `
      <div class="top ${n ? "narrow" : ""}">
        ${n ? `<button class="icon" id="menu" aria-label="Menu" title="Menu">${icon("mdi:menu", "☰")}</button>` : ""}
        <img class="logo" src="${LOGO_URL}" alt="" width="40" height="40">
        <h1>My Coin Catalog</h1>
        <span class="spacer"></span>
        <button id="help-btn" class="${n ? "icon" : ""}" aria-label="Help" title="How to set up and use Coin Catalog">${n ? icon("mdi:help-circle-outline", "?") : "Help"}</button>
        ${this._admin ? `<button id="refresh-all" class="${n ? "icon" : ""}" aria-label="Refresh values" title="Refresh spot prices and PCGS values now">${n ? icon("mdi:refresh", "⟳") : "Refresh values"}</button>` : ""}
      </div>
      <div id="update-slot">${this._updateNotice()}</div>
      ${this._error ? `<div class="error">${esc(this._error)}</div>` : ""}
      <div id="summary">${s ? this._summary(s) : `<p class="muted pad">Loading…</p>`}</div>
      <div class="tabs ${this._phone ? "phone" : ""}" role="tablist">
        ${[["collection", "Coins"], ["mintsets", "Mint sets"], ["wanted", "Want list"], ["sets", "Goals"], ["grading", "Grading"], ["reports", "Value and reports", "Value"], ["io", "Import and export", "Import/export"], ...(this._admin ? [["gaps", "Fill gaps", "Gaps"]] : []), ["help", "Help"]]
          .map(([k, l, short]) => `<button class="tab ${this._tab === k ? "on" : ""}" data-tab="${k}" role="tab" aria-selected="${this._tab === k}">${this._phone && short ? short : l}</button>`).join("")}
      </div>
      <div class="body">${this._data ? this._tabBody() : ""}</div>
      ${this._usesPcgs() ? this._pcgsCredit() : ""}`;
    this._bind();
  }

  // ---------- item windows: ask before losing unsaved changes ----------

  _dlg() { return this.shadowRoot.querySelector("#dlg"); }

  // Set up once: Esc asks first when there are unsaved changes.
  _bindWindow() {
    const dlg = this._dlg();
    dlg.addEventListener("cancel", (e) => { if (!this._okToLeave()) e.preventDefault(); });
    dlg.addEventListener("close", () => { this._dlgRead = null; this._dlgExtra = null; });
    // A click elsewhere in the window closes the coin window's Look up menu.
    dlg.addEventListener("click", (e) => {
      const menu = dlg.querySelector("#lookup-menu");
      if (menu?.open && !menu.contains(e.target)) menu.open = false;
    });
  }

  // Remembers what the open window holds now, so closing it can tell whether
  // anything changed. read() gives the window's values; extra() reports changes
  // that aren't in its fields (like a PCGS lookup waiting to be saved).
  _markClean(read, extra = null) {
    this._dlgRead = read;
    this._dlgExtra = extra;
    this._dlgStart = JSON.stringify(read());
  }

  _isDirty() {
    if (!this._dlgRead || !this._dlg().open) return false;
    try {
      return JSON.stringify(this._dlgRead()) !== this._dlgStart || !!this._dlgExtra?.();
    } catch (err) { return false; }
  }

  // True when the window can close: nothing unsaved, or the user says to leave it.
  _okToLeave() {
    return !this._isDirty() || confirm("You have changes in this window that aren't saved. Close it without saving them?");
  }

  _closeDlg() { if (this._okToLeave()) this._dlg().close(); }

  _usesPcgs() {
    return !!(this._data && (this._data.stats.pcgs_value_part || this._data.coins.some((c) => (c.pcgs_value !== undefined && c.pcgs_value !== null) || c.pcgs_link || (c.pcgs_fields || []).length)));
  }

  // Credit that PCGS's End User Agreement asks for wherever its data shows.
  _pcgsCredit() {
    // PCGS's agreement asks for its logo (its Exhibit A) beside the credit. The
    // app doesn't ship it: the owner adds the file PCGS gives them as
    // config/coin_catalog/pcgs_logo.png, and the schema then names its address.
    const url = this._schema.pcgs_logo_url;
    const logo = url ? `<img class="pcgslogo" src="${esc(url)}" alt="PCGS">` : "";
    return `<div class="pcgs">${logo}PCGS price guide data comes from <a href="${esc(this._schema.pcgs_link)}" target="_blank" rel="noopener">www.pcgs.com</a>; ${esc(this._schema.pcgs_credit)}</div>`;
  }

  // Shown by the export and backup buttons when the catalog holds PCGS data.
  _ownUseNote() {
    return `<p class="note ownuse small">${esc(this._schema.pcgs_own_use_note)} The file says so too. For a list to send to someone else, use the report on the Value and reports tab, which leaves PCGS values out.</p>`;
  }

  // Credit that MetalpriceAPI's free plan asks for wherever its prices show.
  // Only when at least one spot price in use came from them, not typed in.
  _metalsCredit() {
    const sc = this._schema;
    if (!this._data?.stats?.spot_from_feed || !sc?.metals_link) return "";
    return `<span class="metals">Powered by <a href="${esc(sc.metals_link)}" title="${esc(sc.metals_link_title)}" target="_blank" rel="noopener">${esc(sc.metals_name)}</a></span>`;
  }

  _summary(s) {
    const gainCls = s.gain >= 0 ? "up" : "down";
    const main = `
      <div class="card"><div class="k">Collection value</div><div class="v">${money(s.total_value)}</div>
        ${s.unvalued_count ? `<div class="muted small">${s.unvalued_count} without a value</div>` : ""}</div>
      <div class="card"><div class="k">Cost</div><div class="v">${money(s.total_cost)}</div></div>
      <div class="card"><div class="k">Gain or loss</div><div class="v ${gainCls}">${money(s.gain)}</div>
        ${s.unvalued_count ? `<div class="muted small" title="${esc(`Leaves out ${money(s.unvalued_cost)} paid for items without a value`)}">On items with a value</div>` : ""}</div>`;
    // On a phone the three main totals sit in one row; the rest fold away.
    if (this._phone) {
      return `<div class="cards phone">${main}</div>
        <details class="more-cards"${this._moreCards ? " open" : ""}><summary>More totals</summary><div class="cards">${this._otherCards(s)}</div></details>
        ${s.last_refresh_note ? `<div class="note">Last refresh: ${esc(s.last_refresh_note)}</div>` : ""}`;
    }
    return `<div class="cards">${main}${this._otherCards(s)}</div>
    ${s.last_refresh_note ? `<div class="note">Last refresh: ${esc(s.last_refresh_note)}</div>` : ""}`;
  }

  _otherCards(s) {
    return `
      <div class="card"><div class="k">Melt value</div><div class="v">${money(s.melt_value)}</div></div>
      <div class="card"><div class="k">Coins</div><div class="v">${s.coin_count}</div><div class="muted small">${s.wanted_count} wanted</div></div>
      <div class="card"><div class="k">Mint sets</div><div class="v">${s.mint_set_count ?? 0}</div></div>
      <div class="card"><div class="k">Spot (per oz)</div>
        <div class="small">Gold ${money(s.gold_spot)}<br>Silver ${money(s.silver_spot)}<br>Platinum ${money(s.platinum_spot)}</div>
        ${this._metalsCredit() ? `<div class="small">${this._metalsCredit()}</div>` : ""}</div>
      ${s.grading_open ? `<div class="card"><div class="k">Away for grading</div><div class="v">${s.grading_open}</div></div>` : ""}
      ${s.pcgs_calls_left !== null ? `<div class="card"><div class="k">PCGS lookups left today</div><div class="v">${s.pcgs_calls_left}</div></div>` : ""}`;
  }

  _tabBody() {
    if (this._tab === "sets") return this._setsBody();
    if (this._tab === "io") return this._ioBody();
    if (this._tab === "grading") return this._gradingBody();
    if (this._tab === "reports") return this._reportsBody();
    if (this._tab === "help") return this._helpBody();
    if (this._tab === "gaps") return this._gapsBody();
    return this._listBody(this._tab);
  }

  _isSet(c) { return (c.item_type || "Coin") !== "Coin"; }

  // Grade as printed on a label: "MS-65 RD", "PR-69 DCAM", "VF-30 Details".
  _gradeText(c, key = "grade") {
    const n = Number(c[key]);
    if (c[key] === undefined || c[key] === null || c[key] === "" || Number.isNaN(n)) return "";
    let label = String(this._gradeLabel(n));
    const strike = String(c.strike_type || "").toLowerCase();
    if (key === "grade" && n >= 60 && (strike === "proof" || strike === "reverse proof")) label = label.replace(/^MS/, "PR");
    if (key === "grade" && n >= 60 && strike === "specimen") label = label.replace(/^MS/, "SP");
    if (key === "grade" && c.designation) label += ` ${c.designation}`;
    if (key === "grade" && c.details_grade) label += " Details";
    return label;
  }

  // Each item's searchable text, made once per item.
  _haystack(c) {
    // Kept per item object, so a fresh list from Home Assistant starts fresh.
    if (!this._hay) this._hay = new WeakMap();
    let hay = this._hay.get(c);
    if (!hay) {
      const text = ["title", "item_type", "denomination", "year", "mint_mark", "series", "variety", "pcgs_number", "numista_id", "redbook_number", "cert_number", "storage_location", "tags", "notes", "contents", "designation", "grading_service"]
        .map((k) => String(c[k] ?? "")).concat(this._gradeText(c)).join(" ").toLowerCase();
      hay = { text, compact: compact(text) };
      this._hay.set(c, hay);
    }
    return hay;
  }

  // An item with no value of its own (My value or Red Book), so the insurance
  // report, which leaves PCGS values out, shows it at melt value or $0.
  _noOwnValue(c) {
    const has = (v) => v !== undefined && v !== null && v !== "";
    const source = String(c.value_source || "Auto").toLowerCase();
    if (source === "melt") return false;
    if (source === "manual") return !has(c.manual_value);
    if (source === "red book") return !has(c.redbook_value);
    return !has(c.manual_value) && !has(c.redbook_value);
  }

  _filterState(mode) { return this._filters[mode] || (this._filters[mode] = {}); }

  // The items a list tab shows: tab, filters and search.
  _filtered(mode) {
    const f = this._filterState(mode);
    let coins = this._data.coins.filter((c) =>
      mode === "wanted" ? c.status === "wanted"
        : c.status !== "wanted" && (mode === "mintsets" ? this._isSet(c) : !this._isSet(c)));
    if (mode !== "wanted") {
      const st = f.status || "held";
      if (st === "held") coins = coins.filter((c) => HELD.includes(c.status || "owned"));
      else if (st !== "all") coins = coins.filter((c) => (c.status || "owned") === st);
    }
    const match = (v, want) => (want === NO_ANSWER ? v === undefined || v === null || v === "" : String(v ?? "") === want);
    const kindKey = mode === "mintsets" ? "item_type" : "denomination";
    if (f.kind) coins = coins.filter((c) => match(c[kindKey], f.kind));
    if (f.location) coins = coins.filter((c) => match(c.storage_location, f.location));
    if (f.goal) coins = coins.filter((c) => match(c.set_id, f.goal));
    if (f.value === "own_none") coins = coins.filter((c) => this._noOwnValue(c));
    if (f.value === "none") coins = coins.filter((c) => c.value_total === null || c.value_total === undefined);
    const words = this._search.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (words.length) {
      coins = coins.filter((c) => {
        const hay = this._haystack(c);
        return words.every((w) => hay.text.includes(w) || (compact(w) && hay.compact.includes(compact(w))));
      });
    }
    const { key, dir } = this._sort;
    return coins.sort((a, b) => {
      const x = a[key] ?? "", y = b[key] ?? "";
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * dir;
    });
  }

  _gradeLabel(n) {
    const g = this._schema.grades.find((x) => x.value === n);
    return g ? g.label : n ?? "";
  }

  _statusTag(c) {
    const st = c.status || "owned";
    if (st === "owned" || st === "wanted") return "";
    const label = (this._schema.statuses.find((x) => x.value === st) || {}).label || st;
    return `<span class="tag ${esc(st)}">${esc(label)}</span>`;
  }

  // Choices for the filter lists, from what the items hold.
  _filterChoices(mode, key) {
    const items = this._data.coins.filter((c) =>
      mode === "wanted" ? c.status === "wanted" : c.status !== "wanted" && (mode === "mintsets" ? this._isSet(c) : !this._isSet(c)));
    const seen = new Set();
    let blank = false;
    items.forEach((c) => { const v = c[key]; if (v === undefined || v === null || v === "") blank = true; else seen.add(String(v)); });
    return { values: [...seen].sort((a, b) => a.localeCompare(b, undefined, { numeric: true })), blank };
  }

  _filtersBar(mode) {
    const f = this._filterState(mode);
    const sets = mode === "mintsets";
    const opt = (value, label, on) => `<option value="${esc(value)}" ${on ? "selected" : ""}>${esc(label)}</option>`;
    const pick = (name, label, all, key, notRecorded) => {
      const { values, blank } = this._filterChoices(mode, key);
      if (!values.length && !blank) return "";
      return `<label><span>${label}</span><select data-filter="${name}"><option value="">${all}</option>
        ${values.map((v) => opt(v, v, f[name] === v)).join("")}${blank ? opt(NO_ANSWER, notRecorded, f[name] === NO_ANSWER) : ""}</select></label>`;
    };
    const goals = this._data.sets || [];
    const parts = [];
    if (mode !== "wanted") parts.push(`<label><span>Status</span><select data-filter="status">${STATUS_FILTERS.map(([v, l]) => opt(v, l, (f.status || "held") === v)).join("")}</select></label>`);
    parts.push(sets ? pick("kind", "Set type", "All set types", "item_type", "Not recorded") : pick("kind", "Denomination", "All denominations", "denomination", "Not recorded"));
    if (mode !== "wanted") parts.push(pick("location", "Stored in", "Anywhere", "storage_location", "Not recorded"));
    if (goals.length) parts.push(`<label><span>Goal</span><select data-filter="goal"><option value="">Any goal</option>${goals.map((g) => opt(g.id, g.name, f.goal === g.id)).join("")}${opt(NO_ANSWER, "No goal", f.goal === NO_ANSWER)}</select></label>`);
    if (mode !== "wanted") parts.push(`<label><span>Value</span><select data-filter="value">${VALUE_FILTERS.map(([v, l]) => opt(v, l, (f.value || "") === v)).join("")}</select></label>`);
    return parts.join("");
  }

  // How many filters differ from the usual (status "In my collection").
  _filterCount(mode) {
    const f = this._filterState(mode);
    return ["kind", "location", "goal", "value"].filter((k) => f[k]).length + (mode !== "wanted" && (f.status || "held") !== "held" ? 1 : 0);
  }

  _listBody(mode) {
    const wanted = mode === "wanted";
    const sets = mode === "mintsets";
    const count = this._filterCount(mode);
    const openFilters = !this._phone || this._filtersOpen;
    return `
      <div class="bar wrap">
        <input id="search" type="search" placeholder="${wanted ? "Search want list" : sets ? "Search mint sets" : "Search coins, grades like MS-65"}" aria-label="${wanted ? "Search want list" : sets ? "Search mint sets" : "Search coins"}" value="${esc(this._search)}">
        ${this._phone ? `<button id="filters-btn" aria-expanded="${openFilters}" aria-controls="filters">Filters${count ? ` (${count})` : ""}</button>` : ""}
        ${this._admin && sets ? `<button id="add-year-set" class="primary">Add ${new Date().getFullYear()} set</button><button id="add-run">Add several years</button>` : ""}
        ${this._admin && !sets ? `<button id="add" class="primary">${wanted ? "Add wanted item" : "Add coin"}</button>` : ""}
        ${this._admin && mode === "collection" ? `<button id="scan-add" title="Take a photo of a PCGS or NGC holder label">Scan a slab</button>` : ""}
        ${this._admin && (mode === "collection" || sets) ? `<button id="scan-pkg" title="Take a photo of the barcode on a coin or set package">Scan package</button>` : ""}
      </div>
      <div id="filters" class="filters" ${openFilters ? "" : "hidden"}>${this._filtersBar(mode)}</div>
      <div id="listinfo" class="listinfo muted small" role="status"></div>
      <div id="list"></div>`;
  }

  // Draws only the rows (and the line above them), so typing in the search
  // box or changing a filter doesn't rebuild the page.
  _renderList() {
    const mode = this._tab;
    const box = this.shadowRoot.querySelector("#page #list");
    if (!box || !["collection", "mintsets", "wanted"].includes(mode)) return;
    const wanted = mode === "wanted";
    const sets = mode === "mintsets";
    const all = this._filtered(mode);
    const coins = all.slice(0, this._shown);
    const tabItems = this._data.coins.filter((c) =>
      wanted ? c.status === "wanted" : c.status !== "wanted" && (sets ? this._isSet(c) : !this._isSet(c)));
    const info = this.shadowRoot.querySelector("#page #listinfo");
    if (info) {
      const f = this._filterState(mode);
      const sold = !wanted && (f.status || "held") === "held" ? tabItems.filter((c) => c.status === "sold").length : 0;
      const filtered = this._filterCount(mode) || this._search.trim();
      const bits = [];
      if (all.length !== tabItems.length) bits.push(`Showing ${all.length} of ${tabItems.length}`);
      if (sold && !this._search.trim() && this._filterCount(mode) === 0) bits.push(`${sold} sold not shown`);
      info.innerHTML = bits.length ? `${esc(bits.join(" · "))}${filtered ? ` · <a href="#" id="clear-filters">Clear filters and search</a>` : ` · <a href="#" id="show-sold">Show sold</a>`}` : "";
    }
    if (!all.length) {
      const any = tabItems.length;
      box.innerHTML = `<p class="muted pad">${any ? "Nothing matches. Try another word, or clear the filters." : wanted ? "Nothing on the want list yet." : sets ? "No mint sets yet. Add this year's set, or several years at once." : "No coins yet. Add one, or import a CSV."}${!any && !wanted && !sets && !this._data.coins.length ? ` New here? <a href="#" data-help="start">See Help</a> for setup and how each part works.` : ""}</p>`;
      this._watchPhotos();
      return;
    }
    const more = all.length > coins.length
      ? `<div class="more"><button type="button" id="more-rows">Show more (${all.length - coins.length} left)</button></div>` : "";
    box.innerHTML = (this._phone ? this._phoneRows(coins, mode) : this._tableRows(coins, mode)) + more;
    this._watchPhotos();
    const btn = box.querySelector("#more-rows");
    if (btn && "IntersectionObserver" in window) {
      // Loads the next rows on its own as you scroll near the end.
      this._moreObserver?.disconnect();
      this._moreObserver = new IntersectionObserver((entries) => {
        if (entries.some((e) => e.isIntersecting)) { this._moreObserver.disconnect(); this._showMore(); }
      }, { rootMargin: "400px" });
      this._moreObserver.observe(btn);
    }
  }

  _showMore() {
    this._shown += LIST_PAGE;
    this._renderList();
  }

  _thumb(c) {
    const slot = (c.photos || []).includes("obverse") ? "obverse" : (c.photos || [])[0];
    return slot ? `<img class="thumb" data-photo="${esc(c.id)}/${esc(slot)}" alt="" loading="lazy">` : `<span class="thumb none"></span>`;
  }

  _valueCell(c, k) {
    const from = k.startsWith("value") && c.value_from ? `<span class="src">${esc(srcLabel(c.value_from))}</span>` : "";
    return `${money(c[k])}${from}`;
  }

  _tableRows(coins, mode) {
    const wanted = mode === "wanted";
    const sets = mode === "mintsets";
    const cols = wanted
      ? [["title", "Item"], ["year", "Year"], ["mint_mark", "Mint"], ["target_grade", "Target grade"], ["budget", "Budget"], ["value_each", "Value now"]]
      : sets
        ? [["title", "Set"], ["year", "Year"], ["packaging", "Packaging"], ["quantity", "Qty"], ["value_total", "Value"], ["cost_basis", "Cost"], ["storage_location", "Stored in"]]
        : [["title", "Coin"], ["year", "Year"], ["mint_mark", "Mint"], ["grade", "Grade"], ["quantity", "Qty"], ["value_total", "Value"], ["cost_basis", "Cost"], ["storage_location", "Stored in"]];
    const cell = (c, k) => {
      if (["value_total", "value_each", "cost_basis", "budget"].includes(k)) return this._valueCell(c, k);
      if (k === "packaging") {
        const bits = [c.original_packaging && "original", c.certificate_kept && "certificate", c.outer_box && "box"].filter(Boolean);
        return esc(bits.join(", ") || "–");
      }
      if (k === "grade" || k === "target_grade") return esc(this._gradeText(c, k));
      if (k === "title") return `<span class="tcell">${this._thumb(c)}<span>${esc(c.title)}${this._statusTag(c)}</span></span>`;
      return esc(c[k]);
    };
    return `<div class="tablewrap"><table>
        <thead><tr>${cols.map(([k, l]) => {
          const on = this._sort.key === k;
          const arrow = on ? ` ${this._sort.dir > 0 ? icon("mdi:arrow-up", "▲") : icon("mdi:arrow-down", "▼")}` : "";
          return `<th data-sort="${k}" aria-sort="${on ? (this._sort.dir > 0 ? "ascending" : "descending") : "none"}"><button type="button" class="sort">${l}${arrow}</button></th>`;
        }).join("")}</tr></thead>
        <tbody>${coins.map((c) => `<tr data-id="${esc(c.id)}" tabindex="0">${cols.map(([k]) => `<td class="${k}">${cell(c, k)}</td>`).join("")}</tr>`).join("")}</tbody>
      </table></div>`;
  }

  // Phone: one simple row per item, with name, grade and value.
  _phoneRows(coins, mode) {
    const wanted = mode === "wanted";
    const sets = mode === "mintsets";
    const sorts = wanted
      ? [["title", "Name"], ["year", "Year"], ["budget", "Budget"]]
      : [["title", "Name"], ["year", "Year"], ...(sets ? [] : [["grade", "Grade"]]), ["value_total", "Value"], ["cost_basis", "Cost"]];
    const sortBar = `<div class="psort"><label><span>Sort by</span><select id="psort">${sorts.map(([k, l]) => `<option value="${k}" ${this._sort.key === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
      <button type="button" id="pdir" aria-label="${this._sort.dir > 0 ? "Sorted low to high" : "Sorted high to low"}" title="Change the order">${this._sort.dir > 0 ? icon("mdi:arrow-up", "▲") : icon("mdi:arrow-down", "▼")}</button></div>`;
    const row = (c) => {
      const grade = wanted ? (this._gradeText(c, "target_grade") && `want ${this._gradeText(c, "target_grade")}`) : this._gradeText(c);
      const sub = [grade, sets ? null : [c.year, c.mint_mark].filter(Boolean).join("-") || null, Number(c.quantity || 1) > 1 ? `×${c.quantity}` : null]
        .filter(Boolean).map(esc).join(" · ");
      const value = wanted ? (c.budget !== undefined && c.budget !== null ? `<div class="pv">${money(c.budget)}</div><div class="muted small">budget</div>` : "")
        : `<div class="pv">${money(c.value_total)}</div>${c.value_from ? `<div class="muted small">${esc(srcLabel(c.value_from))}</div>` : ""}`;
      return `<li class="prow" data-id="${esc(c.id)}" tabindex="0" role="button">
        ${this._thumb(c)}
        <div class="pmain"><div class="pt">${esc(c.title)}</div><div class="muted small">${sub}${this._statusTag(c)}</div></div>
        <div class="pval">${value}</div></li>`;
    };
    return `${sortBar}<ul class="plist">${coins.map(row).join("")}</ul>`;
  }

  _setsBody() {
    const prog = this._data.stats.sets;
    const sets = this._data.sets;
    return `
      <div class="bar">${this._admin ? `<button id="add-set" class="primary">Add goal</button>` : ""}</div>
      ${sets.length === 0 ? `<p class="muted pad">No goals yet. A goal, like "Lincoln cents 1909–1958", tracks how close you are to finishing a run of coins. Put a coin toward a goal from its "Where it stands" section. Packaged US Mint sets go on the Mint sets tab.</p>` : ""}
      ${sets.map((s) => {
        const p = prog[s.id] || {};
        const pct = p.percent ?? 0;
        return `<div class="set" data-set="${esc(s.id)}" ${this._admin ? `tabindex="0" role="button" aria-label="Edit goal ${esc(s.name)}"` : ""}>
          <div class="row"><strong>${esc(s.name)}</strong><span class="spacer"></span>
            <span>${p.have ?? 0}${p.target ? ` of ${p.target}` : ""}${p.percent !== null && p.percent !== undefined ? ` (${pct}%)` : ""}</span></div>
          <div class="progress"><div style="width:${pct}%"></div></div>
          ${s.notes ? `<div class="muted small">${esc(s.notes)}</div>` : ""}
        </div>`;
      }).join("")}`;
  }

  _ioBody() {
    return `
      <div class="pad">
        <h3>Export</h3>
        <p class="muted">A CSV opens in Excel or Google Sheets. Exports are for your own records and include PCGS values. For a list to send to an insurer, use the report on the Value and reports tab. Each row keeps the item's id, so importing the file again updates those items instead of adding them twice.</p>
        ${this._usesPcgs() ? this._ownUseNote() : ""}
        <div class="row gap">
          <button data-export="collection">Collection</button>
          <button data-export="wanted">Want list</button>
          <button data-export="all">Everything</button>
        </div>
        ${this._admin ? `
        <h3>Import</h3>
        <p class="muted">Import a CSV with a header row. Columns use the field names from an export (for example title, year, mint_mark, denomination, grade, price_paid).</p>
        <ul class="muted small">
          <li>A row with an id from an export updates that item. Only the columns in the file change.</li>
          <li>A row with no id is added as a new item, even if it looks the same as one you have. Two of the same set stay two items.</li>
          <li>To add another copy of an item in a spreadsheet, copy its row and clear the id cell.</li>
        </ul>
        <input type="file" id="import" accept=".csv,text/csv">
        <div id="import-result"></div>
        <h3>Full backup</h3>
        <p class="muted">One zip file with every coin and set, all their photos, your goals, grading submissions and value history. Keep a copy somewhere other than Home Assistant. Your keys and settings aren't in it. Home Assistant's own backups also include the catalog.</p>
        ${this._usesPcgs() ? this._ownUseNote() : ""}
        <button id="backup-download">Download backup</button>
        <h3>Restore a backup</h3>
        <p class="muted">Brings a backup zip back in. Nothing in the catalog is deleted. Items are matched by their id, so restoring the same backup twice doesn't double anything.</p>
        <div class="restore-opts">
          <label class="check"><input type="radio" name="restore-mode" value="keep" checked><span>Keep the items I have now, and add what's missing from the backup</span></label>
          <label class="check"><input type="radio" name="restore-mode" value="replace"><span>Replace items I have now with the backup's copy</span></label>
        </div>
        <input type="file" id="restore" accept=".zip,application/zip">
        <div id="restore-result"></div>` : ""}
        <h3>Sources</h3>
        <p class="muted small">Values from the PCGS Public API (PCGS price guide). Coin details and price estimates from Numista, shown live and not stored (only the N# is kept); this app is not made or endorsed by Numista. Spot prices from metalpriceapi.com. Package details from UPCitemdb.com's free lookup, kept so each barcode is asked about once. NGC Verify opens NGC's own cert lookup page. Values are estimates, not appraisals. This app is not made, affiliated with or endorsed by PCGS, NGC, Numista, MetalpriceAPI or UPCitemdb.</p>
        ${this._admin ? `<h3>Remove all PCGS data</h3>
        <p class="muted small">Deletes every PCGS price guide value and every detail a PCGS lookup filled in, and takes PCGS values out of the value history. PCGS numbers, grades and cert numbers stay, since they are on your own holders. Use this if you stop using PCGS or your PCGS agreement ends; PCGS's terms ask for every copy of its data to be deleted then, so also delete any CSV exports or backups you saved that hold PCGS data.</p>
        <button id="remove-pcgs" class="danger">Remove all PCGS data</button>` : ""}
        <p class="small">Connected: PCGS ${this._data.sources.pcgs ? "yes" : "no"}, Numista ${this._data.sources.numista ? `yes (${this._data.stats.numista_requests_left ?? "?"} requests left this month)` : "no"}, spot prices ${this._data.sources.metals ? "yes" : "no"}, package lookups ${this._data.sources.upc ? `on (${this._data.stats.upc_lookups_left ?? "?"} left today)` : "off"}. Change keys in Settings › Devices and services › Coin Catalog › Configure.</p>
      </div>`;
  }

  // ---------- events ----------

  _bind() {
    const page = this.shadowRoot.querySelector("#page");
    const $ = (sel) => page.querySelector(sel);
    const all = (sel) => page.querySelectorAll(sel);
    // Enter or Space on a focused row opens it, like a click.
    const keyOpen = (el, open) => el.addEventListener("keydown", (e) => {
      if (e.target === el && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); open(); }
    });
    $("#reload")?.addEventListener("click", () => location.reload());
    $("#menu")?.addEventListener("click", () => this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })));
    all(".tab").forEach((b) => b.addEventListener("click", () => {
      if (b.dataset.tab !== this._tab) { this._shown = LIST_PAGE; this._ioResult = null; }
      // The Fill gaps list is checked afresh each time the tab opens.
      if (b.dataset.tab === "gaps" && this._tab !== "gaps" && this._gaps && !this._gaps.running) this._gaps.list = null;
      this._tab = b.dataset.tab;
      this._render();
    }));
    page.querySelector(".more-cards")?.addEventListener("toggle", (e) => { this._moreCards = e.target.open; });
    $("#help-btn")?.addEventListener("click", () => this._openHelp(HELP_FOR_TAB[this._tab] || "start"));
    all(".body > p [data-help], .body .pad [data-help]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); this._openHelp(a.dataset.help); }));
    if (this._tab === "help") this._loadHelp();
    $("#refresh-all")?.addEventListener("click", () => this._refreshAll());
    const search = $("#search");
    search?.addEventListener("input", () => {
      // Waits for a pause in typing, then redraws only the rows.
      clearTimeout(this._searchTimer);
      this._searchTimer = setTimeout(() => {
        this._search = search.value;
        this._shown = LIST_PAGE;
        this._renderList();
      }, 150);
    });
    all("[data-filter]").forEach((sel) => sel.addEventListener("change", () => {
      this._filterState(this._tab)[sel.dataset.filter] = sel.value;
      this._shown = LIST_PAGE;
      this._renderList();
      const btn = $("#filters-btn");
      const count = this._filterCount(this._tab);
      if (btn) btn.textContent = `Filters${count ? ` (${count})` : ""}`;
    }));
    $("#filters-btn")?.addEventListener("click", () => {
      this._filtersOpen = !this._filtersOpen;
      $("#filters").hidden = !this._filtersOpen;
      $("#filters-btn").setAttribute("aria-expanded", String(this._filtersOpen));
    });
    const list = $("#list");
    if (list) {
      const openRow = (el) => el && this._openCoin(el.dataset.id);
      list.addEventListener("click", (e) => {
        const th = e.target.closest("th[data-sort]");
        if (th) {
          const k = th.dataset.sort;
          this._sort = { key: k, dir: this._sort.key === k ? -this._sort.dir : 1 };
          this._renderList();
          list.querySelector(`th[data-sort="${k}"] button`)?.focus();
          return;
        }
        if (e.target.closest("#more-rows")) { this._showMore(); return; }
        if (e.target.closest("#pdir")) { this._sort = { ...this._sort, dir: -this._sort.dir }; this._renderList(); list.querySelector("#pdir")?.focus(); return; }
        if (e.target.closest("a[data-help]")) { e.preventDefault(); this._openHelp(e.target.closest("a[data-help]").dataset.help); return; }
        openRow(e.target.closest("[data-id]"));
      });
      list.addEventListener("keydown", (e) => {
        const row = e.target.closest?.("[data-id]");
        if (row && e.target === row && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); openRow(row); }
      });
      list.addEventListener("change", (e) => {
        if (e.target.id === "psort") { this._sort = { key: e.target.value, dir: this._sort.key === e.target.value ? this._sort.dir : 1 }; this._renderList(); }
      });
    }
    $("#listinfo")?.addEventListener("click", (e) => {
      if (e.target.id === "clear-filters") {
        e.preventDefault();
        this._filters[this._tab] = this._tab === "wanted" ? {} : { status: "held" };
        this._search = "";
        this._shown = LIST_PAGE;
        this._render();
      } else if (e.target.id === "show-sold") {
        e.preventDefault();
        this._filterState(this._tab).status = "all";
        this._shown = LIST_PAGE;
        this._render();
      }
    });
    $("#add")?.addEventListener("click", () => this._openCoin(null, this._tab === "wanted" ? { status: "wanted" } : {}));
    $("#add-set")?.addEventListener("click", () => this._openSet(null));
    $("#add-year-set")?.addEventListener("click", () => this._openCoin(null, {
      item_type: "Uncirculated Mint Set", year: new Date().getFullYear(), title: `${new Date().getFullYear()} Uncirculated Mint Set`,
      issuer: "United States Mint", original_packaging: true, certificate_kept: true, purchase_place: "United States Mint",
      purchase_date: new Date().toISOString().slice(0, 10) }));
    $("#add-run")?.addEventListener("click", () => this._openRun());
    $("#scan-add")?.addEventListener("click", () => { this._openCoin(null, { slabbed: true }); this._startScan(); });
    $("#scan-pkg")?.addEventListener("click", () => {
      this._openCoin(null, this._tab === "mintsets" ? { item_type: "Other set", original_packaging: true, certificate_kept: true } : {});
      this._startPackageScan();
    });
    $("#add-sub")?.addEventListener("click", () => this._openSubmission(null));
    all("[data-sub]").forEach((el) => {
      el.addEventListener("click", () => this._openSubmission(el.dataset.sub));
      keyOpen(el, () => this._openSubmission(el.dataset.sub));
    });
    all("[data-range]").forEach((b) => b.addEventListener("click", () => { this._range = Number(b.dataset.range) || null; this._render(); }));
    $("#make-report")?.addEventListener("click", () => this._makeReport());
    if (this._tab === "reports") { this._loadHistory(); this._bindOwnValues(); }
    if (this._tab === "gaps") this._bindGaps();
    $("#rep_sold")?.addEventListener("change", (e) => {
      this._report.sold = e.target.checked;
      const box = $("#ownvals");
      if (box) box.innerHTML = this._ownValuesBox();
    });
    all(".set").forEach((el) => {
      el.addEventListener("click", () => this._admin && this._openSet(el.dataset.set));
      if (this._admin) keyOpen(el, () => this._openSet(el.dataset.set));
    });
    all("[data-export]").forEach((b) => b.addEventListener("click", () => this._export(b.dataset.export)));
    $("#import")?.addEventListener("change", (e) => this._import(e.target.files[0]));
    $("#backup-download")?.addEventListener("click", () => this._downloadBackup());
    $("#restore")?.addEventListener("change", (e) => this._restore(e.target.files[0]));
    $("#remove-pcgs")?.addEventListener("click", () => this._removePcgs());
    if (this._tab === "io" && this._ioResult) {
      const box = $(`#${this._ioResult.box}`);
      if (box) box.innerHTML = `<div class="info" role="status">${esc(this._ioResult.text)}</div>`;
    }
    this._renderList();
    this._watchPhotos();
  }

  async _photoUrl(id, slot, width = 0) {
    const key = `${id}/${slot}`;
    const cacheKey = width ? `${key}@${width}` : key;
    if (!this._photoUrls[cacheKey]) {
      // The cache-busting t= goes in before signing: Home Assistant signs the
      // whole query, so anything added afterwards makes the link fail (401).
      const query = new URLSearchParams(width ? { w: String(width), t: String(Date.now()) } : { t: String(Date.now()) });
      const path = `/api/${DOMAIN}/photo/${key}?${query}`;
      const res = await this._hass.callWS({ type: "auth/sign_path", path, expires: 3600 });
      this._photoUrls[cacheKey] = res.path;
    }
    return this._photoUrls[cacheKey];
  }

  _forgetPhoto(id, slot) {
    Object.keys(this._photoUrls).filter((k) => k === `${id}/${slot}` || k.startsWith(`${id}/${slot}@`)).forEach((k) => delete this._photoUrls[k]);
  }

  // Small photos in the lists load only when they scroll into view, so a big
  // collection doesn't ask Home Assistant for hundreds of photo links at once.
  _watchPhotos() {
    const imgs = this.shadowRoot.querySelectorAll("#page img[data-photo]:not([data-watched])");
    const load = async (img) => {
      const [id, slot] = img.dataset.photo.split("/");
      try { img.src = await this._photoUrl(id, slot, 200); } catch (e) { /* no photo */ }
    };
    if (!("IntersectionObserver" in window)) { imgs.forEach(load); return; }
    if (!this._photoObserver) {
      this._photoObserver = new IntersectionObserver((entries) => entries.forEach((e) => {
        if (!e.isIntersecting) return;
        this._photoObserver.unobserve(e.target);
        load(e.target);
      }), { rootMargin: "300px" });
    }
    imgs.forEach((img) => { img.dataset.watched = "1"; this._photoObserver.observe(img); });
  }

  async _refreshAll() {
    this._toast("Refreshing values…");
    try {
      const r = await this._ws("refresh_all");
      this._toast(`Refreshed ${r.refreshed} PCGS values${r.notes.length ? ". " + r.notes[0] : ""}`);
    } catch (err) { this._toast(err.message, true); }
    this._load();
  }

  async _removePcgs() {
    if (!confirm("Delete all PCGS values, CoinFacts links and PCGS-filled details from the catalog? This can't be undone, except from a backup. Exports and backups you saved before keep their PCGS data, so delete those yourself.")) return;
    try {
      const r = await this._ws("remove_pcgs_data");
      this._toast(`Removed PCGS data from ${r.coins} item${r.coins === 1 ? "" : "s"}`);
    } catch (err) { this._toast(err.message, true); }
    this._load();
  }

  async _export(kind) {
    let csv;
    try {
      ({ csv } = await this._ws("export_csv", { kind }));
    } catch (err) {
      this._toast(`The export didn't work: ${err.message || err}`, true);
      return;
    }
    const blob = new Blob([csv], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `coins-${kind}-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async _import(file) {
    if (!file) return;
    let r;
    try {
      r = await this._ws("import_csv", { csv: await file.text() });
    } catch (err) {
      this._toast(`The import didn't work: ${err.message || err}`, true);
      return;
    }
    const n = (k, one, many) => `${r[k]} ${r[k] === 1 ? one : many}`;
    const parts = [`added ${n("added", "item", "items")}`, `updated ${n("updated", "item", "items")}`];
    if (r.skipped) parts.push(`skipped ${n("skipped", "row", "rows")} with no title, year or denomination`);
    const text = `Import finished: ${parts.join(", ")}.`;
    this._ioResult = { box: "import-result", text };
    this._toast(text);
    await this._load();
  }

  async _downloadBackup() {
    try {
      const res = await this._hass.callWS({ type: "auth/sign_path", path: `/api/${DOMAIN}/backup`, expires: 300 });
      const a = document.createElement("a");
      a.href = res.path;
      a.download = `coin-catalog-backup-${new Date().toISOString().slice(0, 10)}.zip`;
      a.rel = "noopener";
      document.body.appendChild(a);
      a.click();
      a.remove();
      this._toast("Making the backup. Your browser saves it as a zip file when it's ready");
    } catch (err) {
      this._toast(`The backup couldn't start: ${err.message || err}`, true);
    }
  }

  async _restore(file) {
    if (!file) return;
    const input = this.shadowRoot.querySelector("#restore");
    const replace = this.shadowRoot.querySelector('input[name="restore-mode"]:checked')?.value === "replace";
    const ask = replace
      ? `Restore ${file.name}? Items that are in both the catalog and the backup will be changed back to the backup's copy. Items only in the catalog stay.`
      : `Restore ${file.name}? Items, photos, goals and grading submissions missing from the catalog will be added. Items you have now stay as they are.`;
    if (!confirm(ask)) { input.value = ""; return; }
    const box = this.shadowRoot.querySelector("#restore-result");
    if (box) box.innerHTML = `<div class="info">Restoring… A backup with many photos can take a minute.</div>`;
    const body = new FormData();
    body.append("file", file);
    let resp;
    try {
      resp = await this._authFetch(`/api/${DOMAIN}/restore${replace ? "?replace=1" : ""}`, { method: "POST", body });
    } catch (err) {
      if (box) box.innerHTML = `<div class="error">The backup couldn't be sent: ${esc(err.message || err)}. Check the connection and try again.</div>`;
      input.value = "";
      return;
    }
    if (!resp.ok) {
      const why = { 401: "Home Assistant asked you to sign in again. Reload the page and try once more", 403: "Only a Home Assistant administrator can restore a backup", 413: "That file is too large to restore" }[resp.status];
      const text = why || (await resp.text().catch(() => "")) || `Restore failed (${resp.status})`;
      if (box) box.innerHTML = `<div class="error">${esc(text)}</div>`;
      input.value = "";
      return;
    }
    const c = await resp.json();
    const n = (k, one, many) => `${c[k]} ${c[k] === 1 ? one : many}`;
    const parts = [`added ${n("added", "item", "items")}`];
    if (replace) parts.push(`replaced ${n("replaced", "item", "items")}`);
    else if (c.kept) parts.push(`kept ${n("kept", "item", "items")} you already had`);
    parts.push(`${n("photos", "photo", "photos")}`, `${n("goals", "goal", "goals")}`, `${n("submissions", "grading submission", "grading submissions")}`);
    const text = `Restore finished: ${parts.join(", ")}.${c.skipped ? ` ${n("skipped", "entry", "entries")} in the file couldn't be read and were left out.` : ""}`;
    this._ioResult = { box: "restore-result", text };
    this._toast(text);
    this._photoUrls = {};
    await this._load();
  }

  // ---------- help ----------

  // Opens the Help tab at one topic.
  _openHelp(id) {
    this._helpJump = id || null;
    if (id) this._helpOpenIds.add(id);
    this._helpQuery = "";
    if (this._tab !== "help") { this._tab = "help"; this._render(); return; }
    const search = this.shadowRoot.querySelector("#help-search");
    if (search) search.value = "";
    this._filterHelp();
    this._helpJump = null;
    if (id) this._showHelpTopic(id);
  }

  _helpBody() {
    return `
      <div class="help">
        <h2>Help</h2>
        <p class="muted">How to set up Coin Catalog and use each part of it. Pick a topic, or search.</p>
        ${this._hass && !this._admin ? `<p class="info">You're signed in without administrator rights, so you can look through the catalog, export it and open reports, but not change it.</p>` : ""}
        <input id="help-search" type="search" placeholder="Search help" value="${esc(this._helpQuery)}" aria-label="Search help">
        <div id="help-body"><p class="muted">Loading help…</p></div>
        <p class="muted small">Coin Catalog ${esc(this._data?.version || PANEL_VERSION || "")}</p>
      </div>`;
  }

  async _loadHelp() {
    const box = this.shadowRoot.querySelector("#help-body");
    if (!box) return;
    try {
      if (!this._helpMod) this._helpMod = await import(new URL("help.js" + new URL(import.meta.url).search, import.meta.url).href);
    } catch (err) {
      box.innerHTML = `<div class="error">Could not load the help: ${esc(err.message || err)}. Reload the page and try again.</div>`;
      return;
    }
    if (this.shadowRoot.querySelector("#help-body") !== box) return;
    const topics = this._helpMod.helpSections({ year: new Date().getFullYear() });
    // A brand-new catalog opens on setup.
    if (!this._helpOpenIds.size && !this._helpJump && !(this._data?.coins || []).length) this._helpOpenIds.add("start");
    box.innerHTML = `
      <nav class="help-toc" aria-label="Help topics">${topics.map((s) => `<button type="button" data-topic="${s.id}">${esc(s.title)}</button>`).join("")}</nav>
      <p class="muted small" id="help-none" hidden>No topic mentions that. Try another word.</p>
      ${topics.map((s) => `<details class="topic" id="help-${s.id}" data-topic-id="${s.id}" ${this._helpOpenIds.has(s.id) ? "open" : ""}>
        <summary>${esc(s.title)}</summary><div class="topic-body">${s.body}</div></details>`).join("")}`;
    const root = this.shadowRoot;
    root.querySelectorAll("details.topic").forEach((d) => d.addEventListener("toggle", () => {
      if (this._helpQuery.trim()) return;  // a search opens topics for the moment only
      if (d.open) this._helpOpenIds.add(d.dataset.topicId); else this._helpOpenIds.delete(d.dataset.topicId);
    }));
    root.querySelectorAll(".help-toc [data-topic]").forEach((b) => b.addEventListener("click", () => this._showHelpTopic(b.dataset.topic)));
    box.addEventListener("click", (e) => {
      const a = e.target.closest("a[data-help]");
      if (!a) return;
      e.preventDefault();
      this._showHelpTopic(a.dataset.help);
    });
    const search = root.querySelector("#help-search");
    if (search) {
      search.value = this._helpQuery;
      search.oninput = () => { this._helpQuery = search.value; this._filterHelp(); };
    }
    this._filterHelp();
    if (this._helpJump) {
      const id = this._helpJump;
      this._helpJump = null;
      this._showHelpTopic(id);
    }
  }

  // Opens one topic and scrolls to it.
  _showHelpTopic(id) {
    const d = this.shadowRoot.querySelector(`#help-${String(id).replace(/[^a-z0-9_-]/gi, "")}`);
    if (!d) return;
    d.hidden = false;
    d.open = true;
    this._helpOpenIds.add(id);
    d.scrollIntoView?.({ behavior: "smooth", block: "start" });
  }

  // Shows only the topics that mention every word typed in the help search.
  _filterHelp() {
    const words = this._helpQuery.toLowerCase().split(/\s+/).filter(Boolean);
    const topics = this.shadowRoot.querySelectorAll("details.topic");
    let shown = 0;
    topics.forEach((d) => {
      const text = d.textContent.toLowerCase();
      const hit = words.every((w) => text.includes(w));
      d.hidden = !hit;
      if (hit) shown += 1;
      if (words.length) d.open = hit; else d.open = this._helpOpenIds.has(d.dataset.topicId);
      const chip = this.shadowRoot.querySelector(`.help-toc [data-topic="${d.dataset.topicId}"]`);
      if (chip) chip.hidden = !hit;
    });
    const none = this.shadowRoot.querySelector("#help-none");
    if (none) none.hidden = shown > 0 || !topics.length;
  }

  // ---------- coin dialog ----------

  _field(f, coin) {
    const v = coin[f.key] ?? f.default ?? "";
    const ro = f.readonly || !this._admin ? "disabled" : "";
    const id = `f_${f.key}`;
    let input;
    switch (f.type) {
      case "textarea":
        input = `<textarea id="${id}" data-key="${f.key}" rows="3" ${ro}>${esc(v)}</textarea>`; break;
      case "bool":
        input = `<input id="${id}" data-key="${f.key}" type="checkbox" ${v ? "checked" : ""} ${ro}>`; break;
      case "multi": {
        const have = new Set(Array.isArray(v) ? v : String(v || "").split(";").map((x) => x.trim()).filter(Boolean));
        input = `<div class="multi" data-key="${f.key}" data-multi="1">${f.options.map((o) =>
          `<label class="chip"><input type="checkbox" value="${esc(o)}" ${have.has(o) ? "checked" : ""} ${ro}>${esc(o)}</label>`).join("")}</div>`;
        break;
      }
      case "select":
        input = `<select id="${id}" data-key="${f.key}" ${ro}><option value=""></option>${f.options.map((o) => `<option ${o === v ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`; break;
      case "status":
        input = `<select id="${id}" data-key="${f.key}" ${ro}>${this._schema.statuses.map((o) => `<option value="${o.value}" ${o.value === v ? "selected" : ""}>${o.label}</option>`).join("")}</select>`; break;
      case "grade":
        input = `<select id="${id}" data-key="${f.key}" ${ro}><option value=""></option>${this._schema.grades.map((o) => `<option value="${o.value}" ${o.value === Number(v) ? "selected" : ""}>${o.label}</option>`).join("")}</select>`; break;
      case "set":
        input = `<select id="${id}" data-key="${f.key}" ${ro}><option value=""></option>${this._data.sets.map((s) => `<option value="${esc(s.id)}" ${s.id === v ? "selected" : ""}>${esc(s.name)}</option>`).join("")}</select>`; break;
      case "link":
        input = `<a id="${id}" data-key="${f.key}" data-link="1" target="_blank" rel="noopener noreferrer" ${PCGS_PAGE.test(v) ? `href="${esc(v)}">Open on pcgs.com` : `>Not looked up yet`}</a>`; break;
      case "date":
        input = `<input id="${id}" data-key="${f.key}" type="date" value="${esc(v)}" ${ro}>`; break;
      case "int": case "number": case "money":
        input = `<input id="${id}" data-key="${f.key}" type="number" step="${f.type === "int" ? 1 : "any"}" value="${esc(v)}" ${ro}>`; break;
      default: {
        const list = f.suggestions ? `<datalist id="dl_${f.key}">${f.suggestions.map((o) => `<option value="${esc(o)}">`).join("")}</datalist>` : "";
        input = `<input id="${id}" data-key="${f.key}" type="text" value="${esc(v)}" ${f.suggestions ? `list="dl_${f.key}"` : ""} ${ro}>${list}`;
      }
    }
    return `<label class="${f.wide ? "wide" : ""} ${f.type === "bool" ? "check" : ""}"><span>${esc(f.label)}${f.required ? " *" : ""}</span>${input}</label>`;
  }

  // Mint sets use the same six photo boxes as coins, named for what a set has.
  _photoLabel(slot, isSet) {
    const forSets = { obverse: "Front of package", reverse: "Back of package", edge: "Certificate", holder_front: "Coins, front", holder_back: "Coins, back", extra: "Extra" };
    return (isSet && forSets[slot]) || slot.replace("_", " ");
  }

  _photosSection(id, coin) {
    const isSet = this._isSet(coin);
    if (!id) return `<p class="muted small" id="photos-later">${isSet ? "Save the set first, then add its photos here." : "Save the coin first to add photos."}</p>`;
    const have = coin.photos || [];
    return `<details open id="photos"><summary>Photos</summary><div class="photos">${this._schema.photo_slots.map((slot) => {
      const label = this._photoLabel(slot, isSet);
      return `
          <div class="photo" ${this._admin ? `data-drop="${slot}" title="Drop a photo here, or use Choose File"` : ""}><div class="muted small" data-photolabel="${slot}">${esc(label)}</div>
            ${have.includes(slot) ? `<img data-photo="${esc(id)}/${slot}" alt="${esc(label)}">` : `<div class="empty">${this._admin ? "No photo<br>Drop one here" : "No photo"}</div>`}
            ${this._admin ? `<input type="file" accept="image/jpeg,image/png,image/webp" data-slot="${slot}">
              ${have.includes(slot) ? `<button type="button" data-delphoto="${slot}">Remove</button>` : ""}` : ""}
          </div>`;
    }).join("")}</div></details>`;
  }

  _openCoin(id, preset = {}) {
    const coin = id ? { ...this._data.coins.find((c) => c.id === id) } : { ...preset };
    const isSet = this._isSet(coin);
    const photos = this._photosSection(id, coin);
    this._editing = { id, coin };
    this._pkgPhoto = null;
    this._pcgsFilled = {};
    this._pcgsExtra = {};
    const groups = this._schema.groups;
    const open = new Set(["identity", "catalog", "condition", "holding", "value"]);
    const sources = this._data.sources;
    const dlg = this.shadowRoot.querySelector("#dlg");
    dlg.innerHTML = `
      <form method="dialog" id="coin-form">
        <div class="row"><h2>${id ? esc(coin.title) : isSet ? "New mint set" : "New coin"}</h2><span class="spacer"></span><button type="button" class="icon" id="x" aria-label="Close" title="Close">${icon("mdi:close", "✕")}</button></div>
        ${id && coin.value_total !== null ? `<div class="valueline">Value ${money(coin.value_total)} <span class="src">${esc(srcLabel(coin.value_from))}</span>
          ${this._otherValues(coin)}${coin.melt_total ? ` · melt ${money(coin.melt_total)}` : ""}${coin.gain !== null ? ` · gain ${money(coin.gain)}` : ""}
          ${coin.melt_total && this._metalsCredit() ? `<div class="small">Spot prices: ${this._metalsCredit()}</div>` : ""}</div>` : ""}
        ${this._admin ? `<div class="tools">
          <details class="menu" id="lookup-menu">
            <summary class="button">${icon("mdi:magnify", "")} Look up</summary>
            <div class="menu-list" role="menu">
              <button type="button" role="menuitem" id="scan">Scan holder label<small>Photo of a PCGS or NGC label</small></button>
              <button type="button" role="menuitem" id="pkg-scan">Scan package barcode<small>Photo of the barcode on the box or card</small></button>
              ${sources.pcgs ? `<button type="button" role="menuitem" id="pcgs-cert">Fill from PCGS cert<small>Uses the cert number above</small></button>` : ""}
              ${sources.pcgs && id ? `<button type="button" role="menuitem" id="pcgs-refresh">Refresh PCGS value<small>Uses one of today's PCGS lookups</small></button>` : ""}
              ${sources.numista ? `<button type="button" role="menuitem" id="numista-find">Find on Numista</button><button type="button" role="menuitem" id="numista-show">Numista details</button>` : ""}
              <button type="button" role="menuitem" id="metal">Fill metal content<small>Standard US silver and gold coins</small></button>
              ${this._aiMenu(id, coin)}
            </div>
          </details>
          <input type="file" id="scanfile" accept="image/*" capture="environment" hidden>
          <input type="file" id="pkgfile" accept="image/*" capture="environment" hidden>
          <input type="file" id="aifile" accept="image/jpeg,image/png,image/webp" multiple hidden>
        </div>` : ""}
        <div id="lookup"></div>
        <div id="ngc-line">${this._ngcLine(coin)}</div>
        ${id ? this._gradingLine(id) : ""}
        ${groups.map(([g, label]) => {
          const fields = this._schema.fields.filter((f) => f.group === g);
          const hide = g === "mintset" && !this._isSet(coin) ? "hidden" : "";
          return `<details data-group="${g}" ${hide} ${open.has(g) || g === "mintset" ? "open" : ""}><summary>${label}</summary><div class="grid">${fields.map((f) => this._field(f, coin)).join("")}</div></details>`
            + (g === "mintset" && isSet ? photos : "");
        }).join("")}
        ${isSet ? "" : photos}
        <div id="pcgs-credit">${(coin.pcgs_value !== undefined && coin.pcgs_value !== null) || coin.pcgs_link ? this._pcgsCredit() : ""}</div>
        <div class="row gap actions savebar">
          ${id && this._admin ? `<button type="button" id="del" class="danger">Delete</button><button type="button" id="copy-next" title="Adds a new item for the following year">Copy for next year</button>` : ""}
          <span class="spacer"></span>
          <button type="button" id="cancel">Close</button>
          ${this._admin ? `<button type="submit" class="primary" id="save">Save</button>` : ""}
        </div>
      </form>`;
    if (!dlg.open) dlg.showModal();
    dlg.scrollTop = 0;
    const $ = (s) => dlg.querySelector(s);
    $("#x").onclick = $("#cancel").onclick = () => this._closeDlg();
    // The Look up menu closes after a choice, or a click elsewhere in the window.
    const menu = $("#lookup-menu");
    if (menu) {
      menu.querySelector(".menu-list").addEventListener("click", (e) => { if (e.target.closest("button")) menu.open = false; });
      menu.addEventListener("keydown", (e) => { if (e.key === "Escape" && menu.open) { e.preventDefault(); e.stopPropagation(); menu.open = false; menu.querySelector("summary").focus(); } });
    }
    $("#coin-form").onsubmit = (e) => { e.preventDefault(); this._saveCoin(); };
    $("#del")?.addEventListener("click", () => this._deleteCoin(id));
    $("#copy-next")?.addEventListener("click", () => this._copyNext(id));
    $('[data-key="item_type"]')?.addEventListener("change", (e) => {
      const isSet = e.target.value && e.target.value !== "Coin";
      dlg.querySelector('details[data-group="mintset"]').hidden = !isSet;
      dlg.querySelectorAll("[data-photolabel]").forEach((el) => { el.textContent = this._photoLabel(el.dataset.photolabel, isSet); });
      const later = dlg.querySelector("#photos-later");
      if (later) later.textContent = isSet ? "Save the set first, then add its photos here." : "Save the coin first to add photos.";
      const year = $('[data-key="year"]').value;
      const title = $('[data-key="title"]');
      if (isSet && year && (!title.value || /^\d{4} .*Set$/.test(title.value))) title.value = `${year} ${e.target.value}`;
    });
    $("#pcgs-cert")?.addEventListener("click", () => this._pcgsCert());
    ["grading_service", "cert_number", "barcode", "grade"].forEach((k) => {
      const el = $(`[data-key="${k}"]`);
      el?.addEventListener("change", () => this._refreshNgc());
      el?.addEventListener("input", () => this._refreshNgc());
    });
    $("#ngc-line").addEventListener("click", (e) => { if (e.target.id === "ngc-check") this._openNgc(); });
    $("#scan")?.addEventListener("click", () => this._startScan());
    $("#scanfile")?.addEventListener("change", (e) => this._scanPhoto(e.target.files[0]));
    $("#pkg-scan")?.addEventListener("click", () => this._startPackageScan());
    $("#pkgfile")?.addEventListener("change", (e) => this._scanPackagePhoto(e.target.files[0]));
    // A barcode typed into a new item is looked up too.
    if (!id && this._admin) $('[data-key="package_barcode"]')?.addEventListener("change", (e) => {
      if (e.target.value.trim()) this._packageLookup(e.target.value.trim(), false);
    });
    $("#pcgs-refresh")?.addEventListener("click", () => this._pcgsRefresh(id));
    $("#numista-find")?.addEventListener("click", () => this._numistaFind());
    $("#numista-show")?.addEventListener("click", () => this._numistaShow());
    $("#metal")?.addEventListener("click", () => this._fillMetal());
    $("#ai-photo")?.addEventListener("click", () => $("#aifile").click());
    $("#aifile")?.addEventListener("change", (e) => { const files = [...e.target.files]; e.target.value = ""; this._aiReadNew(files); });
    $("#ai-saved")?.addEventListener("click", () => this._aiReadSaved(id));
    $("#ai-gaps")?.addEventListener("click", () => this._aiSuggestHere(id));
    $("#ai-setup")?.addEventListener("click", () => { if (this._okToLeave()) { this._dlg().close(); this._openHelp("ai"); } });
    this._bindPhotos(dlg, id);
    // Changes not in the fields: a PCGS lookup or package picture waiting for Save.
    this._markClean(() => this._readForm(), () => Object.keys(this._pcgsExtra || {}).length > 0 || !!this._pkgPhoto?.use);
  }

  // The Photos section's buttons, drop boxes and pictures. Run again after the
  // section is redrawn.
  _bindPhotos(dlg, id) {
    dlg.querySelectorAll("input[data-slot]").forEach((inp) => inp.addEventListener("change", () => this._uploadPhoto(id, inp.dataset.slot, inp.files[0])));
    this._bindPhotoDrop(dlg, id);
    dlg.querySelectorAll("[data-delphoto]").forEach((b) => b.addEventListener("click", () => this._deletePhoto(id, b.dataset.delphoto)));
    dlg.querySelectorAll("img[data-photo]").forEach(async (img) => {
      const [cid, slot] = img.dataset.photo.split("/");
      img.title = "Click to enlarge";
      img.addEventListener("click", () => this._zoomPhoto(cid, slot));
      try { img.src = await this._photoUrl(cid, slot); } catch (err) { img.alt = "Could not load the photo"; }
    });
  }

  // Redraws only the Photos section after a photo was added or removed, so
  // the rest of the window keeps what was typed and any lookup not yet saved.
  async _refreshPhotos(id) {
    this._data = await this._ws("list");
    this._render();
    const fresh = this._data.coins.find((c) => c.id === id);
    const dlg = this._dlg();
    const box = dlg.querySelector("#photos");
    if (!fresh || !box || !dlg.open || this._editing?.id !== id) return;
    this._editing.coin.photos = fresh.photos || [];
    const itemType = dlg.querySelector('[data-key="item_type"]')?.value || this._editing.coin.item_type;
    box.outerHTML = this._photosSection(id, { ...this._editing.coin, item_type: itemType });
    this._bindPhotos(dlg, id);
  }

  // ---------- enlarged photo ----------

  // The coin's photos in slot order, for the arrows in the enlarged view.
  _zoomSlots(id) {
    const coin = (this._data?.coins || []).find((c) => c.id === id) || this._editing?.coin || {};
    const have = coin.photos || [];
    return (this._schema?.photo_slots || []).filter((s) => have.includes(s));
  }

  async _zoomPhoto(id, slot) {
    const zoom = this.shadowRoot.querySelector("#zoom");
    if (!zoom) return;
    const slots = this._zoomSlots(id);
    const at = Math.max(0, slots.indexOf(slot));
    const item = (this._data?.coins || []).find((c) => c.id === id) || this._editing?.coin || {};
    const label = (s) => this._photoLabel(s, this._isSet(item));
    const many = slots.length > 1;
    zoom.innerHTML = `
      <div class="zoom-bar">
        <strong>${esc(label(slot))}</strong>
        <span class="muted small">${many ? `${at + 1} of ${slots.length} · ` : ""}Click the photo to see it full size</span>
        <span class="spacer"></span>
        ${many ? `<button type="button" class="icon" id="zoom-prev" aria-label="Previous photo" title="Previous photo">${icon("mdi:chevron-left", "‹")}</button><button type="button" class="icon" id="zoom-next" aria-label="Next photo" title="Next photo">${icon("mdi:chevron-right", "›")}</button>` : ""}
        <button type="button" class="icon" id="zoom-x" aria-label="Close" title="Close">${icon("mdi:close", "✕")}</button>
      </div>
      <div class="zoom-body"><img id="zoom-img" alt="${esc(label(slot))}"></div>`;
    const step = (d) => this._zoomPhoto(id, slots[(at + d + slots.length) % slots.length]);
    zoom.querySelector("#zoom-x").onclick = () => zoom.close();
    zoom.querySelector("#zoom-prev")?.addEventListener("click", () => step(-1));
    zoom.querySelector("#zoom-next")?.addEventListener("click", () => step(1));
    const img = zoom.querySelector("#zoom-img");
    img.addEventListener("click", () => zoom.classList.toggle("actual"));
    zoom.onkeydown = (e) => {
      if (!many) return;
      if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
      if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
    };
    // A click on the dark area around the photo closes it.
    zoom.onclick = (e) => { if (e.target === zoom) zoom.close(); };
    zoom.classList.remove("actual");
    if (!zoom.open) zoom.showModal();
    try { img.src = await this._photoUrl(id, slot); } catch (err) { img.alt = "Could not load the photo"; }
  }

  _readForm() {
    const dlg = this.shadowRoot.querySelector("#dlg");
    const coin = {};
    dlg.querySelectorAll("[data-key]").forEach((el) => {
      if (el.dataset.multi) {
        if (!el.querySelector("input:disabled")) coin[el.dataset.key] = [...el.querySelectorAll("input:checked")].map((i) => i.value);
        return;
      }
      if (el.disabled || el.dataset.link) return;
      coin[el.dataset.key] = el.type === "checkbox" ? el.checked : el.value;
    });
    return coin;
  }

  _setField(key, value) {
    const el = this.shadowRoot.querySelector(`#dlg [data-key="${key}"]`);
    if (!el || value === null || value === undefined) return;
    if (el.dataset.link) {
      if (PCGS_PAGE.test(String(value))) { el.href = String(value); el.textContent = "Open on pcgs.com"; }
      return;
    }
    if (el.dataset.multi) {
      const want = new Set(Array.isArray(value) ? value : [value]);
      el.querySelectorAll("input").forEach((i) => { i.checked = want.has(i.value); });
    } else if (el.type === "checkbox") el.checked = !!value; else el.value = value;
    el.classList.add("filled");
  }

  // ---------- NGC cert check ----------

  _ngcCoin() {
    return { ...(this._editing?.coin || {}), ...this._readForm() };
  }

  // The page Verify on NGC opens: the link from the holder's QR code if one was
  // scanned, else NGC's page for the cert number and grade, else NGC's lookup page.
  _ngcUrl(coin) {
    const raw = String(coin.barcode || "").trim().replace(/^http:\/\//i, "https://");
    if (NGC_PAGE.test(raw)) return raw;
    return ngcVerifyUrl(coin.cert_number, coin.grade);
  }

  _ngcLine(coin) {
    if (String(coin.grading_service || "") !== "NGC") return "";
    const typed = String(coin.cert_number || "").trim();
    if (!typed) return `<div class="ngc muted small">Type the cert number from the NGC label to verify it on NGC.</div>`;
    const cert = ngcCert(typed);
    const grade = (this._schema.grades || []).find((g) => g.value === Number(coin.grade));
    let hint;
    if (!cert) hint = `"${esc(typed)}" doesn't look like an NGC cert number (like 1234567-001). NGC's lookup page will open so you can type it there.`;
    else if (this._ngcUrl(coin)) hint = `Opens NGC's own page for cert ${esc(cert)}. Check the coin and grade there, then fill in the details here.`;
    else hint = `Pick the grade from the label too: NGC's page needs cert ${esc(cert)} and the grade. Without it, NGC's lookup page opens for you to type both.`;
    return `<div class="ngc"><button type="button" id="ngc-check" title="Opens NGC's own cert check in a new tab">Verify on NGC</button> <span class="muted small">${hint}</span></div>`;
  }

  _refreshNgc() {
    const box = this.shadowRoot.querySelector("#dlg #ngc-line");
    if (box) box.innerHTML = this._ngcLine(this._ngcCoin());
  }

  _openNgc() {
    window.open(this._ngcUrl(this._ngcCoin()) || NGC_LOOKUP, "_blank", "noopener,noreferrer");
  }

  _lookupBox(html) { this.shadowRoot.querySelector("#lookup").innerHTML = html; }

  async _saveCoin() {
    const coin = this._readForm();
    const fromPcgs = new Set(this._editing.coin.pcgs_fields || []);
    Object.entries(this._pcgsFilled).forEach(([k, v]) => { if (String(coin[k] ?? "") === v) fromPcgs.add(k); else fromPcgs.delete(k); });
    coin.pcgs_fields = [...fromPcgs];
    if (Object.keys(this._pcgsExtra || {}).length) coin.pcgs = this._pcgsExtra;
    if (!coin.title) { this._toast("Give the item a title, then save.", true); return; }
    try {
      const isNew = !this._editing.id;
      const res = await this._ws("save_coin", { coin, coin_id: this._editing.id });
      this.shadowRoot.querySelector("#dlg").close();
      const pkg = this._pkgPhoto;
      this._pkgPhoto = null;
      if (isNew && pkg?.use && res?.coin_id) {
        try {
          await this._ws("use_package_photo", { coin_id: res.coin_id, barcode: pkg.barcode, index: pkg.index, slot: this._isSet(coin) ? "obverse" : "extra" });
        } catch (err) {
          this._toast(`Saved, but the package picture couldn't be added: ${err.message}`);
          this._load();
          return;
        }
      }
      if (isNew && this._isSet(coin) && res?.coin_id) {
        await this._load();
        if (this._data?.coins.some((c) => c.id === res.coin_id)) {
          this._openCoin(res.coin_id);
          this._toast("Saved. You can add photos of the set now");
          return;
        }
      }
      this._toast("Saved");
      this._load();
    } catch (err) { this._toast(err.message, true); }
  }

  async _deleteCoin(id) {
    const item = this._data.coins.find((c) => c.id === id);
    if (!confirm(item && this._isSet(item) ? "Delete this mint set and its photos?" : "Delete this coin and its photos?")) return;
    try {
      await this._ws("delete_coin", { coin_id: id });
    } catch (err) {
      this._toast(`It wasn't deleted: ${err.message || err}`, true);
      return;
    }
    this._dlg().close();
    this._toast("Deleted");
    this._load();
  }

  async _uploadPhoto(id, slot, file) {
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    const clearInput = () => {
      const input = this.shadowRoot.querySelector(`#dlg input[data-slot="${slot}"]`);
      if (input) input.value = "";  // so picking the same file again tries again
    };
    let resp;
    try {
      resp = await this._authFetch(`/api/${DOMAIN}/photo/${id}/${slot}`, { method: "POST", body });
    } catch (err) {
      this._toast(`The photo couldn't be sent: ${err.message || err}. Check the connection and try again.`, true);
      clearInput();
      return;
    }
    if (!resp.ok) {
      const why = { 401: "Home Assistant asked you to sign in again. Reload the page and try once more", 403: "Only a Home Assistant administrator can add photos", 413: "That photo is over 8 MB. Pick a smaller copy", 415: "Use a JPEG, PNG or WebP photo" }[resp.status];
      this._toast(why || `Upload failed (${resp.status})`, true);
      clearInput();
      return;
    }
    this._forgetPhoto(id, slot);
    try {
      await this._refreshPhotos(id);
    } catch (err) {
      this._toast(`The photo was saved, but the window couldn't show it: ${err.message || err}. Close and open the item again to see it.`, true);
    }
  }

  // Drag a photo from the computer onto a photo box to upload it.
  _bindPhotoDrop(dlg, id) {
    if (!id || !this._admin) return;
    const hasFiles = (e) => Array.from(e.dataTransfer?.types || []).includes("Files");
    // A photo dropped beside the boxes would make the browser open it in place
    // of the page, so the window ignores drops outside a box.
    if (!dlg._dropGuard) {
      dlg._dropGuard = true;
      ["dragover", "drop"].forEach((t) => dlg.addEventListener(t, (e) => { if (hasFiles(e)) e.preventDefault(); }));
    }
    dlg.querySelectorAll("[data-drop]").forEach((box) => {
      box.addEventListener("dragover", (e) => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
        box.classList.add("dropping");
      });
      box.addEventListener("dragleave", (e) => { if (!box.contains(e.relatedTarget)) box.classList.remove("dropping"); });
      box.addEventListener("drop", (e) => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        e.stopPropagation();
        box.classList.remove("dropping");
        const file = e.dataTransfer.files[0];
        if (!file) return;
        if (file.type && !["image/jpeg", "image/png", "image/webp"].includes(file.type)) { this._toast("Use a JPEG, PNG or WebP photo", true); return; }
        this._uploadPhoto(id, box.dataset.drop, file);
      });
    });
  }

  // Sends a request with Home Assistant's sign-in. The access token lasts 30
  // minutes; the websocket keeps working after that, but a plain fetch with the
  // old token gets 401. Home Assistant's own fetchWithAuth renews it first.
  async _authFetch(path, init = {}) {
    if (typeof this._hass.fetchWithAuth === "function") {
      const resp = await this._hass.fetchWithAuth(path, init);
      if (resp.status !== 401 || !this._hass.auth?.refreshAccessToken) return resp;
      await this._hass.auth.refreshAccessToken();
      return this._hass.fetchWithAuth(path, init);
    }
    const auth = this._hass.auth;
    if (auth?.expired && auth.refreshAccessToken) await auth.refreshAccessToken();
    const send = () => fetch(path, { ...init, headers: { ...(init.headers || {}), Authorization: `Bearer ${auth.data.access_token}` } });
    let resp = await send();
    if (resp.status === 401 && auth?.refreshAccessToken) { await auth.refreshAccessToken(); resp = await send(); }
    return resp;
  }

  async _deletePhoto(id, slot) {
    try {
      await this._ws("delete_photo", { coin_id: id, slot });
    } catch (err) {
      this._toast(`The photo wasn't removed: ${err.message || err}`, true);
      return;
    }
    this._forgetPhoto(id, slot);
    try {
      await this._refreshPhotos(id);
    } catch (err) {
      this._toast(`The photo was removed, but the window couldn't update: ${err.message || err}. Close and open the item again.`, true);
    }
  }

  async _pcgsCert() {
    const cert = (this._readForm().cert_number || "").trim();
    if (!cert) { this._lookupBox(`<div class="error">Type the cert number from the holder label in "Cert number" first.</div>`); return; }
    this._lookupBox(`<div class="muted">Asking PCGS…</div>`);
    try {
      const r = await this._ws("pcgs_cert", { cert });
      this._fillFromPcgs(r);
      this._lookupBox(`<div class="info">Filled ${Object.keys(r).length} fields from PCGS. Check them, then save.</div>`);
    } catch (err) { this._lookupBox(`<div class="error">${esc(err.message)}</div>`); }
  }

  _fillFromPcgs(r) {
    Object.entries(r).forEach(([k, v]) => {
      if (k === "looked_up_by") return;
      if (PCGS_VALUE_KEYS.includes(k)) this._pcgsExtra[k] = v;
      this._setField(k, v);
      if (PCGS_DETAIL_FIELDS.includes(k)) this._pcgsFilled[k] = String(v);
    });
    this._showPcgsCredit();
  }

  _showPcgsCredit() {
    const box = this.shadowRoot.querySelector("#dlg #pcgs-credit");
    if (box) box.innerHTML = this._pcgsCredit();
  }

  async _pcgsRefresh(id) {
    const form = this._readForm();
    const coin = this._data.coins.find((c) => c.id === id);
    if (String(form.pcgs_number || "") !== String(coin.pcgs_number || "") || String(form.grade || "") !== String(coin.grade || "")) {
      this._lookupBox(`<div class="error">Save the new PCGS number or grade first.</div>`); return;
    }
    this._lookupBox(`<div class="muted">Asking PCGS…</div>`);
    try {
      const r = await this._ws("refresh_coin", { coin_id: id });
      this._setField("pcgs_value", r.pcgs_value);
      this._setField("pcgs_value_date", r.pcgs_value_date);
      this._showPcgsCredit();
      const rb = this._readForm().redbook_value ?? coin.redbook_value;
      this._lookupBox(`<div class="info">PCGS price guide: ${money(r.pcgs_value)} each.${rb !== undefined && rb !== null && rb !== "" ? ` Your Red Book value: ${money(rb)} each.` : ""}</div>`);
      this._load();
    } catch (err) { this._lookupBox(`<div class="error">${esc(err.message)}</div>`); }
  }

  async _numistaFind() {
    const f = this._readForm();
    const guess = [f.series, f.denomination].filter(Boolean).join(" ") || f.title || "";
    this._lookupBox(`<div class="info row gap"><input id="nq" type="search" placeholder="Search Numista, e.g. Morgan dollar" value="${esc(guess)}"><button type="button" id="ngo">Search</button></div>`);
    const run = () => { const q = this.shadowRoot.querySelector("#nq").value.trim(); if (q.length > 1) this._numistaSearch(q); };
    this.shadowRoot.querySelector("#ngo").addEventListener("click", run);
    this.shadowRoot.querySelector("#nq").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); run(); } });
  }

  async _numistaSearch(query) {
    this._lookupBox(`<div class="muted">Searching Numista…</div>`);
    try {
      const { results } = await this._ws("numista_search", { query });
      this._lookupBox(`<div class="info"><strong>Numista results</strong> <span class="muted small">Source: Numista</span>
        ${results.length ? results.map((r) => `<div class="result">
          ${r.picture ? `<img src="${esc(r.picture)}" alt="" referrerpolicy="no-referrer">` : ""}
          <span>${esc(r.title)} <span class="muted">(${esc(r.years)}) N# ${esc(r.numista_id)}</span></span>
          <button type="button" data-use="${esc(r.numista_id)}">Use</button></div>`).join("") : `<div class="muted">No matches.</div>`}</div>`);
      this.shadowRoot.querySelectorAll("[data-use]").forEach((b) => b.addEventListener("click", () => {
        this._setField("numista_id", b.dataset.use);
        this._numistaShow();
      }));
    } catch (err) { this._lookupBox(`<div class="error">${esc(err.message)}</div>`); }
  }

  // The item's other per-coin values, beside the one in use: Red Book and
  // PCGS. PCGS's credit already shows in the window whenever it has a value.
  _otherValues(coin, { all = false } = {}) {
    const parts = [];
    const has = (v) => v !== undefined && v !== null && v !== "";
    if (has(coin.redbook_value) && (all || coin.value_from !== "redbook")) parts.push(`Red Book ${money(coin.redbook_value)}`);
    if (has(coin.pcgs_value) && (all || coin.value_from !== "pcgs")) parts.push(`PCGS ${money(coin.pcgs_value)}`);
    if (!parts.length) return "";
    return all ? parts.join(" · ") : ` · ${parts.join(" · ")}${Number(coin.quantity || 1) > 1 ? " each" : ""}`;
  }

  // Red Book and PCGS values as the open window has them now, saved or not.
  _valuesNow() {
    const shown = this.shadowRoot.querySelector('#dlg [data-key="pcgs_value"]');
    const now = { ...(this._editing?.coin || {}), ...(this._pcgsExtra || {}), ...this._readForm() };
    if (shown) now.pcgs_value = shown.value;
    return this._otherValues(now, { all: true });
  }

  async _numistaShow() {
    const f = this._readForm();
    if (!f.numista_id) { this._lookupBox(`<div class="error">Enter a Numista N# first, or use Find on Numista.</div>`); return; }
    this._lookupBox(`<div class="muted">Asking Numista…</div>`);
    try {
      const d = await this._ws("numista_type", { numista_id: f.numista_id });
      const year = Number(f.year);
      const issues = d.issues || [];
      const matching = issues.filter((i) => !year || Number(i.year) === year);
      this._lookupBox(`<div class="info">
        <div class="row gap">
          ${d.obverse_picture ? `<img class="np" src="${esc(d.obverse_picture)}" alt="" referrerpolicy="no-referrer">` : ""}
          ${d.reverse_picture ? `<img class="np" src="${esc(d.reverse_picture)}" alt="" referrerpolicy="no-referrer">` : ""}
          <div><strong>${esc(d.title)}</strong><div class="small">${esc(d.issuer || "")} ${esc(d.years)}</div>
          <div class="small">${[d.composition, d.weight && d.weight + " g", d.size && d.size + " mm"].filter(Boolean).map(esc).join(" · ")}</div></div>
        </div>
        ${(d.picture_credits || []).map((c) => `<div class="muted small">${c.side === "obverse" ? "Obverse" : "Reverse"} photo: ${webLink(c.copyright_url, c.copyright || (c.copyright_url ? "credit" : ""))}${c.license ? ` · ${webLink(c.license_url, c.license)}` : ""}</div>`).join("")}
        ${d.obverse ? `<div class="small"><em>Obverse:</em> ${esc(d.obverse)}</div>` : ""}
        ${d.reverse ? `<div class="small"><em>Reverse:</em> ${esc(d.reverse)}</div>` : ""}
        ${matching.length ? `<div class="small"><strong>${year ? "This year's issues" : "Issues"}</strong>
          ${matching.slice(0, 12).map((i) => `<div class="result"><span>${esc(i.year)} ${esc(i.mint_letter || "")} ${i.mintage ? "· mintage " + Number(i.mintage).toLocaleString() : ""} ${esc(i.comment || "")}</span>
            <button type="button" data-prices="${esc(i.issue_id)}">Price estimates</button></div>`).join("")}</div>` : ""}
        <div id="nprices"></div>
        <div class="muted small">Source: <a href="${esc(d.url)}" target="_blank" rel="noopener">Numista N# ${esc(d.numista_id)}</a>. Shown live, not saved.</div>
      </div>`);
      this.shadowRoot.querySelectorAll("[data-prices]").forEach((b) => b.addEventListener("click", async () => {
        const box = this.shadowRoot.querySelector("#nprices");
        box.innerHTML = `<div class="muted small">Asking Numista…</div>`;
        try {
          const p = await this._ws("numista_prices", { numista_id: f.numista_id, issue_id: b.dataset.prices });
          box.innerHTML = p.prices.length
            ? `<table class="mini"><tr><th>Grade</th><th>Estimate</th></tr>${p.prices.map((x) => `<tr><td>${esc(x.grade)}</td><td>${money(x.price)}</td></tr>`).join("")}</table><div class="muted small">Estimates from Numista, in ${esc(p.currency)}.</div>${this._valuesNow() ? `<div class="small">Your values, each: ${this._valuesNow()}</div>` : ""}`
            : `<div class="muted small">Numista has no estimates for this issue.</div>`;
        } catch (err) { box.innerHTML = `<div class="error">${esc(err.message)}</div>`; }
      }));
    } catch (err) {
      const needsSearch = /for each search/.test(err.message || "");
      this._lookupBox(`<div class="error">${esc(err.message)}</div>${needsSearch ? `<button type="button" id="nfind2">Find on Numista</button>` : ""}`);
      this.shadowRoot.querySelector("#nfind2")?.addEventListener("click", () => this._numistaFind());
    }
  }

  async _fillMetal() {
    const f = this._readForm();
    let suggestion;
    try {
      ({ suggestion } = await this._ws("suggest_metal", { denomination: f.denomination || null, year: f.year ? Number(f.year) : null, mint_mark: f.mint_mark || null }));
    } catch (err) {
      this._lookupBox(`<div class="error">Couldn't fill the metal content: ${esc(err.message || err)}</div>`);
      return;
    }
    if (!suggestion) {
      this._lookupBox(`<div class="muted">No standard silver or gold content for that denomination and year. Enter it by hand if the coin has some.</div>`);
      return;
    }
    Object.entries(suggestion).forEach(([k, v]) => this._setField(k, v));
    this._lookupBox(`<div class="info">Filled ${esc(suggestion.composition)} ${suggestion.fineness}, ${suggestion.weight_g} g from US Mint specifications. Save to keep it.</div>`);
  }

  // ---------- AI help (Home Assistant's own AI Task) ----------

  get _ai() { return this._data?.ai || { available: false }; }

  _aiMenu(id, coin) {
    const ai = this._ai;
    if (!ai.available) {
      return `<button type="button" role="menuitem" id="ai-setup">Set up AI help<small>Read photos and fill gaps with your Home Assistant AI</small></button>`;
    }
    const items = [];
    if (ai.photos) {
      items.push(`<button type="button" role="menuitem" id="ai-photo">Fill from photo (AI)<small>Take or pick photos of the coin, label, package or bag</small></button>`);
      if (id && (coin.photos || []).length) items.push(`<button type="button" role="menuitem" id="ai-saved">Read my photos (AI)<small>Uses this item's saved photos</small></button>`);
    }
    if (id) items.push(`<button type="button" role="menuitem" id="ai-gaps">Suggest missing details (AI)<small>From what's saved${ai.photos ? " and its photos" : ""}</small></button>`);
    return items.join("");
  }

  _fieldLabel(key) {
    return (this._schema.fields.find((f) => f.key === key) || {}).label || key;
  }

  // Shows the AI is working. A local AI on a laptop can take a minute or two.
  _aiWaiting(what) {
    const name = this._ai.name ? esc(this._ai.name) : "the AI";
    this._lookupBox(`<div class="info ai-wait">${icon("mdi:robot-outline", "")} ${what} with ${name}… A local AI can take a minute or two. You can keep typing.</div>`);
  }

  async _aiReadNew(files) {
    if (!files.length || this._aiBusy) return;
    const editing = this._editing;
    const body = new FormData();
    files.slice(0, 6).forEach((f) => body.append("file", f));
    const title = this._readForm().title;
    if (title) body.append("title", title);
    this._aiBusy = true;
    this._aiWaiting(files.length > 1 ? `Reading ${Math.min(files.length, 6)} photos` : "Reading the photo");
    let result;
    try {
      const resp = await this._authFetch(`/api/${DOMAIN}/ai_photo`, { method: "POST", body });
      if (!resp.ok) {
        let why = { 401: "Home Assistant asked you to sign in again. Reload the page and try once more", 403: "Only a Home Assistant administrator can use AI help", 413: "A photo is over 8 MB. Pick a smaller copy", 415: "Use JPEG, PNG or WebP photos" }[resp.status];
        if (!why) { try { why = (await resp.json()).error; } catch (e) { /* not JSON */ } }
        throw new Error(why || `The AI request failed (${resp.status})`);
      }
      result = await resp.json();
    } catch (err) {
      if (this._editing === editing) this._lookupBox(`<div class="error">${esc(err.message || err)}</div>`);
      return;
    } finally { this._aiBusy = false; }
    if (this._editing !== editing || !this._dlg().open) return;
    this._aiReview(result, "photo");
  }

  async _aiReadSaved(id) {
    if (this._aiBusy) return;
    const editing = this._editing;
    this._aiBusy = true;
    this._aiWaiting("Reading this item's photos");
    try {
      const result = await this._ws("ai_read_photos", { coin_id: id, title: this._readForm().title || null });
      if (this._editing === editing && this._dlg().open) this._aiReview(result, "photo");
    } catch (err) {
      if (this._editing === editing) this._lookupBox(`<div class="error">${esc(err.message || err)}</div>`);
    } finally { this._aiBusy = false; }
  }

  async _aiSuggestHere(id) {
    if (this._aiBusy) return;
    const editing = this._editing;
    this._aiBusy = true;
    this._aiWaiting("Looking for missing details");
    try {
      const result = await this._ws("ai_suggest", { coin_id: id, use_photos: true });
      if (this._editing === editing && this._dlg().open) this._aiReview(result, "gaps");
    } catch (err) {
      if (this._editing === editing) this._lookupBox(`<div class="error">${esc(err.message || err)}</div>`);
    } finally { this._aiBusy = false; }
  }

  _aiValue(v) {
    return esc(String(v)).replace(/\n/g, "<br>");
  }

  // What the AI read, for the owner to check. Empty fields are ticked; a field
  // that already has something is shown unticked, so nothing is overwritten
  // unless the owner ticks it.
  _aiReview(result, mode) {
    const form = this._readForm();
    const isNew = !this._editing?.id;
    const rows = Object.entries(result.fields || {}).filter(([k]) => this._schema.fields.some((f) => f.key === k));
    const empty = (k) => {
      const v = form[k];
      if (k === "item_type") return isNew && !form.title && (!v || v === "Coin");
      return v === undefined || v === null || v === "" || v === false || (Array.isArray(v) && !v.length);
    };
    const same = (k, v) => String(form[k] ?? "").trim().toLowerCase() === String(v).trim().toLowerCase();
    const list = rows.filter(([k, v]) => !same(k, v));
    const notes = [];
    if (result.product_number) notes.push(`Product number on the package: ${result.product_number}`);
    const box = this.shadowRoot.querySelector("#dlg #lookup");
    if (!list.length && !notes.length && !result.label_text) {
      box.innerHTML = `<div class="info">${mode === "gaps" ? "The AI had nothing to add for the empty fields." : "The AI couldn't read anything new from the photo. A closer, sharper photo in good light helps."}</div>`;
      return;
    }
    box.innerHTML = `<div class="ai-review">
      <div class="row"><strong>${mode === "gaps" ? "Suggested by" : "Read by"} ${esc(result.ai || "the AI")}</strong><span class="spacer"></span><button type="button" class="icon" id="ai-x" aria-label="Dismiss" title="Dismiss">${icon("mdi:close", "✕")}</button></div>
      <p class="muted small">Check each one; AI can be wrong. Ticked lines go into the form, and nothing is kept until you press Save. The AI never sets a grade or a value.</p>
      ${list.length ? `<ul class="ai-list">${list.map(([k, v]) => `<li><label class="check"><input type="checkbox" data-aikey="${esc(k)}" ${empty(k) ? "checked" : ""}>
          <span><b>${esc(this._fieldLabel(k))}:</b> ${this._aiValue(v)}${empty(k) ? "" : ` <span class="muted small">(you have: ${this._aiValue(form[k])})</span>`}</span></label></li>`).join("")}</ul>` : ""}
      ${notes.map((n, i) => `<label class="check"><input type="checkbox" data-ainote="${i}" checked><span>Add to Notes: ${esc(n)}</span></label>`).join("")}
      ${result.label_text ? `<details class="small"><summary>Other text the AI read</summary><div class="ai-text">${this._aiValue(result.label_text)}</div></details>` : ""}
      <div class="row gap"><button type="button" class="primary" id="ai-use">Fill in ticked</button><button type="button" id="ai-cancel">Dismiss</button></div>
    </div>`;
    const close = () => { box.innerHTML = ""; };
    box.querySelector("#ai-x").onclick = close;
    box.querySelector("#ai-cancel").onclick = close;
    box.querySelector("#ai-use").onclick = () => {
      let n = 0;
      box.querySelectorAll("input[data-aikey]:checked").forEach((cb) => {
        const k = cb.dataset.aikey;
        const value = result.fields[k];
        this._setField(k, value);
        if (k === "item_type") this.shadowRoot.querySelector('#dlg [data-key="item_type"]')?.dispatchEvent(new Event("change"));
        n += 1;
      });
      const add = [...box.querySelectorAll("input[data-ainote]:checked")].map((cb) => notes[Number(cb.dataset.ainote)]);
      if (add.length) {
        const el = this.shadowRoot.querySelector('#dlg [data-key="notes"]');
        if (el) { el.value = [el.value.trim(), ...add].filter(Boolean).join("\n"); el.classList.add("filled"); n += add.length; }
      }
      box.innerHTML = n ? `<div class="info">Filled ${n} field${n === 1 ? "" : "s"}, outlined below. Check them, then press Save.</div>` : "";
    };
  }

  // ---------- Fill gaps tab ----------

  _noValueItems() {
    return (this._data?.coins || []).filter((c) => HELD.includes(c.status || "owned") && (c.value_total === null || c.value_total === undefined));
  }

  _gapsBody() {
    const ai = this._ai;
    const g = this._gaps || {};
    const gaps = g.list || null;
    const results = g.results || {};
    const noValue = this._noValueItems();
    const byId = Object.fromEntries((this._data?.coins || []).map((c) => [c.id, c]));
    const setup = !ai.available ? `<div class="note">${{
      no_ai_task: "Home Assistant doesn't have an AI set up yet.",
      no_entity: "Home Assistant has no AI Task yet.",
      choose: "Home Assistant has more than one AI Task. Pick one under Coin Catalog's Configure screen, or set a preferred one under Settings > System > AI.",
      chosen_missing: "The AI picked on Coin Catalog's Configure screen isn't there any more. Pick another one.",
    }[ai.reason] || "No AI is set up."} <a href="#" data-help="ai">How to set up AI help</a></div>` : "";
    const rowFor = (id) => {
      const c = byId[id];
      if (!c) return "";
      const r = results[id] || {};
      const missing = (gaps[id] || []).map((k) => this._fieldLabel(k)).join(", ");
      let inner = `<div class="muted small">Missing: ${esc(missing)}</div>`;
      if (r.state === "asking") inner += `<div class="small">${icon("mdi:robot-outline", "")} Asking…</div>`;
      if (r.state === "error") inner += `<div class="error small">${esc(r.error)}</div>`;
      if (r.state === "saved") inner += `<p class="ok small">${icon("mdi:check-circle-outline", "✓")} Saved: ${esc(r.saved.map((k) => this._fieldLabel(k)).join(", ")) || "nothing new"}</p>`;
      if (r.state === "done") {
        const fields = Object.entries(r.fields || {});
        inner += fields.length ? `<ul class="ai-list">${fields.map(([k, v]) => `<li><label class="check"><input type="checkbox" data-gapkey="${esc(k)}" checked><span><b>${esc(this._fieldLabel(k))}:</b> ${this._aiValue(v)}</span></label></li>`).join("")}</ul>
          <div class="row gap"><button type="button" data-gapsave="${esc(id)}">Save ticked</button><button type="button" data-gapskip="${esc(id)}">Skip</button></div>`
          : `<div class="muted small">The AI had nothing it was sure of.</div>`;
      }
      const ask = !r.state || r.state === "error" ? `<button type="button" data-gapask="${esc(id)}" ${ai.available && !g.running ? "" : "disabled"}>Suggest</button>` : "";
      return `<li data-gaprow="${esc(id)}" class="gaprow"><div class="grow"><a href="#" data-open="${esc(id)}">${esc(c.title)}</a>${inner}</div>${ask}</li>`;
    };
    const ids = gaps ? Object.keys(gaps).filter((id) => byId[id] && results[id]?.state !== "skipped") : [];
    ids.sort((a, b) => String(byId[a].title).localeCompare(String(byId[b].title)));
    const waiting = ids.filter((id) => !results[id] || results[id].state === "error").length;
    const done = ids.filter((id) => results[id]?.state === "done" && Object.keys(results[id].fields || {}).length).length;
    const limit = this._gapsAll ? ids.length : 50;
    return `<div class="pad gaps">
      <h3>Fill in missing details</h3>
      <p class="muted small">The AI you use in Home Assistant suggests empty details, like metal, weight, size, designers and series, from what each item already has${ai.photos ? " and its photos" : ""}. You tick what to keep. It only fills empty fields and never sets a grade or a value. PCGS data, prices, notes and where you keep things are never sent to it.</p>
      ${setup}
      ${ai.available ? `<p class="small">Using <b>${esc(ai.name)}</b>${ai.photos ? "" : " (it can't read photos)"}. <a href="#" data-help="ai">Change it</a></p>` : ""}
      ${!gaps ? `<p class="muted">Loading…</p>` : !ids.length ? `<p class="ok small">${icon("mdi:check-circle-outline", "✓")} No item is missing details the AI could suggest.</p>` : `
        <div class="row gap wrap">
          <strong class="grow">${ids.length} item${ids.length === 1 ? " is" : "s are"} missing details</strong>
          ${g.running ? `<span class="small">${esc(g.progress || "")}</span><button type="button" id="gaps-stop">Stop</button>`
            : `<button type="button" class="primary" id="gaps-all" ${ai.available && waiting ? "" : "disabled"}>Suggest for ${waiting === ids.length ? "all " : ""}${waiting}</button>`}
          ${done > 1 && !g.running ? `<button type="button" id="gaps-saveall">Save all ticked (${done} items)</button>` : ""}
        </div>
        ${ai.photos ? `<label class="check small"><input type="checkbox" id="gaps-photos" ${g.photos === false ? "" : "checked"}><span>Let the AI look at each item's photos too (slower)</span></label>` : ""}
        <ul class="ownlist gaplist">${ids.slice(0, limit).map(rowFor).join("")}</ul>
        ${ids.length > limit ? `<button type="button" id="gaps-more">Show all ${ids.length}</button>` : ""}`}
      <h3>Items with no value</h3>
      ${noValue.length ? `<p class="small">${noValue.length} item${noValue.length === 1 ? " you hold has" : "s you hold have"} no value at all, so ${noValue.length === 1 ? "it counts" : "they count"} as $0 in the totals. Add My value or a Red Book value, or the metal content for a melt value. The AI doesn't value coins.</p>
        <ul class="ownlist">${noValue.slice(0, 25).map((c) => `<li><a href="#" data-open="${esc(c.id)}">${esc(c.title)}</a> <span class="muted small">${esc(this._gradeText(c) || "")}</span></li>`).join("")}</ul>
        ${noValue.length > 25 ? `<p class="muted small">And ${noValue.length - 25} more. The Coins tab's Value filter "No value at all" lists them all.</p>` : ""}`
        : `<p class="ok small">${icon("mdi:check-circle-outline", "✓")} Every item you hold has a value.</p>`}
      <p class="muted small">For the insurance report, the <a href="#" id="gaps-to-report">Value and reports</a> tab lists items with no value of your own, where PCGS values don't count.</p>
    </div>`;
  }

  async _loadGaps() {
    try {
      const status = await this._ws("ai_status");
      this._gaps = { ...(this._gaps || {}), list: status.gaps || {} };
      this._data.ai = { ...status, gaps: undefined };
    } catch (err) {
      this._gaps = { ...(this._gaps || {}), list: {} };
      this._toast(`Couldn't check for missing details: ${err.message || err}`, true);
    }
    this._redrawGaps();
  }

  _redrawGaps() {
    if (this._tab !== "gaps") return;
    const box = this.shadowRoot.querySelector("#page .body");
    if (!box) return;
    box.innerHTML = this._gapsBody();
  }

  _bindGaps() {
    const box = this.shadowRoot.querySelector("#page .body");
    if (!this._gaps?.list && !this._gaps?.loading) {
      this._gaps = { ...(this._gaps || {}), loading: true };
      this._loadGaps().finally(() => { if (this._gaps) this._gaps.loading = false; });
    }
    if (!box || box._gapsBound) return;
    box._gapsBound = true;
    box.addEventListener("click", (e) => {
      if (this._tab !== "gaps") return;
      const t = e.target;
      const open = t.closest("[data-open]");
      if (open) { e.preventDefault(); this._openCoin(open.dataset.open); return; }
      const help = t.closest("[data-help]");
      if (help) { e.preventDefault(); this._openHelp(help.dataset.help); return; }
      if (t.closest("#gaps-to-report")) { e.preventDefault(); this._tab = "reports"; this._render(); return; }
      if (t.closest("#gaps-all")) { this._gapsRun(); return; }
      if (t.closest("#gaps-stop")) { this._gaps.stop = true; this._gaps.progress = "Stopping after this item…"; this._redrawGaps(); return; }
      if (t.closest("#gaps-more")) { this._gapsAll = true; this._redrawGaps(); return; }
      if (t.closest("#gaps-saveall")) { this._gapsSaveAll(); return; }
      const ask = t.closest("[data-gapask]");
      if (ask) { this._gapsAsk(ask.dataset.gapask).then(() => this._redrawGaps()); return; }
      const save = t.closest("[data-gapsave]");
      if (save) { this._gapsSave(save.dataset.gapsave).then(() => this._redrawGaps()); return; }
      const skip = t.closest("[data-gapskip]");
      if (skip) { this._gaps.results[skip.dataset.gapskip] = { state: "skipped" }; this._redrawGaps(); }
    });
    box.addEventListener("change", (e) => {
      if (this._tab !== "gaps") return;
      if (e.target.id === "gaps-photos") this._gaps.photos = e.target.checked;
      const key = e.target.dataset?.gapkey;
      if (key) {
        const id = e.target.closest("[data-gaprow]").dataset.gaprow;
        const r = this._gaps.results[id];
        r.unticked = r.unticked || new Set();
        if (e.target.checked) r.unticked.delete(key); else r.unticked.add(key);
      }
    });
  }

  async _gapsAsk(id) {
    const g = this._gaps;
    g.results = g.results || {};
    g.results[id] = { state: "asking" };
    this._redrawGaps();
    try {
      const r = await this._ws("ai_suggest", { coin_id: id, use_photos: g.photos !== false });
      g.results[id] = { state: "done", fields: r.fields || {} };
    } catch (err) {
      g.results[id] = { state: "error", error: err.message || String(err) };
      return false;
    }
    return true;
  }

  async _gapsRun() {
    const g = this._gaps;
    if (g.running) return;
    g.running = true;
    g.stop = false;
    const ids = Object.keys(g.list || {}).filter((id) => !g.results?.[id] || g.results[id].state === "error");
    let failed = 0;
    for (let i = 0; i < ids.length; i += 1) {
      if (g.stop) break;
      g.progress = `${i + 1} of ${ids.length}`;
      const ok = await this._gapsAsk(ids[i]);
      if (!ok && ++failed >= 3 && failed === i + 1) {
        this._toast("The AI isn't answering. Check it in Home Assistant, then try again.", true);
        break;
      }
      this._redrawGaps();
    }
    g.running = false;
    g.progress = "";
    this._redrawGaps();
  }

  _gapsTicked(id) {
    const r = this._gaps.results[id];
    return Object.fromEntries(Object.entries(r.fields || {}).filter(([k]) => !(r.unticked && r.unticked.has(k))));
  }

  async _gapsSave(id) {
    const fields = this._gapsTicked(id);
    if (!Object.keys(fields).length) { this._gaps.results[id] = { state: "skipped" }; return; }
    try {
      const r = await this._ws("ai_fill", { coin_id: id, fields });
      this._gaps.results[id] = { state: "saved", saved: r.filled || [] };
    } catch (err) {
      this._toast(`It wasn't saved: ${err.message || err}`, true);
      return;
    }
    await this._refreshData();
  }

  async _gapsSaveAll() {
    const ids = Object.keys(this._gaps.results || {}).filter((id) => this._gaps.results[id].state === "done" && Object.keys(this._gaps.results[id].fields || {}).length);
    for (const id of ids) await this._gapsSave(id);
    this._toast(`Saved suggestions on ${ids.length} item${ids.length === 1 ? "" : "s"}`);
    this._redrawGaps();
  }

  async _copyNext(id) {
    if (!this._okToLeave()) return;
    this._dlgRead = null;
    try {
      const { coin_id } = await this._ws("copy_next_year", { coin_id: id });
      this._data = await this._ws("list");
      this._render();
      this._openCoin(coin_id);
      this._toast("Copied for next year. Add the price and date, then save.");
    } catch (err) { this._toast(err.message, true); }
  }

  _openRun() {
    const year = new Date().getFullYear();
    const dlg = this.shadowRoot.querySelector("#dlg");
    const types = this._schema.item_types.filter((t) => t !== "Coin");
    dlg.innerHTML = `<form method="dialog" id="run-form">
      <h2>Add several years of mint sets</h2>
      <div id="lookup"></div>
      <p class="muted small">Adds one set per year, marked as bought from the United States Mint in original packaging with its certificate. Years you already have are skipped. You can add prices later.</p>
      <div class="grid">
        <label class="wide"><span>Set type</span><select id="r_type">${types.map((t) => `<option>${esc(t)}</option>`).join("")}</select></label>
        <label><span>From year</span><input id="r_from" type="number" value="${year - 9}" min="1792" max="2200"></label>
        <label><span>To year</span><input id="r_to" type="number" value="${year}" min="1792" max="2200"></label>
        <label><span>Price paid each (optional)</span><input id="r_price" type="number" step="any" min="0"></label>
      </div>
      <div class="row gap actions"><span class="spacer"></span><button type="button" id="rcancel">Close</button><button type="submit" class="primary">Add sets</button></div>
    </form>`;
    if (!dlg.open) dlg.showModal();
    this._dlgRead = null;
    dlg.querySelector("#rcancel").onclick = () => dlg.close();
    dlg.querySelector("#run-form").onsubmit = async (e) => {
      e.preventDefault();
      const price = dlg.querySelector("#r_price").value;
      try {
        const r = await this._ws("add_mint_sets", {
          item_type: dlg.querySelector("#r_type").value,
          from_year: Number(dlg.querySelector("#r_from").value),
          to_year: Number(dlg.querySelector("#r_to").value),
          price_paid: price === "" ? null : Number(price),
        });
        dlg.close();
        this._toast(`Added ${r.added} sets`);
        this._load();
      } catch (err) { this._toast(err.message, true); }
    };
  }

  // ---------- value history and reports ----------

  _reportsBody() {
    const r = this._report;
    const ranges = [[30, "1M"], [90, "3M"], [365, "1Y"], [0, "All"]];
    return `
      <div class="pad">
        <div class="row gap wrap"><h3 class="grow">Collection value over time</h3>
          ${ranges.map(([d, l]) => `<button class="range ${(this._range || 0) === d ? "on" : ""}" data-range="${d}">${l}</button>`).join("")}</div>
        <div id="chart" class="chart"><p class="muted">Loading…</p></div>
        <p class="muted small">The app saves one value point a day, on days the catalog or a value changes. The sensors "Collection value" and "Collection cost" also keep long-term history in Home Assistant's own History page.</p>
        <h3>Inventory report for insurance</h3>
        <p class="muted small">Opens a page you can print, or save as a PDF from the print screen. It uses only your catalog: grade, holder, cost and value for every item, with photos.</p>
        <div class="grid">
          <label><span>Group by</span><select id="rep_group">${this._schema.report_groupings.map((g) => `<option value="${g.value}" ${g.value === r.group ? "selected" : ""}>${esc(g.label)}</option>`).join("")}</select></label>
          <label class="wide"><span>Prepared for (optional, for example your insurer)</span><input id="rep_for" maxlength="80" value="${esc(r.for)}"></label>
          <label class="check"><input id="rep_photos" type="checkbox" ${r.photos ? "checked" : ""}><span>Include photos</span></label>
          <label class="check"><input id="rep_sold" type="checkbox" ${r.sold ? "checked" : ""}><span>Include sold items</span></label>
          <label class="check"><input id="rep_location" type="checkbox" ${r.location ? "checked" : ""}><span>Show where each item is stored</span></label>
          <label class="check"><input id="rep_pcgs" type="checkbox" ${r.pcgs ? "checked" : ""}><span>Include PCGS price guide values</span></label>
        </div>
        <div class="row gap"><button id="make-report" class="primary">Open report</button><span id="rep_link"></span></div>
        <p class="muted small">Leave storage locations off a copy you send to anyone else. PCGS values are left out unless you tick the box, because PCGS's terms don't allow passing its data to anyone else; without them, each item uses your own value, then melt value.</p>
        <div id="ownvals">${this._ownValuesBox()}</div>
      </div>`;
  }

  // Items the report can only show at melt value or $0, because they have no
  // value of the owner's own. Each row takes a value right here.
  _ownValuesBox() {
    const items = this._data.coins
      .filter((c) => (this._report.sold ? [...HELD, "sold"] : HELD).includes(c.status || "owned") && this._noOwnValue(c))
      .sort((a, b) => (b.pcgs_value || 0) - (a.pcgs_value || 0) || (b.value_total || 0) - (a.value_total || 0) || String(a.title).localeCompare(String(b.title)));
    if (!items.length) return `<p class="ok small">${icon("mdi:check-circle-outline", "✓")} Every item in the report has a value of your own.</p>`;
    const limit = this._ownValuesAll ? items.length : 25;
    // What the report shows for it without PCGS values: melt value, or nothing.
    const now = (c) => (c.melt_total !== null && c.melt_total !== undefined ? `Report shows melt ${money(c.melt_total)}` : "Report shows $0");
    const row = (c) => `<li data-own="${esc(c.id)}">
        <div class="own-name"><a href="#" data-open="${esc(c.id)}">${esc(c.title)}</a>
          <div class="muted small">${[this._gradeText(c), now(c), c.pcgs_value !== undefined && c.pcgs_value !== null ? `PCGS price guide ${money(c.pcgs_value)}` : null].filter(Boolean).join(" · ")}${Number(c.quantity || 1) > 1 ? ` · ${esc(c.quantity)} pieces, value is for each` : ""}</div></div>
        ${this._admin ? `<div class="own-set">
          <select aria-label="Which value" data-ownfield><option value="manual_value">My value</option><option value="redbook_value">Red Book</option></select>
          <input type="number" min="0" step="any" inputmode="decimal" placeholder="Each" aria-label="Value of ${esc(c.title)}, each" data-ownvalue>
          <button type="button" data-ownsave>Save</button></div>` : ""}
      </li>`;
    return `<div class="ownvals">
        <h3>${items.length} item${items.length === 1 ? " has" : "s have"} no value of your own</h3>
        <p class="muted small">Without PCGS values, the report shows ${items.length === 1 ? "it" : "these"} at melt value or $0. ${this._admin ? "Type My value or a Red Book value for each one and press Save, or open it to fill in more." : "An administrator can add a value for each one."} Items whose value is set to Melt on purpose aren't listed.</p>
        <ul class="ownlist">${items.slice(0, limit).map(row).join("")}</ul>
        ${items.length > limit ? `<button type="button" id="own-all">Show all ${items.length}</button>` : ""}
      </div>`;
  }

  _bindOwnValues() {
    const box = this.shadowRoot.querySelector("#page #ownvals");
    if (!box || box._bound) return;
    box._bound = true;
    box.addEventListener("click", (e) => {
      const open = e.target.closest("[data-open]");
      if (open) { e.preventDefault(); this._openCoin(open.dataset.open); return; }
      if (e.target.closest("#own-all")) { this._ownValuesAll = true; box.innerHTML = this._ownValuesBox(); return; }
      const save = e.target.closest("[data-ownsave]");
      if (save) this._saveOwnValue(save.closest("[data-own]"));
    });
    box.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.target.matches("[data-ownvalue]")) { e.preventDefault(); this._saveOwnValue(e.target.closest("[data-own]")); }
    });
  }

  async _saveOwnValue(li) {
    if (!li) return;
    const input = li.querySelector("[data-ownvalue]");
    const field = li.querySelector("[data-ownfield]").value;
    const value = input.value.trim() === "" ? NaN : Number(input.value);
    if (!(value >= 0)) { input.focus(); this._toast("Type a value of $0 or more, then press Save", true); return; }
    li.querySelector("[data-ownsave]").disabled = true;
    try {
      await this._ws("set_value", { coin_id: li.dataset.own, field, value });
    } catch (err) {
      li.querySelector("[data-ownsave]").disabled = false;
      this._toast(`The value wasn't saved: ${err.message || err}`, true);
      return;
    }
    // Keep the place: the next row's box gets the cursor.
    const next = li.nextElementSibling?.dataset.own;
    await this._refreshData();
    const box = this.shadowRoot.querySelector("#page #ownvals");
    if (box) {
      box.innerHTML = this._ownValuesBox();
      (next && box.querySelector(`[data-own="${next}"] [data-ownvalue]`))?.focus();
    }
    this._toast(`Saved ${field === "manual_value" ? "My value" : "Red Book value"} ${money(value)}`);
  }

  // New data without redrawing the page: only the totals at the top change.
  async _refreshData() {
    this._data = await this._ws("list");
    this._hay = null;
    const sum = this.shadowRoot.querySelector("#page #summary");
    if (sum && this._data.stats) {
      sum.innerHTML = this._summary(this._data.stats);
      sum.querySelector(".more-cards")?.addEventListener("toggle", (e) => { this._moreCards = e.target.open; });
    }
  }

  async _loadHistory() {
    const box = this.shadowRoot.querySelector("#chart");
    if (!box) return;
    try {
      const { points } = await this._ws("history", this._range ? { days: this._range } : {});
      if (this.shadowRoot.querySelector("#chart") === box) box.innerHTML = this._chartSvg(points, box.clientWidth - 24);
    } catch (err) { box.innerHTML = `<div class="error">${esc(err.message)}</div>`; }
  }

  // width: the chart box's width in pixels, so the drawing isn't scaled and
  // its labels stay the size of the page's text.
  _chartSvg(points, width = 720) {
    if (!points.length) return `<p class="muted">No history yet. The first point is saved the next time the catalog or a value changes.</p>`;
    const W = Math.max(300, Math.round(width) || 720), H = W < 520 ? 200 : 240, L = 70, R = 12, T = 12, B = 28;
    const t = (p) => new Date(p.d + "T12:00:00").getTime();
    const t0 = t(points[0]), t1 = Math.max(t(points[points.length - 1]), t0 + 86400000);
    const vals = points.flatMap((p) => [p.v, p.c]).filter((x) => typeof x === "number");
    let lo = Math.min(...vals), hi = Math.max(...vals);
    if (hi === lo) { hi += 1; lo = Math.max(0, lo - 1); }
    const pad = (hi - lo) * 0.08; hi += pad; lo = Math.max(0, lo - pad);
    const x = (p) => L + ((t(p) - t0) / (t1 - t0)) * (W - L - R);
    const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    const line = (k) => points.filter((p) => typeof p[k] === "number").map((p, i) => `${i ? "L" : "M"}${x(p).toFixed(1)},${y(p[k]).toFixed(1)}`).join("");
    const ticks = [0, 0.5, 1].map((f) => lo + (hi - lo) * f);
    const fmt = (v) => v.toLocaleString(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 0 });
    const day = (ms) => new Date(ms).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "2-digit" });
    const last = points[points.length - 1], first = points[0];
    const change = last.v - first.v;
    const dots = points.length === 1 ? `<circle cx="${x(last)}" cy="${y(last.v)}" r="4" fill="#d4af37"/>` : "";
    return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Collection value over time">
        ${ticks.map((v) => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="gridline"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" class="axis">${fmt(v)}</text>`).join("")}
        <text x="${L}" y="${H - 8}" class="axis">${day(t0)}</text><text x="${W - R}" y="${H - 8}" text-anchor="end" class="axis">${day(t1)}</text>
        <path d="${line("c")}" class="cost"/><path d="${line("v")}" class="value"/>${dots}
      </svg>
      <div class="row gap wrap small"><span><span class="key value"></span>Value ${money(last.v)}</span><span><span class="key cost"></span>Cost ${money(last.c)}</span>
        ${points.length > 1 ? `<span class="${change >= 0 ? "up" : "down"}">${change >= 0 ? "Up" : "Down"} ${money(Math.abs(change))} since ${day(t(first))}</span>` : ""}</div>`;
  }

  async _makeReport() {
    const $ = (s) => this.shadowRoot.querySelector(s);
    const r = this._report = {
      group: $("#rep_group").value, for: $("#rep_for").value.trim(),
      photos: $("#rep_photos").checked, sold: $("#rep_sold").checked, location: $("#rep_location").checked,
      pcgs: $("#rep_pcgs").checked,
    };
    const q = new URLSearchParams({ group: r.group, photos: r.photos ? "1" : "0", sold: r.sold ? "1" : "0", location: r.location ? "1" : "0", pcgs: r.pcgs ? "1" : "0" });
    if (r.for) q.set("for", r.for);
    try {
      const res = await this._hass.callWS({ type: "auth/sign_path", path: `/api/${DOMAIN}/report?${q}`, expires: 3600 });
      const win = window.open(res.path, "_blank");
      if (!win) $("#rep_link").innerHTML = `<a href="${esc(res.path)}" target="_blank" rel="noopener">Open the report</a>`;
    } catch (err) { this._toast(err.message, true); }
  }

  // ---------- grading submissions ----------

  _statusLabel(v) { return (this._schema.submission_statuses.find((s) => s.value === v) || {}).label || v; }

  _coinTitle(id) { return (this._data.coins.find((c) => c.id === id) || {}).title || "(removed coin)"; }

  _gradingBody() {
    const subs = [...(this._data.submissions || [])].sort((a, b) =>
      String(b.date_sent || "9999").localeCompare(String(a.date_sent || "9999")));
    const cost = (s) => (s.items || []).reduce((t, i) => t + (i.fee || 0), 0) + (s.shipping_cost || 0) + (s.insurance_cost || 0) + (s.other_fees || 0);
    return `
      <div class="bar">${this._admin ? `<button id="add-sub" class="primary">Add grading submission</button>` : ""}</div>
      ${subs.length === 0 ? `<p class="muted pad">No grading submissions yet. Add one when you send coins to PCGS, NGC or another grader, and track them until they come back. When the grades are in, one button copies them to the coins.</p>` : `
      <div class="tablewrap"><table>
        <thead><tr><th>Service</th><th>Number</th><th>Status</th><th>Sent</th><th>Coins</th><th>Cost</th></tr></thead>
        <tbody>${subs.map((s) => `<tr data-sub="${esc(s.id)}" tabindex="0">
          <td>${esc(s.service)}${s.tier ? ` <span class="src">${esc(s.tier)}</span>` : ""}</td><td>${esc(s.number || "–")}</td>
          <td>${esc(this._statusLabel(s.status))}</td><td>${esc(s.date_sent || "–")}</td>
          <td>${(s.items || []).length}</td><td>${money(cost(s))}</td></tr>`).join("")}</tbody>
      </table></div>`}`;
  }

  _gradingLine(coinId) {
    const subs = (this._data.submissions || []).filter((s) => (s.items || []).some((i) => i.coin_id === coinId));
    if (!subs.length) return "";
    return `<div class="info">${subs.map((s) => {
      const i = s.items.find((x) => x.coin_id === coinId);
      const result = i.result_grade ? ` → ${esc(this._gradeLabel(i.result_grade))}${i.result_designation ? " " + esc(i.result_designation) : ""}${i.result_details ? " Details" : ""}` : "";
      return `<div>${esc(i.request)} at ${esc(s.service)}${s.number ? ` #${esc(s.number)}` : ""}: ${esc(this._statusLabel(s.status))}${s.date_sent ? `, sent ${esc(s.date_sent)}` : ""}${result}</div>`;
    }).join("")}</div>`;
  }

  _openSubmission(id) {
    const s = id ? JSON.parse(JSON.stringify(this._data.submissions.find((x) => x.id === id))) : { service: "PCGS", status: "preparing", items: [] };
    const ro = this._admin ? "" : "disabled";
    const coins = this._data.coins.filter((c) => c.status !== "wanted").sort((a, b) => String(a.title).localeCompare(String(b.title), undefined, { numeric: true }));
    const dlg = this.shadowRoot.querySelector("#dlg");
    const inp = (k, label, type = "text", wide = false) =>
      `<label class="${wide ? "wide" : ""}"><span>${label}</span>${type === "textarea"
        ? `<textarea data-s="${k}" rows="2" ${ro}>${esc(s[k])}</textarea>`
        : `<input data-s="${k}" type="${type}" ${type === "number" ? `step="any" min="0"` : ""} value="${esc(s[k])}" ${ro}>`}</label>`;
    const itemRow = (i) => `<div class="subitem" data-item>
      <div class="grid">
        <label class="wide"><span>Coin</span><select data-i="coin_id" ${ro}><option value=""></option>${coins.map((c) => `<option value="${esc(c.id)}" ${c.id === i.coin_id ? "selected" : ""}>${esc(c.title)}</option>`).join("")}</select></label>
        <label><span>Service asked for</span><select data-i="request" ${ro}>${this._schema.submission_requests.map((o) => `<option ${o === i.request ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></label>
        <label><span>Declared value</span><input data-i="declared_value" type="number" step="any" min="0" value="${esc(i.declared_value)}" ${ro}></label>
        <label><span>Grading fee</span><input data-i="fee" type="number" step="any" min="0" value="${esc(i.fee)}" ${ro}></label>
        <label><span>Grade received</span><select data-i="result_grade" ${ro}><option value=""></option>${this._schema.grades.map((g) => `<option value="${g.value}" ${g.value === i.result_grade ? "selected" : ""}>${g.label}</option>`).join("")}</select></label>
        <label><span>Designation (RD, CAM, DMPL…)</span><input data-i="result_designation" value="${esc(i.result_designation)}" ${ro}></label>
        <label><span>New cert number</span><input data-i="result_cert" value="${esc(i.result_cert)}" ${ro}></label>
        <label class="check"><input data-i="result_details" type="checkbox" ${i.result_details ? "checked" : ""} ${ro}><span>Details grade (problem coin)</span></label>
        <label class="wide"><span>Grader's notes</span><input data-i="result_notes" value="${esc(i.result_notes)}" ${ro}></label>
      </div>
      ${i.applied ? `<div class="muted small">Copied to the coin.</div>` : ""}
      ${this._admin ? `<button type="button" data-rm>Remove from submission</button>` : ""}
    </div>`;
    dlg.innerHTML = `<form method="dialog" id="sub-form">
      <div class="row"><h2>${id ? `${esc(s.service)} submission${s.number ? ` #${esc(s.number)}` : ""}` : "New grading submission"}</h2><span class="spacer"></span><button type="button" class="icon" id="x" aria-label="Close" title="Close">${icon("mdi:close", "✕")}</button></div>
      <div id="lookup"></div>
      <div class="grid">
        <label><span>Grading service</span><select data-s="service" ${ro}>${this._schema.grading_services.map((o) => `<option ${o === s.service ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></label>
        <label><span>Status</span><select data-s="status" ${ro}>${this._schema.submission_statuses.map((o) => `<option value="${o.value}" ${o.value === s.status ? "selected" : ""}>${o.label}</option>`).join("")}</select></label>
        ${inp("number", "Submission number")}${inp("tier", "Service level (for example Economy)")}
        ${inp("date_sent", "Sent", "date")}${inp("date_received", "Received by grader", "date")}
        ${inp("date_shipped_back", "Shipped back", "date")}${inp("date_returned", "Back home", "date")}
        ${inp("tracking_out", "Tracking, going")}${inp("tracking_back", "Tracking, coming back")}
        ${inp("shipping_cost", "Shipping", "number")}${inp("insurance_cost", "Insurance", "number")}${inp("other_fees", "Other fees", "number")}
        ${inp("notes", "Notes", "textarea", true)}
      </div>
      <details open><summary>Coins in this submission</summary>
        <div id="items">${(s.items || []).map(itemRow).join("")}</div>
        ${this._admin ? `<button type="button" id="add-item">Add a coin</button>` : ""}
        <p class="muted small">Fees are added to each coin's other costs when you copy the results. A new grade replaces the coin's grade, and the PCGS value is looked up again on the next refresh.</p>
      </details>
      <div class="row gap actions">
        ${id && this._admin ? `<button type="button" id="sdel" class="danger">Delete</button><button type="button" id="apply" title="Saves, then copies grades, cert numbers and fees to the coins">Copy results to coins</button>` : ""}
        <span class="spacer"></span><button type="button" id="cancel">Close</button>
        ${this._admin ? `<button type="submit" class="primary">Save</button>` : ""}
      </div>
    </form>`;
    if (!dlg.open) dlg.showModal();
    const $ = (q) => dlg.querySelector(q);
    const wireRm = () => dlg.querySelectorAll("[data-rm]").forEach((b) => { b.onclick = () => b.closest("[data-item]").remove(); });
    wireRm();
    $("#x").onclick = $("#cancel").onclick = () => this._closeDlg();
    $("#add-item")?.addEventListener("click", () => { $("#items").insertAdjacentHTML("beforeend", itemRow({ request: "Grading" })); wireRm(); });
    const read = () => {
      const out = {};
      dlg.querySelectorAll("[data-s]").forEach((el) => { out[el.dataset.s] = el.value; });
      out.items = [...dlg.querySelectorAll("[data-item]")].map((row) => {
        const item = {};
        row.querySelectorAll("[data-i]").forEach((el) => { item[el.dataset.i] = el.type === "checkbox" ? el.checked : el.value; });
        return item;
      }).filter((i) => i.coin_id);
      return out;
    };
    this._markClean(read);
    const save = async () => (await this._ws("save_submission", { submission: read(), submission_id: id })).submission_id;
    $("#sub-form").onsubmit = async (e) => {
      e.preventDefault();
      try { await save(); dlg.close(); this._toast("Saved"); this._load(); } catch (err) { this._toast(err.message, true); }
    };
    $("#apply")?.addEventListener("click", async () => {
      try {
        await save();
        const r = await this._ws("apply_submission", { submission_id: id });
        dlg.close();
        this._toast(r.updated ? `Updated ${r.updated} coin${r.updated === 1 ? "" : "s"}` : "Nothing new to copy. Add the grades first.");
        this._load();
      } catch (err) { this._toast(err.message, true); }
    });
    $("#sdel")?.addEventListener("click", async () => {
      if (!confirm("Delete this submission? The coins stay in the catalog.")) return;
      try {
        await this._ws("delete_submission", { submission_id: id });
      } catch (err) { this._toast(`It wasn't deleted: ${err.message || err}`, true); return; }
      dlg.close(); this._load();
    });
  }

  // ---------- slab label scan ----------

  _startScan() {
    const input = this.shadowRoot.querySelector("#dlg #scanfile");
    if (input) { input.value = ""; input.click(); }
  }

  async _scanPhoto(file) {
    if (!file) return;
    this._lookupBox(`<div class="muted">Reading the label…</div>`);
    let found;
    try {
      const { readLabelPhoto } = await import(new URL("scan.js" + new URL(import.meta.url).search, import.meta.url).href);
      found = await readLabelPhoto(file);
    } catch (err) {
      this._lookupBox(`<div class="error">Could not read the photo: ${esc(err.message || err)}</div>`);
      return;
    }
    if (!found || !found.cert) {
      this._lookupBox(`<div class="error">${found ? `The code says "${esc(found.raw.slice(0, 80))}", but no cert number was found in it.` : "No barcode or QR code found."} Try again closer, with the label flat and in good light, or type the cert number.</div>`);
      return;
    }
    // A plain number from an older holder's barcode says nothing about the grader.
    // When the item is already set to NGC, keep it NGC and write the cert the way NGC prints it.
    if (!found.service && this._readForm().grading_service === "NGC") {
      const cert = ngcCert(found.cert);
      if (cert) found = { ...found, cert, service: "NGC", guessed: true };
    }
    this._setField("slabbed", true);
    this._setField("cert_number", found.cert);
    this._setField("barcode", found.raw);
    if (found.service) this._setField("grading_service", found.service);
    this._refreshNgc();
    const check = found.guessed ? ` This older label's barcode was read as cert ${esc(found.cert)}; check it matches the number printed on the label.` : "";
    this._lookupBox(`<div class="info">Read cert ${esc(found.cert)}${found.service ? ` (${esc(found.service)})` : ""}.${check}${found.service === "NGC" ? " Use Verify on NGC to check it on NGC's site." : ""}</div>`);
    if (!this._data.sources.pcgs) return;
    if (found.service === "NGC") {
      // PCGS's barcode lookup also takes NGC holders; there is no cert fallback for them.
      this._lookupBox(`<div class="muted">Asking PCGS CoinFacts about this NGC holder…</div>`);
      try {
        const r = await this._ws("pcgs_barcode", { barcode: found.raw.trim(), service: "NGC" });
        this._fillFromPcgs(r);
        this._lookupBox(`<div class="info">Read NGC cert ${esc(found.cert)} and found the coin in PCGS CoinFacts. Check the fields, then save.${check}</div>`);
      } catch (err) {
        this._lookupBox(`<div class="error">Read NGC cert ${esc(found.cert)}, but PCGS CoinFacts didn't find it: ${esc(err.message)}. You can fill in the rest by hand, or use Verify on NGC.${check}</div>`);
      }
      return;
    }
    if (found.service !== "PCGS") return;
    if (!found.guessed) { this._pcgsCert(); return; }
    // Older labels: send the barcode itself to PCGS, with the guessed cert as a backup.
    this._lookupBox(`<div class="muted">Asking PCGS about this barcode…</div>`);
    try {
      const r = await this._ws("pcgs_barcode", { barcode: found.raw.replace(/\D/g, ""), cert: found.cert, service: "PCGS" });
      this._fillFromPcgs(r);
      const how = r.looked_up_by === "barcode" ? "by its barcode" : `by cert ${esc(found.cert)} (PCGS didn't answer for the barcode, so check that number against the label)`;
      this._lookupBox(`<div class="info">Found this coin at PCGS ${how}. Check the fields, then save.</div>`);
    } catch (err) {
      this._lookupBox(`<div class="error">${esc(err.message)}. The cert number ${esc(found.cert)} is a guess from the barcode; check it against the label.</div>`);
    }
  }

  // ---------- package barcode ----------

  _startPackageScan() {
    const input = this.shadowRoot.querySelector("#dlg #pkgfile");
    if (input) { input.value = ""; input.click(); }
  }

  async _scanPackagePhoto(file) {
    if (!file) return;
    this._lookupBox(`<div class="muted">Reading the barcode…</div>`);
    let found;
    try {
      const { readPackagePhoto } = await import(new URL("scan.js" + new URL(import.meta.url).search, import.meta.url).href);
      found = await readPackagePhoto(file);
    } catch (err) {
      this._lookupBox(`<div class="error">Could not read the photo: ${esc(err.message || err)}</div>`);
      return;
    }
    if (!found) {
      this._lookupBox(`<div class="error">No UPC or EAN barcode found. Try again with the barcode flat, filling more of the photo, in good light. Or type the numbers under the bars into Package barcode.</div>`);
      return;
    }
    this._packageLookup(found.code, found.upcE);
  }

  // Fill a field only if it is still empty (or, for the item type, still "Coin").
  _fillIfEmpty(key, value) {
    const el = this.shadowRoot.querySelector(`#dlg [data-key="${key}"]`);
    if (!el || value === null || value === undefined || value === "") return false;
    if (el.dataset.multi || el.dataset.link || el.disabled) return false;
    if (key === "item_type") {
      if (el.value && el.value !== "Coin" && el.value !== "Other set") return false;
      el.value = value;
      el.classList.add("filled");
      el.dispatchEvent(new Event("change"));
      return true;
    }
    if (key === "title") {
      if (el.value && !/^\d{4} .*Set$/.test(el.value)) return false;
    } else if (el.type === "checkbox") {
      if (el.checked || !value) return false;
    } else if (el.value !== "" && !(key === "country" && el.value === "United States")) {
      return false;
    }
    this._setField(key, value);
    return true;
  }

  async _packageLookup(text, upcE) {
    this._lookupBox(`<div class="muted">Looking up barcode ${esc(text)}…</div>`);
    let r;
    try {
      r = await this._ws("package_lookup", { barcode: String(text), upc_e: !!upcE });
    } catch (err) {
      this._setField("package_barcode", text);
      this._lookupBox(`<div class="error">${esc(err.message)}</div>`);
      return;
    }
    const fields = r.fields || {};
    // The item type first: it shows or hides the Mint set section.
    if (fields.item_type) this._fillIfEmpty("item_type", fields.item_type);
    Object.entries(fields).forEach(([k, v]) => { if (k !== "item_type" && k !== "package_barcode") this._fillIfEmpty(k, v); });
    this._setField("package_barcode", r.barcode);
    const code = esc(r.barcode);
    if (r.source === "catalog") {
      const have = r.have ? ` You have ${r.have} in the catalog now.` : "";
      this._lookupBox(`<div class="info">Barcode ${code} is “${esc(r.known_title || "an item you saved before")}”. I copied its details from your catalog.${have} Price, date bought, grade and photos are left for you.</div>`);
      return;
    }
    if (r.lookup_off) {
      this._lookupBox(`<div class="info">Barcode ${code} is new to your catalog. Online lookups are off in the settings, so fill in the details and save; the app will know this barcode next time.</div>`);
      return;
    }
    if (!r.found) {
      this._lookupBox(`<div class="info">UPCitemdb doesn't know barcode ${code}. Fill in the details and save, and the app will know this barcode next time.</div>`);
      return;
    }
    const images = r.images || [];
    this._pkgPhoto = images.length && !this._editing?.id ? { barcode: r.barcode, index: 0, use: true } : null;
    const pic = this._pkgPhoto ? `
      <div class="row gap pkgpic"><img src="${esc(images[0])}" alt="" referrerpolicy="no-referrer">
        <label class="check"><input type="checkbox" id="pkg-use-photo" checked> Save this picture with the item (as Front of package for a set, Extra for a coin)</label></div>` : "";
    this._lookupBox(`<div class="info">UPCitemdb lists barcode ${code} as “${esc(r.package_title)}”${r.brand ? ` (${esc(r.brand)})` : ""}. Sellers write these names, so I only filled in what it clearly says. Check the fields, then save.${pic}
      <div class="small muted">Package details from UPCitemdb.com.</div></div>`);
    this.shadowRoot.querySelector("#dlg #pkg-use-photo")?.addEventListener("change", (e) => { if (this._pkgPhoto) this._pkgPhoto.use = e.target.checked; });
    this.shadowRoot.querySelector("#dlg .pkgpic img")?.addEventListener("error", (e) => e.target.remove());
  }

  // ---------- set dialog ----------

  _openSet(id) {
    const s = id ? this._data.sets.find((x) => x.id === id) : { name: "", target: "", notes: "" };
    const dlg = this.shadowRoot.querySelector("#dlg");
    dlg.innerHTML = `<form method="dialog" id="set-form">
      <h2>${id ? "Edit goal" : "New goal"}</h2>
      <div id="lookup"></div>
      <div class="grid">
        <label class="wide"><span>Name *</span><input id="s_name" value="${esc(s.name)}" required></label>
        <label><span>Coins needed to finish</span><input id="s_target" type="number" min="0" value="${esc(s.target)}"></label>
        <label class="wide"><span>Notes</span><textarea id="s_notes" rows="2">${esc(s.notes)}</textarea></label>
      </div>
      <div class="row gap actions">${id ? `<button type="button" id="sdel" class="danger">Delete goal</button>` : ""}<span class="spacer"></span>
        <button type="button" id="scancel">Close</button><button type="submit" class="primary">Save</button></div>
    </form>`;
    if (!dlg.open) dlg.showModal();
    this._markClean(() => ["#s_name", "#s_target", "#s_notes"].map((q) => dlg.querySelector(q)?.value));
    dlg.querySelector("#scancel").onclick = () => this._closeDlg();
    dlg.querySelector("#sdel")?.addEventListener("click", async () => {
      if (!confirm("Delete this goal? Its coins stay in the catalog.")) return;
      try {
        await this._ws("delete_set", { set_id: id });
      } catch (err) { this._toast(`The goal wasn't deleted: ${err.message || err}`, true); return; }
      dlg.close(); this._load();
    });
    dlg.querySelector("#set-form").onsubmit = async (e) => {
      e.preventDefault();
      const target = dlg.querySelector("#s_target").value;
      try {
        await this._ws("save_set", { set_id: id, name: dlg.querySelector("#s_name").value, target: target === "" ? null : Number(target), notes: dlg.querySelector("#s_notes").value });
      } catch (err) { this._toast(`The goal wasn't saved: ${err.message || err}`, true); return; }
      dlg.close(); this._load();
    };
  }
}

const STYLE = `
  :host { display:block; color: var(--primary-text-color); background: var(--primary-background-color); min-height:100vh; font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, sans-serif)); -webkit-font-smoothing: var(--ha-font-smoothing, antialiased); }
  /* Home Assistant's own top bar: 56px high, its header colors, 20px title. */
  .top { display:flex; align-items:center; gap:12px; padding: 0 12px 0 16px; height: var(--header-height, 56px); box-sizing:border-box; color: var(--app-header-text-color, #fff);
    background: var(--app-header-background-color, var(--primary-color)); border-bottom: 2px solid #d4af37; }
  .top .logo { width:36px; height:36px; flex:none; border-radius:50%; }
  .top h1 { font-size: 20px; font-weight: 400; margin:0; min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .top.narrow { gap:6px; padding: 0 4px; }
  .top.narrow .logo { width:32px; height:32px; }
  .top button.icon { width:40px; height:40px; padding:0; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; flex:none; font-size: 20px; }
  .top button.icon:hover { background: rgba(255,255,255,.12); }
  h1 { font-size: 20px; font-weight: 400; margin:0; }
  h2 { font-size: 20px; font-weight: 500; margin: 0 0 8px; }
  h3 { margin: 16px 0 4px; }
  .spacer { flex:1; }
  .row { display:flex; align-items:center; }
  .gap { gap: 8px; } .wrap { flex-wrap: wrap; }
  .pad { padding: 8px 16px; }
  .muted { color: var(--secondary-text-color); } .small { font-size: 12px; }
  button { font: inherit; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); padding: 6px 12px; cursor: pointer; }
  .top button { background: transparent; color: inherit; border-color: rgba(255,255,255,.5); }
  button.primary { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  button.danger { color: var(--error-color); border-color: var(--error-color); }
  button.icon { border: none; background: transparent; font-size: 18px; padding: 4px 8px; display:inline-flex; align-items:center; justify-content:center; }
  button.icon ha-icon { --mdc-icon-size: 24px; }
  button:focus-visible, tr[tabindex]:focus-visible, .set[tabindex]:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  tr[tabindex]:focus-visible { outline-offset: -2px; }
  .cards { display:flex; flex-wrap:wrap; gap: 12px; padding: 16px; }
  .card { background: var(--card-background-color); border-radius: 12px; padding: 12px 16px; min-width: 140px; box-shadow: var(--ha-card-box-shadow, 0 1px 2px rgba(0,0,0,.15)); }
  .card .k { font-size: 12px; color: var(--secondary-text-color); } .card .v { font-size: 22px; margin-top: 2px; }
  .up { color: var(--success-color, #2e7d32); } .down { color: var(--error-color); }
  .note, .error, .info { margin: 0 16px 8px; padding: 8px 12px; border-radius: 8px; font-size: 13px; }
  .note { background: var(--secondary-background-color); }
  .ai-review { border: 1px solid var(--primary-color); border-radius: 8px; padding: 10px 12px; margin: 8px 0; }
  .ai-review p { margin: 4px 0 8px; }
  .ai-list { list-style: none; padding: 0; margin: 4px 0 8px; display: grid; gap: 4px; }
  .ai-list label.check { align-items: flex-start; }
  .ai-text { white-space: normal; padding: 6px 0; }
  .gaps .gaprow { display: flex; gap: 12px; align-items: flex-start; }
  .gaps .gaprow .grow { flex: 1; min-width: 0; }
  .gaps h3 { margin-top: 18px; }
  .ownuse { padding: 8px 12px; border-radius: 8px; border-left: 4px solid var(--warning-color, #ffa600); }
  .error { background: rgba(219,68,55,.12); color: var(--error-color); margin: 8px 0; }
  .info { background: var(--secondary-background-color); margin: 8px 0; }
  .pkgpic { margin-top: 8px; align-items: center; }
  .pkgpic img { width: 72px; height: 72px; object-fit: contain; background: #fff; border-radius: 6px; }
  .tabs { display:flex; gap: 4px; padding: 0 16px; border-bottom: 1px solid var(--divider-color); overflow-x:auto; }
  .tab { border: none; border-bottom: 2px solid transparent; border-radius: 0; background: transparent; padding: 10px 12px; white-space:nowrap; }
  .tab.on { border-bottom-color: var(--primary-color); color: var(--primary-color); }
  .bar { display:flex; gap: 8px; padding: 12px 16px; }
  input, select, textarea { font: inherit; padding: 6px 8px; border: 1px solid var(--divider-color); border-radius: 6px; background: var(--card-background-color); color: var(--primary-text-color); box-sizing: border-box; width: 100%; }
  #search { max-width: 360px; flex: 1 1 200px; }
  .tablewrap { overflow-x:auto; padding: 0 16px 24px; }
  table { border-collapse: collapse; width: 100%; background: var(--card-background-color); border-radius: 8px; overflow: hidden; }
  th, td { text-align:left; padding: 8px 10px; border-bottom: 1px solid var(--divider-color); font-size: 14px; white-space: nowrap; }
  th { cursor:pointer; font-weight: 500; color: var(--secondary-text-color); user-select: none; }
  th button.sort { border: none; background: transparent; padding: 0; font: inherit; font-weight: 500; color: inherit; display:inline-flex; align-items:center; gap: 2px; }
  th button.sort ha-icon { --mdc-icon-size: 16px; }
  td.title { white-space: normal; min-width: 200px; }
  td.title .tcell { display:flex; align-items:center; gap: 8px; }
  tbody tr { cursor: pointer; } tbody tr:hover { background: var(--secondary-background-color); }
  .thumb { width: 32px; height: 32px; border-radius: 50%; object-fit: cover; flex: none; background: var(--secondary-background-color); display:inline-block; }
  .src { font-size: 10px; margin-left: 4px; padding: 1px 4px; border-radius: 4px; background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .set { background: var(--card-background-color); border-radius: 10px; padding: 12px 16px; margin: 0 16px 10px; cursor: pointer; }
  .progress { height: 8px; background: var(--secondary-background-color); border-radius: 4px; margin: 8px 0 4px; overflow:hidden; }
  .progress div { height: 100%; background: var(--primary-color); }
  dialog { --dlg-pad: 20px; border: none; border-radius: 16px; padding: var(--dlg-pad); width: min(860px, 96vw); max-height: 92vh; overflow: auto; background: var(--card-background-color); color: var(--primary-text-color); }
  /* Save stays in view at the bottom of an item window while you scroll. */
  .savebar { position: sticky; bottom: calc(-1 * var(--dlg-pad)); z-index: 2; background: var(--card-background-color); margin: 12px calc(-1 * var(--dlg-pad)) calc(-1 * var(--dlg-pad)); padding: 10px var(--dlg-pad) calc(10px + env(safe-area-inset-bottom, 0px)); border-top: 1px solid var(--divider-color); flex-wrap: wrap; }
  @media (max-width: 600px) {
    #dlg { --dlg-pad: 12px; width: 100vw; max-width: 100vw; height: 100dvh; max-height: 100dvh; margin: 0; border-radius: 0; box-sizing: border-box; }
    #dlg h2 { font-size: 18px; }
    #dlg .grid { grid-template-columns: 1fr 1fr; gap: 8px 10px; }
    #dlg .savebar button { flex: 1 1 auto; }
    #dlg .savebar .spacer { display: none; }
  }
  /* The coin window's Look up menu. */
  .tools { margin: 6px 0; display:flex; gap: 8px; align-items: center; }
  details.menu { position: relative; border: none; padding: 0; }
  details.menu > summary { list-style: none; display:inline-flex; align-items:center; gap: 6px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color); padding: 6px 12px; font-weight: 400; }
  details.menu > summary::-webkit-details-marker { display: none; }
  details.menu > summary::after { content: "▾"; font-size: 12px; color: var(--secondary-text-color); }
  details.menu > summary ha-icon { --mdc-icon-size: 18px; }
  details.menu[open] > summary { border-color: var(--primary-color); }
  .menu-list { position: absolute; z-index: 5; top: calc(100% + 4px); left: 0; min-width: 260px; max-width: min(340px, 86vw); background: var(--card-background-color); border: 1px solid var(--divider-color); border-radius: 10px; box-shadow: 0 6px 20px rgba(0,0,0,.25); padding: 4px; display:flex; flex-direction: column; }
  .menu-list button { border: none; text-align: left; padding: 9px 12px; border-radius: 6px; display:flex; flex-direction: column; gap: 1px; background: transparent; }
  .menu-list button:hover, .menu-list button:focus-visible { background: var(--secondary-background-color); }
  .menu-list small { color: var(--secondary-text-color); font-size: 12px; }
  dialog::backdrop { background: rgba(0,0,0,.45); }
  .photo img[data-photo] { cursor: zoom-in; }
  #zoom { width: 96vw; max-width: 96vw; height: 94vh; max-height: 94vh; padding: 12px; display: none; flex-direction: column; gap: 8px; }
  #zoom[open] { display: flex; }
  #zoom::backdrop { background: rgba(0,0,0,.8); }
  .zoom-bar { display:flex; align-items:center; gap:10px; text-transform: capitalize; }
  .zoom-bar .small { text-transform: none; }
  .zoom-body { flex: 1; min-height: 0; overflow: hidden; display:flex; align-items:center; justify-content:center; background: #000; border-radius: 10px; }
  .zoom-body img { max-width: 100%; max-height: 100%; object-fit: contain; cursor: zoom-in; }
  #zoom.actual .zoom-body { overflow: auto; display:block; }
  #zoom.actual .zoom-body img { max-width: none; max-height: none; cursor: zoom-out; }
  details { border-top: 1px solid var(--divider-color); padding: 8px 0; }
  summary { cursor:pointer; font-weight: 500; padding: 4px 0; }
  .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 10px 14px; padding: 8px 0; }
  label { display:flex; flex-direction:column; gap: 4px; font-size: 12px; color: var(--secondary-text-color); }
  label > *:not(span) { color: var(--primary-text-color); font-size: 14px; }
  label.wide { grid-column: 1 / -1; }
  label.check { flex-direction: row; align-items:center; gap: 8px; } label.check input { width:auto; }
  .filled { outline: 2px solid var(--primary-color); }
  .valueline { margin-bottom: 6px; }
  .actions { margin-top: 12px; }
  /* Filters, the line above the list, and phone rows. */
  .bar.wrap { flex-wrap: wrap; align-items: center; }
  .filters { display:flex; flex-wrap: wrap; gap: 8px 12px; padding: 0 16px 8px; }
  .filters label { min-width: 150px; flex: 0 1 190px; }
  .filters[hidden] { display: none; }
  .listinfo { padding: 0 16px 8px; min-height: 0; }
  .listinfo:empty { display: none; }
  .tag { display:inline-block; font-size: 11px; line-height: 16px; margin-left: 6px; padding: 0 6px; border-radius: 8px; background: var(--secondary-background-color); color: var(--secondary-text-color); vertical-align: middle; white-space: nowrap; }
  .tag.sold { color: var(--error-color); }
  .tag.for_trade { color: var(--primary-color); }
  .more { padding: 4px 16px 24px; text-align: center; }
  .psort { display:flex; align-items:flex-end; gap: 8px; padding: 0 16px 8px; }
  .psort label { flex: 1; }
  .psort button { height: 34px; display:inline-flex; align-items:center; }
  .plist { list-style: none; margin: 0 12px 24px; padding: 0; background: var(--card-background-color); border-radius: 12px; overflow: hidden; }
  .prow { display:flex; align-items:center; gap: 10px; padding: 10px 12px; border-bottom: 1px solid var(--divider-color); cursor: pointer; min-height: 48px; box-sizing: border-box; }
  .prow:last-child { border-bottom: none; }
  .prow:active, .prow:hover { background: var(--secondary-background-color); }
  .prow:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
  .prow .thumb { width: 40px; height: 40px; }
  .pmain { flex: 1; min-width: 0; }
  .pt { font-size: 15px; line-height: 1.3; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow-wrap: anywhere; }
  .pval { text-align: right; flex: none; }
  .pv { font-size: 15px; font-weight: 500; white-space: nowrap; }
  .cards.phone { display:grid; grid-template-columns: repeat(3, 1fr); gap: 8px; padding: 12px 12px 6px; }
  .cards.phone .card { min-width: 0; padding: 8px 10px; border-radius: 10px; }
  .cards.phone .card .v { font-size: 17px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cards.phone .card .small { font-size: 11px; }
  .more-cards { border: none; padding: 0 12px 6px; }
  .more-cards > summary { font-weight: 400; font-size: 13px; color: var(--primary-color); padding: 2px 4px; }
  .more-cards .cards { padding: 8px 0 4px; gap: 8px; }
  .tabs.phone { flex-wrap: wrap; overflow: visible; padding: 0 8px; gap: 0 2px; }
  .tabs.phone .tab { padding: 10px 9px; font-size: 14px; }
  /* Report check: items with no value of your own. */
  .ownvals { background: var(--card-background-color); border-radius: 12px; padding: 4px 16px 12px; margin: 16px 0 8px; border-left: 4px solid var(--warning-color, #ffa600); }
  .ownvals h3 { margin: 10px 0 2px; }
  .ownlist { list-style: none; padding: 0; margin: 8px 0; }
  .ownlist li { display:flex; flex-wrap: wrap; align-items:center; gap: 6px 12px; padding: 8px 0; border-top: 1px solid var(--divider-color); }
  .own-name { flex: 1 1 220px; min-width: 0; }
  .own-set { display:flex; gap: 6px; align-items:center; flex: 0 1 330px; }
  .own-set select { width: 110px; flex: none; }
  .own-set input { width: 100px; flex: 1; }
  p.ok { color: var(--success-color, #2e7d32); display:flex; align-items:center; gap: 6px; margin: 12px 0; }
  p.ok ha-icon { --mdc-icon-size: 18px; }
  .photos { display:grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px; }
  .photo img, .photo .empty { width: 100%; aspect-ratio: 1; object-fit: contain; border-radius: 8px; background: var(--secondary-background-color); display:flex; align-items:center; justify-content:center; color: var(--secondary-text-color); font-size: 12px; }
  .photo input { font-size: 11px; margin-top: 4px; }
  .photo[data-drop] { border-radius: 10px; outline: 2px dashed transparent; outline-offset: 2px; }
  .photo.dropping { outline-color: var(--primary-color); background: var(--secondary-background-color); }
  .photo .empty { text-align: center; }
  .result { display:flex; align-items:center; gap: 8px; padding: 4px 0; } .result img { width: 36px; height: 36px; object-fit: contain; } .result span { flex: 1; }
  img.np { width: 72px; height: 72px; object-fit: contain; }
  table.mini { width: auto; margin: 6px 0; } table.mini td, table.mini th { padding: 4px 8px; font-size: 13px; }
  a { color: var(--primary-color); }
  .grow { flex: 1; margin: 0; }
  button.range { padding: 4px 10px; } button.range.on { background: var(--primary-color); color: var(--text-primary-color, #fff); border-color: var(--primary-color); }
  .chart { background: var(--card-background-color); border-radius: 12px; padding: 12px; margin: 8px 0; }
  .chart svg { width: 100%; height: auto; display: block; }
  .chart .gridline { stroke: var(--divider-color); stroke-width: 1; }
  .chart .axis { fill: var(--secondary-text-color); font-size: 12px; }
  .chart path { fill: none; stroke-width: 2.5; stroke-linejoin: round; }
  .chart path.value { stroke: #d4af37; } .chart path.cost { stroke: var(--secondary-text-color); stroke-dasharray: 6 4; stroke-width: 1.5; }
  .key { display:inline-block; width: 18px; height: 0; vertical-align: middle; margin-right: 6px; border-top: 3px solid #d4af37; }
  .key.cost { border-top: 2px dashed var(--secondary-text-color); }
  .multi { display:flex; flex-wrap: wrap; gap: 6px; }
  .chip { flex-direction: row; align-items: center; gap: 6px; padding: 4px 10px; border: 1px solid var(--divider-color); border-radius: 16px; color: var(--primary-text-color); font-size: 13px; }
  .chip input { width: auto; margin: 0; }
  .pcgs { font-size: 14px; line-height: 1.4; color: var(--secondary-text-color); padding: 10px 16px 16px; }
  #dlg .pcgs { padding: 6px 0; }
  .update { display:flex; align-items:center; gap:12px; flex-wrap:wrap; margin: 8px 16px; padding: 10px 14px; border-radius: 8px; border-left: 4px solid var(--primary-color); background: var(--secondary-background-color); }
  .update span { flex: 1; min-width: 200px; }
  .metals a { color: var(--primary-color); }
  .pcgs a { color: var(--primary-color); }
  .ngc { margin: 6px 0; display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .pcgslogo { height: 20px; vertical-align: middle; margin-right: 8px; }
  .restore-opts { display:flex; flex-direction:column; gap: 6px; margin: 6px 0 10px; }
  .restore-opts input { width:auto; }
  .subitem { border: 1px solid var(--divider-color); border-radius: 10px; padding: 8px 12px; margin: 8px 0; }
  .help { max-width: 860px; padding: 12px 16px 32px; line-height: 1.5; }
  .help > h2 { margin-bottom: 2px; }
  .help > .info { margin: 8px 0; }
  #help-search { max-width: 360px; margin: 6px 0 4px; }
  .help-toc { display:flex; flex-wrap:wrap; gap: 6px; margin: 10px 0 14px; }
  .help-toc button { padding: 4px 12px; border-radius: 16px; font-size: 13px; }
  .help details.topic { border: none; background: var(--card-background-color); border-radius: 12px; padding: 4px 16px; margin: 0 0 10px; box-shadow: var(--ha-card-box-shadow, 0 1px 2px rgba(0,0,0,.15)); scroll-margin-top: 12px; }
  .help details.topic > summary { font-size: 16px; padding: 10px 0; }
  .help details.topic[open] > summary { border-bottom: 1px solid var(--divider-color); margin-bottom: 4px; }
  .topic-body { font-size: 14px; padding-bottom: 10px; overflow-wrap: anywhere; }
  .topic-body h4 { margin: 14px 0 2px; font-size: 14px; font-weight: 500; }
  .topic-body p { margin: 6px 0; }
  .topic-body ul, .topic-body ol { margin: 6px 0; padding-left: 22px; }
  .topic-body li { margin: 3px 0; }
  .topic-body code { font-size: 13px; background: var(--secondary-background-color); padding: 1px 5px; border-radius: 4px; }
  .topic-body .tip { background: var(--secondary-background-color); border-left: 3px solid #d4af37; padding: 6px 10px; border-radius: 6px; }
  .topic-body dt { font-weight: 500; margin-top: 10px; }
  .topic-body dd { margin: 2px 0 0 0; color: var(--secondary-text-color); }

`;

customElements.define("coin-catalog-panel", CoinCatalogPanel);
