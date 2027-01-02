/* Capteur Watch : carte Lovelace intégrée (licence MIT). */
(() => {
const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icon = (name) => `<ha-icon icon="mdi:${name}"></ha-icon>`;
const BAD = new Set(["unknown", "unavailable", "", undefined, null]);

class CapteurWatchCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._ids = {};
    this._sig = "";
    this.shadowRoot.addEventListener("click", (ev) => this._click(ev));
  }

  static getStubConfig() { return {}; }
  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "device", selector: { device: { integration: "capteur_watch" } } },
      ],
    };
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._sig = "";
    if (this._hass) {
      this._map();
      this._refresh();
    }
  }
  getCardSize() { return 5; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  set hass(hass) {
    const first = !this._hass || this._hass.entities !== hass.entities;
    this._hass = hass;
    if (first) this._map();
    this._refresh();
  }

  get fr() { return (this._hass?.language || "fr").toLowerCase().startsWith("fr"); }
  t(k) {
    const T = {
      missing: ["Aucune entrée Capteur Watch trouvée.", "No Capteur Watch entry found."],
      title: ["Capteur Watch", "Capteur Watch"],
      ok: ["Tous les capteurs répondent", "All sensors responding"],
      pending: ["Première vérification en attente…", "Waiting for first check…"],
      issues: ["problème(s) détecté(s)", "issue(s) detected"],
      watched: ["surveillés", "watched"],
      silent: ["Muets", "Silent"],
      stateless: ["Indisponibles", "Unavailable"],
      battery: ["Piles faibles", "Low battery"],
      details: ["Appareils à vérifier", "Devices to check"],
      none: ["Aucun capteur muet ni pile faible.", "No silent sensor or low battery."],
      more: ["autres", "more"],
      check: ["Vérifier maintenant", "Check now"],
      checking: ["Vérification lancée", "Check triggered"],
      checkError: ["Vérification impossible", "Check failed"],
    };
    return T[k]?.[this.fr ? 0 : 1] ?? k;
  }

  _map() {
    const all = Object.values(this._hass.entities || {}).filter((e) => e.platform === "capteur_watch");
    const device = this._config.device || all.find((e) => e.translation_key === "silent")?.device_id;
    this._all = device ? all.filter((e) => e.device_id === device) : all;
    this._ids = {};
    for (const e of this._all) {
      const key = `${e.entity_id.split(".")[0]}.${e.translation_key}`;
      if (!(key in this._ids)) this._ids[key] = e.entity_id;
    }
  }

  st(k) { return this._hass.states[this._ids[k]]; }
  num(k) { const s = this.st(k); const v = s && !BAD.has(s.state) ? parseInt(s.state, 10) : null; return Number.isFinite(v) ? v : null; }
  attr(k, a) { return this.st(k)?.attributes?.[a]; }

  _click(ev) {
    const el = ev.composedPath().find((n) => n.dataset && (n.dataset.act || n.dataset.more));
    if (!el) return;
    if (el.dataset.more) {
      this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: el.dataset.more } }));
      return;
    }
    if (el.dataset.act === "check" && this._ids["button.check_now"]) {
      Promise.resolve(
        this._hass.callService("button", "press", {}, { entity_id: this._ids["button.check_now"] })
      ).then(
        () => {
          this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: { message: this.t("checking") } }));
        },
        (err) => {
          const message = err?.message || this.t("checkError");
          this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: { message } }));
        }
      );
    }
  }

  _refresh() {
    if (!this._hass) return;
    const sig = this._all?.map((e) => { const s = this._hass.states[e.entity_id]; return s ? s.state + s.last_updated : ""; }).join("|") + this._hass.language;
    if (sig === this._sig) return;
    this._sig = sig;
    if (!this._all?.length) {
      this.shadowRoot.innerHTML = `<ha-card><div style="padding:24px;text-align:center;color:var(--secondary-text-color)">${esc(this.t("missing"))}</div></ha-card>`;
      return;
    }
    const silentRaw = this.num("sensor.silent");
    const statelessRaw = this.num("sensor.stateless");
    const batteryRaw = this.num("sensor.low_battery");
    const watched = this.num("sensor.watched");
    const pending = silentRaw === null && statelessRaw === null && batteryRaw === null && watched === null;
    const silent = silentRaw ?? 0;
    const stateless = statelessRaw ?? 0;
    const battery = batteryRaw ?? 0;
    const totalIssues = silent + stateless + battery;
    const items = [];
    for (const [key, badge, ic, tone] of [
      ["sensor.silent", this.t("silent"), "broadcast-off", "bad"],
      ["sensor.stateless", this.t("stateless"), "alert-circle-outline", "bad"],
      ["sensor.low_battery", this.t("battery"), "battery-alert", "warn"],
    ]) {
      const devices = this.attr(key, "devices") || [];
      const names = this.attr(key, "names") || [];
      const fallbackEntity = this._ids[key];
      if (Array.isArray(devices) && devices.length) {
        for (const d of devices) {
          const baseName = d.name || d.entity_id || "?";
          const label = d.area ? `${baseName} (${d.area})` : baseName;
          const tag = key === "sensor.low_battery" && Number.isFinite(d.battery) ? `${Math.round(d.battery)} %` : badge;
          items.push({ name: label, entity: d.entity_id || fallbackEntity, badge: tag, ic, tone });
        }
      } else if (Array.isArray(names)) {
        for (const n of names) items.push({ name: n, entity: fallbackEntity, badge, ic, tone });
      }
    }
    const heroBg = pending
      ? "linear-gradient(135deg,#5c4d7d,#3b5bdb)"
      : totalIssues > 0
        ? "linear-gradient(135deg,#c92a2a,#7a2f9e)"
        : "linear-gradient(135deg,#7a2f9e,#2b8a3e)";
    const heroIcon = pending ? "timer-sand" : totalIssues > 0 ? "radar" : "shield-check";
    const heroSub = pending
      ? esc(this.t("pending"))
      : totalIssues > 0
        ? `${totalIssues} ${esc(this.t("issues"))}`
        : esc(this.t("ok"));
    const tile = (ic, val, lbl, k, tone) => {
      const id = this._ids[k];
      return `<${id ? `button data-more="${esc(id)}"` : "div"} class="tile ${tone}">${icon(ic)}<b>${val}</b><small>${esc(lbl)}</small></${id ? "button" : "div"}>`;
    };
    const btnCheck = this._ids["button.check_now"]
      ? `<button class="btn" data-act="check">${icon("refresh")}<span>${esc(this.t("check"))}</span></button>`
      : "";
    const extra = items.length > 8 ? `<div class="more">+${items.length - 8} ${esc(this.t("more"))}</div>` : "";
    const body = pending
      ? `<div style="font-size:13.5px;color:var(--secondary-text-color)">${esc(this.t("pending"))}</div>`
      : items.length
        ? `<div class="h">${esc(this.t("details"))}</div><div class="list">${items.slice(0, 8).map((it) => `<button class="item" data-more="${esc(it.entity || "")}">${icon(it.ic)}<b>${esc(it.name)}</b><span class="tag ${it.tone}">${esc(it.badge)}</span></button>`).join("")}</div>${extra}`
        : `<div style="font-size:13.5px;color:var(--secondary-text-color)">${esc(this.t("none"))}</div>`;
    this.shadowRoot.innerHTML = `<style>
      :host{display:block}*{box-sizing:border-box}
      ha-card{container-type:inline-size;overflow:hidden;padding:0;color:var(--primary-text-color)}
      button{font:inherit;color:inherit;border:0;background:none;padding:0;cursor:pointer;text-align:inherit}
      .hero{padding:18px;color:#fff;background:${heroBg};display:flex;align-items:center;gap:12px}
      .grow{flex:1;min-width:0}.name{font-size:19px;font-weight:700}.sub{font-size:13px;opacity:.9;margin-top:2px}
      .pill{padding:6px 11px;border-radius:99px;background:rgba(255,255,255,.2);font-size:13px;font-weight:600;white-space:nowrap}
      .in{padding:16px;display:flex;flex-direction:column;gap:12px}
      .tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
      .tile{display:flex;flex-direction:column;gap:3px;padding:12px;border-radius:16px;background:var(--secondary-background-color,rgba(127,127,127,.1))}
      .tile b{font-size:20px;font-weight:700}.tile small{font-size:12px;color:var(--secondary-text-color)}
      .tile.good ha-icon{color:var(--success-color,#2e9d57)}.tile.warn ha-icon{color:var(--warning-color,#c77700)}.tile.bad ha-icon{color:var(--error-color,#d33)}.tile.muted ha-icon{color:var(--secondary-text-color)}
      .h{font-size:14.5px;font-weight:700}.list{display:flex;flex-direction:column}
      .item{display:flex;align-items:center;gap:10px;padding:9px 0;width:100%}.item+.item{border-top:1px solid var(--divider-color,rgba(127,127,127,.2))}
      .item b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:14px}
      .tag{font-size:12px;font-weight:600;padding:3px 9px;border-radius:99px;background:var(--secondary-background-color,rgba(127,127,127,.14));white-space:nowrap}
      .tag.bad{color:var(--error-color,#d33)}.tag.warn{color:var(--warning-color,#c77700)}
      .more{font-size:12.5px;color:var(--secondary-text-color);text-align:right}
      .btn{min-height:44px;width:100%;display:flex;align-items:center;justify-content:center;gap:8px;padding:8px 12px;border-radius:14px;font-size:14px;font-weight:650;background:var(--secondary-background-color,rgba(127,127,127,.12))}
      @container (max-width:340px){.hero{padding:14px}.in{padding:12px}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
    </style><ha-card>
      <div class="hero"><ha-icon icon="mdi:${heroIcon}" style="--mdc-icon-size:36px"></ha-icon>
        <div class="grow"><div class="name">${esc(this._config.title || this.t("title"))}</div><div class="sub">${heroSub}</div></div>
        ${watched != null ? `<span class="pill">${watched} ${esc(this.t("watched"))}</span>` : ""}</div>
      <div class="in">
        <div class="tiles">
          ${tile("broadcast-off", pending ? "—" : silent, this.t("silent"), "sensor.silent", pending ? "muted" : silent > 0 ? "bad" : "good")}
          ${tile("alert-circle-outline", pending ? "—" : stateless, this.t("stateless"), "sensor.stateless", pending ? "muted" : stateless > 0 ? "bad" : "good")}
          ${tile("battery-alert", pending ? "—" : battery, this.t("battery"), "sensor.low_battery", pending ? "muted" : battery > 0 ? "warn" : "good")}
        </div>
        ${body}
        ${btnCheck}
      </div></ha-card>`;
  }
}

if (!customElements.get("capteur-watch-card")) customElements.define("capteur-watch-card", CapteurWatchCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "capteur-watch-card")) {
  window.customCards.push({
    type: "capteur-watch-card",
    name: "Capteur Watch",
    description: "Capteurs muets, indisponibles et piles faibles.",
    preview: true,
    documentationURL: "https://github.com/Dujonkev/capteur-watch",
  });
}
})();
