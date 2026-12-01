/* Energy Bill card — legge gli attributi di sensor.*_bolletta_finale_stimata */
class EnergyBillCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) {
      throw new Error("Imposta 'entity' (sensore Bolletta finale stimata)");
    }
    this._config = { title: "Bolletta stimata", ...config };
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 6;
  }

  static getStubConfig() {
    return { entity: "sensor.energy_bill_bolletta_finale_stimata" };
  }

  _eur(v) {
    return new Intl.NumberFormat("it-IT", {
      style: "currency",
      currency: "EUR",
    }).format(Number(v) || 0);
  }

  _num(v, d = 1) {
    return new Intl.NumberFormat("it-IT", {
      maximumFractionDigits: d,
    }).format(Number(v) || 0);
  }

  _date(iso) {
    return new Intl.DateTimeFormat("it-IT", {
      day: "numeric",
      month: "short",
    }).format(new Date(iso));
  }

  _render() {
    if (!this._config || !this._hass || !this.shadowRoot) return;
    const stateObj = this._hass.states[this._config.entity];
    if (!stateObj) {
      this.shadowRoot.innerHTML = `<ha-card><div style="padding:16px">Entità non trovata: ${this._config.entity}</div></ha-card>`;
      return;
    }
    const a = stateObj.attributes;
    const so = a.bill_so_far || {};
    const fc = a.bill_forecast || a.dettaglio || {};
    const progress = a.cycle_days
      ? Math.min(100, (a.days_elapsed / a.cycle_days) * 100)
      : 0;
    const rows = [
      ["Energia", fc.energy],
      ["Rete e oneri", fc.network],
      ["Quota fissa", fc.fixed],
      ["Quota potenza", fc.power],
      ["Accise", fc.excise],
      ["IVA", fc.vat],
    ]
      .map(
        ([n, v]) =>
          `<div class="row"><span>${n}</span><span>${this._eur(v)}</span></div>`,
      )
      .join("");
    const puns = Object.entries(a.pun_source || {})
      .map(([m, s]) => `${m}: ${s}`)
      .join(" · ");

    this.shadowRoot.innerHTML = `
      <style>
        ha-card { padding: 16px; }
        h2 { margin: 0 0 4px; font-size: 1.1em; font-weight: 500; }
        .sub { color: var(--secondary-text-color); font-size: .85em; }
        .big { font-size: 2.2em; font-weight: 600; margin: 8px 0 0; }
        .caption { color: var(--secondary-text-color); font-size: .85em; }
        .bar { height: 8px; border-radius: 4px; margin: 14px 0 4px;
               background: var(--divider-color); overflow: hidden; }
        .bar > div { height: 100%; width: ${progress}%;
                     background: var(--primary-color); }
        .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px;
                margin: 14px 0; }
        .tile { padding: 10px; border-radius: 10px;
                background: var(--secondary-background-color); }
        .tile b { display: block; font-size: 1.15em; }
        .row { display: flex; justify-content: space-between;
               padding: 3px 0; font-size: .92em; }
        details { margin-top: 8px; }
        summary { cursor: pointer; color: var(--secondary-text-color); }
        .foot { margin-top: 10px; font-size: .75em;
                color: var(--secondary-text-color); }
      </style>
      <ha-card>
        <h2>${this._config.title}</h2>
        <div class="sub">Ciclo ${this._date(a.cycle_start)} – ${this._date(a.cycle_end)} · ${this._num(a.days_remaining, 0)} giorni rimanenti</div>
        <div class="big">${this._eur(fc.total)}</div>
        <div class="caption">Previsione a fine ciclo (${this._num(fc.kwh, 0)} kWh)</div>
        <div class="bar"><div></div></div>
        <div class="grid">
          <div class="tile"><span class="caption">Finora</span>
            <b>${this._eur(so.total)}</b>
            <span class="caption">${this._num(a.kwh)} kWh dalla rete</span></div>
          <div class="tile"><span class="caption">Risparmio FV</span>
            <b>${this._eur(a.solar_saving)}</b>
            <span class="caption">${this._num(a.solar_percent, 0)}% da solare</span></div>
        </div>
        <details>
          <summary>Dettaglio previsione</summary>
          ${rows}
          <div class="row"><span>Prezzo energia medio</span><span>${this._num(fc.avg_price * 1000, 1)} m€/kWh</span></div>
        </details>
        <div class="foot">PUN: ${puns || "—"} · calibrazione ×${this._num(a.calibration, 3)}</div>
      </ha-card>`;
  }
}

if (!customElements.get("energy-bill-card")) {
  customElements.define("energy-bill-card", EnergyBillCard);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "energy-bill-card",
  name: "Energy Bill",
  description: "Stima della bolletta elettrica del ciclo in corso",
});
