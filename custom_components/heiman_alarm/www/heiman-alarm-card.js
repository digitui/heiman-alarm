/*
 * Heiman Linked Alarms card
 *
 * DISCLAIMER: NOT A SAFETY DEVICE. FOR EDUCATIONAL PURPOSES ONLY. USE AT YOUR OWN RISK.
 * Do not rely on this to protect life or property. It is not a substitute for certified,
 * interlinked smoke/CO alarms. Provided "as is" without warranty of any kind.
 *
 * Shows every linked alarm group and every detector in it, with battery,
 * status, and Silence / Test / Linking controls.
 *
 *   type: custom:heiman-alarm-card
 *   title: Smoke alarms        # optional
 *   groups:                    # optional - defaults to every group found
 *     - binary_sensor.smoke_alarms
 *   show_battery: true         # optional
 *   show_sounders: true        # optional
 *   confirm_test: true         # optional - ask before sounding a test
 */

const CARD_VERSION = "1.0.2";

const STATUS = {
  alarm: { label: "ALARM", color: "var(--error-color, #db4437)", icon: "mdi:fire-alert" },
  silenced: { label: "Silenced", color: "var(--warning-color, #ffa600)", icon: "mdi:volume-off" },
  testing: { label: "Testing", color: "var(--info-color, #039be5)", icon: "mdi:bullhorn-variant" },
  disabled: { label: "Linking off", color: "var(--disabled-text-color, #9e9e9e)", icon: "mdi:link-variant-off" },
  ok: { label: "All clear", color: "var(--success-color, #43a047)", icon: "mdi:shield-check" },
};

const DETECTOR_ICONS = {
  smoke: "mdi:smoke-detector-variant",
  carbon_monoxide: "mdi:molecule-co",
  gas: "mdi:gas-cylinder",
  heat: "mdi:thermometer-alert",
  moisture: "mdi:water-alert",
};

const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function relTime(iso) {
  if (!iso) return "";
  const secs = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
  if (secs < 60) return "just now";
  const mins = Math.round(secs / 60);
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 48) return `${hrs} h ago`;
  return `${Math.round(hrs / 24)} d ago`;
}

class HeimanAlarmCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._sig = "";
  }

  setConfig(config) {
    this._config = {
      title: "Alarms",
      show_battery: true,
      show_sounders: true,
      confirm_test: true,
      ...config,
    };
    this._sig = "";
    if (this._hass) this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const sig = this._signature();
    if (sig !== this._sig) {
      this._sig = sig;
      this._render();
    }
  }

  getCardSize() {
    return 2 + this._groups().reduce((n, g) => n + (g.attributes.trigger_entities || []).length, 0);
  }

  static getStubConfig() {
    return { title: "Alarms" };
  }

  // ------------------------------------------------------------------ data
  _groups() {
    const hass = this._hass;
    if (!hass) return [];
    if (this._config.groups && this._config.groups.length) {
      return this._config.groups.map((id) => hass.states[id]).filter(Boolean);
    }
    return Object.values(hass.states)
      .filter((s) => s.entity_id.startsWith("binary_sensor.") && s.attributes.heiman_alarm_group)
      .sort((a, b) => (a.attributes.friendly_name || "").localeCompare(b.attributes.friendly_name || ""));
  }

  _deviceEntities(entityId) {
    const hass = this._hass;
    const ent = hass.entities && hass.entities[entityId];
    if (!ent || !ent.device_id) return [];
    return Object.entries(hass.entities)
      .filter(([, e]) => e.device_id === ent.device_id)
      .map(([id, e]) => ({ ...e, entity_id: e.entity_id || id }));
  }

  _deviceName(entityId) {
    const hass = this._hass;
    const ent = hass.entities && hass.entities[entityId];
    const dev = ent && ent.device_id && hass.devices && hass.devices[ent.device_id];
    if (dev) return dev.name_by_user || dev.name;
    const st = hass.states[entityId];
    return (st && st.attributes.friendly_name) || entityId;
  }

  _area(entityId) {
    const hass = this._hass;
    const ent = hass.entities && hass.entities[entityId];
    if (!ent) return "";
    let areaId = ent.area_id;
    if (!areaId && ent.device_id && hass.devices && hass.devices[ent.device_id]) {
      areaId = hass.devices[ent.device_id].area_id;
    }
    return (areaId && hass.areas && hass.areas[areaId] && hass.areas[areaId].name) || "";
  }

  _battery(entityId) {
    const hass = this._hass;
    let pct = null;
    let low = false;
    for (const e of this._deviceEntities(entityId)) {
      const st = hass.states[e.entity_id];
      if (!st || st.attributes.device_class !== "battery") continue;
      if (e.entity_id.startsWith("sensor.")) {
        const v = parseFloat(st.state);
        if (!isNaN(v)) pct = v;
      } else if (e.entity_id.startsWith("binary_sensor.") && st.state === "on") {
        low = true;
      }
    }
    if (pct !== null && pct <= 20) low = true;
    return { pct, low };
  }

  _groupSwitch(groupEntityId) {
    const hass = this._hass;
    return this._deviceEntities(groupEntityId)
      .map((e) => e.entity_id)
      .find((id) => id.startsWith("switch."));
  }

  _signature() {
    const hass = this._hass;
    if (!hass || !this._config) return "";
    const parts = [];
    for (const g of this._groups()) {
      parts.push(g.entity_id, g.state, g.last_updated);
      const sw = this._groupSwitch(g.entity_id);
      if (sw && hass.states[sw]) parts.push(hass.states[sw].state);
      for (const id of [...(g.attributes.trigger_entities || []), ...(g.attributes.siren_entities || [])]) {
        const st = hass.states[id];
        parts.push(id, st ? st.state + st.last_changed : "missing");
        if (this._config.show_battery) {
          for (const e of this._deviceEntities(id)) {
            const bs = hass.states[e.entity_id];
            if (bs && bs.attributes.device_class === "battery") parts.push(bs.state);
          }
        }
      }
    }
    // re-render once a minute so "x min ago" stays fresh
    parts.push(Math.floor(Date.now() / 60000));
    return parts.join("|");
  }

  _groupStatus(g) {
    const a = g.attributes;
    const sw = this._groupSwitch(g.entity_id);
    const enabled = sw && this._hass.states[sw] ? this._hass.states[sw].state === "on" : a.linking_enabled !== false;
    if (g.state === "on") return a.silenced ? "silenced" : "alarm";
    if (a.testing) return "testing";
    if (!enabled) return "disabled";
    return "ok";
  }

  // ---------------------------------------------------------------- render
  _render() {
    if (!this._hass || !this._config) return;
    const groups = this._groups();
    const cfg = this._config;

    let body;
    if (!groups.length) {
      body = `<div class="empty">
        <ha-icon icon="mdi:smoke-detector-variant-off"></ha-icon>
        <div>No linked alarm groups yet.<br/>Add one under <b>Settings &rarr; Devices &amp; services &rarr; Add integration &rarr; Heiman Linked Alarms</b>.</div>
      </div>`;
    } else {
      body = groups.map((g) => this._renderGroup(g)).join("");
    }

    const anyAlarm = groups.some((g) => g.state === "on" && !g.attributes.silenced);

    this.shadowRoot.innerHTML = `
      <style>${HeimanAlarmCard.styles}</style>
      <ha-card class="${anyAlarm ? "alarming" : ""}">
        ${cfg.title ? `<h1 class="card-header">${esc(cfg.title)}</h1>` : ""}
        <div class="content">${body}</div>
      </ha-card>`;

    this.shadowRoot.querySelectorAll("[data-more]").forEach((el) =>
      el.addEventListener("click", () => this._moreInfo(el.dataset.more))
    );
    this.shadowRoot.querySelectorAll("[data-action]").forEach((el) =>
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._action(el.dataset.action, el.dataset.entry, el.dataset.switch);
      })
    );
  }

  _renderGroup(g) {
    const hass = this._hass;
    const cfg = this._config;
    const a = g.attributes;
    const status = this._groupStatus(g);
    const S = STATUS[status];
    const sw = this._groupSwitch(g.entity_id);
    const enabled = status !== "disabled";
    const triggered = new Set(a.triggered_by || []);

    const rows = (a.trigger_entities || [])
      .map((id) => {
        const st = hass.states[id];
        const unavailable = !st || st.state === "unavailable" || st.state === "unknown";
        const on = st && st.state === "on";
        const dc = st && st.attributes.device_class;
        const icon = on ? "mdi:fire-alert" : DETECTOR_ICONS[dc] || "mdi:smoke-detector-variant";
        const state = unavailable ? "Offline" : on ? (dc === "carbon_monoxide" ? "CO detected" : dc === "gas" ? "Gas detected" : "Smoke detected") : "Clear";
        const cls = unavailable ? "offline" : on ? "on" : "clear";
        const area = this._area(id);
        let batt = "";
        if (cfg.show_battery) {
          const b = this._battery(id);
          if (b.pct !== null || b.low) {
            const bIcon = b.low ? "mdi:battery-alert-variant-outline" : b.pct >= 80 ? "mdi:battery" : b.pct >= 50 ? "mdi:battery-60" : "mdi:battery-30";
            batt = `<span class="batt ${b.low ? "low" : ""}" title="Battery"><ha-icon icon="${bIcon}"></ha-icon>${b.pct !== null ? Math.round(b.pct) + "%" : "Low"}</span>`;
          }
        }
        return `
          <div class="row ${cls} ${triggered.has(id) && a.last_source === id ? "source" : ""}" data-more="${esc(id)}">
            <ha-icon class="dicon" icon="${icon}"></ha-icon>
            <div class="info">
              <div class="name">${esc(this._deviceName(id))}</div>
              <div class="sub">${esc(area)}${area && st ? " &middot; " : ""}${st ? esc(relTime(st.last_changed)) : "entity missing"}</div>
            </div>
            ${batt}
            <span class="state ${cls}">${state}</span>
          </div>`;
      })
      .join("");

    let sounders = "";
    if (cfg.show_sounders) {
      const chips = [
        ...(a.siren_entities || []).map((id) => {
          const st = hass.states[id];
          const on = st && st.state === "on";
          const off = !st || st.state === "unavailable";
          return `<span class="chip ${on ? "on" : ""} ${off ? "offline" : ""}" data-more="${esc(id)}"><ha-icon icon="${on ? "mdi:bullhorn" : "mdi:bullhorn-outline"}"></ha-icon>${esc(this._deviceName(id))}</span>`;
        }),
        ...(a.z2m_devices || []).map(
          (n) => `<span class="chip ${a.sounding ? "on" : ""}"><ha-icon icon="${a.sounding ? "mdi:bullhorn" : "mdi:bullhorn-outline"}"></ha-icon>${esc(n)}</span>`
        ),
      ];
      if (chips.length) sounders = `<div class="sounders"><span class="label">Sounders</span>${chips.join("")}</div>`;
    }

    const lastTrig = a.last_triggered
      ? `<div class="last">Last triggered ${esc(relTime(a.last_triggered))}${a.last_source ? " by " + esc(this._deviceName(a.last_source)) : ""}</div>`
      : "";

    return `
      <div class="group ${status}">
        <div class="ghead" data-more="${esc(g.entity_id)}">
          <div class="badge" style="background:${S.color}"><ha-icon icon="${S.icon}"></ha-icon></div>
          <div class="gtitle">
            <div class="gname">${esc(a.friendly_name || g.entity_id)}</div>
            <div class="gstatus" style="color:${S.color}">${S.label}${a.sounding && status !== "testing" ? " &middot; sounding" : ""}</div>
          </div>
          ${sw ? `<button class="link ${enabled ? "on" : ""}" data-action="toggle" data-switch="${esc(sw)}" title="${enabled ? "Linking enabled - click to disable" : "Linking disabled - click to enable"}"><ha-icon icon="${enabled ? "mdi:link-variant" : "mdi:link-variant-off"}"></ha-icon></button>` : ""}
        </div>
        <div class="rows">${rows || '<div class="none">No detectors in this group</div>'}</div>
        ${sounders}
        ${lastTrig}
        <div class="actions">
          <button class="btn silence ${status === "alarm" || a.sounding ? "primary" : ""}" data-action="silence" data-entry="${esc(a.entry_id)}"><ha-icon icon="mdi:volume-off"></ha-icon>Silence</button>
          <button class="btn" data-action="test" data-entry="${esc(a.entry_id)}" ${status === "alarm" ? "disabled" : ""}><ha-icon icon="mdi:bullhorn-variant"></ha-icon>Test</button>
        </div>
      </div>`;
  }

  // --------------------------------------------------------------- actions
  _action(action, entryId, switchId) {
    const hass = this._hass;
    if (action === "toggle" && switchId) {
      hass.callService("switch", "toggle", { entity_id: switchId });
    } else if (action === "silence") {
      hass.callService("heiman_alarm", "silence", { entry_id: entryId });
    } else if (action === "test") {
      if (this._config.confirm_test && !window.confirm("Sound every linked alarm in this group for a few seconds?")) return;
      hass.callService("heiman_alarm", "test", { entry_id: entryId });
    }
  }

  _moreInfo(entityId) {
    this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
  }

  static get styles() {
    return `
      ha-card { overflow: hidden; transition: box-shadow .3s; }
      ha-card.alarming { box-shadow: 0 0 0 2px var(--error-color, #db4437); animation: glow 1.2s ease-in-out infinite; }
      @keyframes glow { 50% { box-shadow: 0 0 0 4px rgba(219,68,55,.35); } }
      .card-header { padding: 16px 16px 4px; margin: 0; font-size: var(--ha-card-header-font-size, 24px); font-weight: 400; }
      .content { padding: 8px 16px 16px; display: flex; flex-direction: column; gap: 16px; }
      .empty { display: flex; gap: 12px; align-items: center; color: var(--secondary-text-color); }
      .group { border: 1px solid var(--divider-color); border-radius: 12px; overflow: hidden; }
      .group.alarm { border-color: var(--error-color, #db4437); }
      .ghead { display: flex; align-items: center; gap: 12px; padding: 12px; cursor: pointer; }
      .group.alarm .ghead { background: rgba(219,68,55,.12); }
      .badge { width: 40px; height: 40px; border-radius: 50%; display: grid; place-items: center; color: #fff; flex: none; }
      .group.alarm .badge { animation: pulse 1s ease-in-out infinite; }
      @keyframes pulse { 50% { transform: scale(1.12); } }
      .gtitle { flex: 1; min-width: 0; }
      .gname { font-weight: 500; font-size: 1.05em; }
      .gstatus { font-size: .85em; font-weight: 500; text-transform: uppercase; letter-spacing: .04em; }
      .link { background: none; border: 1px solid var(--divider-color); border-radius: 50%; width: 36px; height: 36px; cursor: pointer; color: var(--disabled-text-color); display: grid; place-items: center; }
      .link.on { color: var(--primary-color); border-color: var(--primary-color); }
      .rows { display: flex; flex-direction: column; }
      .row { display: flex; align-items: center; gap: 12px; padding: 8px 12px; border-top: 1px solid var(--divider-color); cursor: pointer; }
      .row:hover { background: var(--secondary-background-color); }
      .row.on { background: rgba(219,68,55,.10); }
      .row.source .name::after { content: " (first)"; color: var(--error-color, #db4437); font-size: .85em; }
      .dicon { color: var(--state-icon-color, var(--paper-item-icon-color)); flex: none; }
      .row.on .dicon { color: var(--error-color, #db4437); animation: pulse 1s ease-in-out infinite; }
      .row.offline .dicon { color: var(--disabled-text-color); }
      .info { flex: 1; min-width: 0; }
      .name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .sub { font-size: .8em; color: var(--secondary-text-color); }
      .batt { display: inline-flex; align-items: center; gap: 2px; font-size: .85em; color: var(--secondary-text-color); --mdc-icon-size: 18px; }
      .batt.low { color: var(--warning-color, #ffa600); font-weight: 500; }
      .state { font-size: .8em; font-weight: 600; padding: 3px 10px; border-radius: 12px; white-space: nowrap; }
      .state.clear { background: rgba(67,160,71,.15); color: var(--success-color, #43a047); }
      .state.on { background: var(--error-color, #db4437); color: #fff; }
      .state.offline { background: var(--secondary-background-color); color: var(--disabled-text-color); }
      .none { padding: 12px; color: var(--secondary-text-color); border-top: 1px solid var(--divider-color); }
      .sounders { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 8px 12px; border-top: 1px solid var(--divider-color); }
      .sounders .label { font-size: .8em; color: var(--secondary-text-color); margin-right: 4px; }
      .chip { display: inline-flex; align-items: center; gap: 4px; font-size: .8em; padding: 2px 8px; border-radius: 12px; background: var(--secondary-background-color); cursor: pointer; --mdc-icon-size: 16px; }
      .chip.on { background: var(--error-color, #db4437); color: #fff; }
      .chip.offline { opacity: .5; }
      .last { font-size: .8em; color: var(--secondary-text-color); padding: 0 12px 4px; }
      .actions { display: flex; gap: 8px; padding: 8px 12px 12px; }
      .btn { flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 8px; border-radius: 8px; border: 1px solid var(--divider-color); background: none; color: var(--primary-text-color); font: inherit; cursor: pointer; --mdc-icon-size: 18px; }
      .btn:hover:not([disabled]) { background: var(--secondary-background-color); }
      .btn[disabled] { opacity: .4; cursor: not-allowed; }
      .btn.primary { background: var(--error-color, #db4437); border-color: var(--error-color, #db4437); color: #fff; font-weight: 600; }
    `;
  }
}

if (!customElements.get("heiman-alarm-card")) {
  customElements.define("heiman-alarm-card", HeimanAlarmCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "heiman-alarm-card",
    name: "Heiman Linked Alarms",
    description: "Shows every linked alarm and detector, with Silence and Test buttons.",
    preview: true,
  });
  console.info(`%c HEIMAN-ALARM-CARD %c v${CARD_VERSION} `, "background:#db4437;color:#fff", "");
}
