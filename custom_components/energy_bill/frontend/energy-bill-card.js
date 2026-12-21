/* Energy Bill card
 * Vista "Periodo": consumi fotovoltaico/rete di un periodo qualsiasi.
 * Vista "Cicli": ciclo in corso con previsione e storico delle bollette.
 * Config: entity = sensor.energy_bill_bolletta_finale_stimata
 */
const DAY_MS = 86400000;

class EnergyBillCard extends HTMLElement {
  setConfig(config) {
    if (!config.entity) {
      throw new Error(
        "Imposta 'entity' (sensor.energy_bill_bolletta_finale_stimata)",
      );
    }
    this._config = {
      title: "Consumo energetico",
      default_period: "day",
      unit: "kWh",
      ...config,
    };
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    this._tab = "period";
    this._period = this._config.default_period;
    this._cursor = this._today();
    this._cycleIdx = null;
    this._customStart = this._addDays(this._today(), -6);
    this._customEnd = this._today();
    this._summary = null;
    this._cycles = null;
    this._loading = false;
    this._error = null;
    this._req = 0;
    this._started = false;
    this._form = null;
    this._formError = null;
    this._confirmDel = null;
  }

  set hass(hass) {
    this._hass = hass;
    const st = hass.states[this._config?.entity];
    if (!this._started && this._config) {
      this._started = true;
      this._lastState = st;
      this._loadCycles();
      this._load();
      return;
    }
    if (st !== this._lastState) {
      this._lastState = st;
      this._render();
    }
  }

  getCardSize() {
    return 7;
  }

  static getConfigElement() {
    return document.createElement("energy-bill-card-editor");
  }

  static getStubConfig(hass) {
    const found = Object.entries(hass?.states || {}).find(
      ([id, st]) =>
        id.startsWith("sensor.") &&
        st.attributes?.cycle_start &&
        st.attributes?.bill_forecast,
    );
    return {
      entity: found ? found[0] : "sensor.energy_bill_bolletta_finale_stimata",
    };
  }

  // ----------------------------------------------------------------- date
  _today() {
    const d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), d.getDate());
  }
  _addDays(d, n) {
    return new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
  }
  _key(d) {
    const m = String(d.getMonth() + 1).padStart(2, "0");
    const day = String(d.getDate()).padStart(2, "0");
    return `${d.getFullYear()}-${m}-${day}`;
  }
  _fromKey(s) {
    const [y, m, d] = String(s).split("-").map(Number);
    return new Date(y, m - 1, d);
  }
  _label(d) {
    return new Intl.DateTimeFormat("it-IT", {
      day: "numeric",
      month: "short",
      year: "numeric",
    }).format(d);
  }
  _short(d) {
    return new Intl.DateTimeFormat("it-IT", {
      day: "numeric",
      month: "short",
    }).format(d);
  }
  _eur(v) {
    return new Intl.NumberFormat("it-IT", {
      style: "currency",
      currency: "EUR",
    }).format(Number(v) || 0);
  }
  _num(v, d = 1) {
    return new Intl.NumberFormat("it-IT", {
      minimumFractionDigits: d,
      maximumFractionDigits: d,
    }).format(Number(v) || 0);
  }
  _esc(v) {
    return String(v).replace(
      /[&<>"']/g,
      (c) =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" })[c],
    );
  }

  // --------------------------------------------------------------- cicli
  _attrs() {
    return this._hass?.states?.[this._config.entity]?.attributes || {};
  }

  _allCycles() {
    const a = this._attrs();
    const past = [...(this._cycles || [])].reverse().map((c) => ({
      start: this._fromKey(c.start),
      end: this._fromKey(c.end),
      info: c,
    }));
    if (a.cycle_start && a.cycle_end) {
      past.push({
        start: this._fromKey(a.cycle_start),
        end: this._fromKey(a.cycle_end),
        current: true,
      });
    }
    return past;
  }

  _range() {
    const c = this._cursor;
    switch (this._period) {
      case "week":
        return { start: this._addDays(c, -6), end: c };
      case "30days":
        return { start: this._addDays(c, -29), end: c };
      case "month":
        return {
          start: new Date(c.getFullYear(), c.getMonth(), 1),
          end: new Date(c.getFullYear(), c.getMonth() + 1, 0),
        };
      case "cycle": {
        const all = this._allCycles();
        if (!all.length) return { start: c, end: c };
        const i = Math.min(
          this._cycleIdx ?? all.length - 1,
          all.length - 1,
        );
        return { start: all[i].start, end: all[i].end, cycle: all[i] };
      }
      case "custom":
        return { start: this._customStart, end: this._customEnd };
      default:
        return { start: c, end: c };
    }
  }

  _shift(dir) {
    const c = this._cursor;
    switch (this._period) {
      case "day":
        this._cursor = this._addDays(c, dir);
        break;
      case "week":
        this._cursor = this._addDays(c, 7 * dir);
        break;
      case "30days":
        this._cursor = this._addDays(c, 30 * dir);
        break;
      case "month":
        this._cursor = new Date(c.getFullYear(), c.getMonth() + dir, 1);
        break;
      case "cycle": {
        const all = this._allCycles();
        const i = this._cycleIdx ?? all.length - 1;
        this._cycleIdx = Math.max(0, Math.min(all.length - 1, i + dir));
        break;
      }
      case "custom": {
        const len =
          Math.round((this._customEnd - this._customStart) / DAY_MS) + 1;
        this._customStart = this._addDays(this._customStart, len * dir);
        this._customEnd = this._addDays(this._customEnd, len * dir);
        break;
      }
    }
    this._load();
  }

  _canNext() {
    const today = this._today();
    if (this._period === "cycle") {
      const all = this._allCycles();
      return (this._cycleIdx ?? all.length - 1) < all.length - 1;
    }
    return this._range().end < today;
  }

  _canPrev() {
    if (this._period === "cycle") {
      return (this._cycleIdx ?? this._allCycles().length - 1) > 0;
    }
    return true;
  }

  _setPeriod(p) {
    this._period = p;
    this._cursor =
      p === "month"
        ? new Date(this._today().getFullYear(), this._today().getMonth(), 1)
        : this._today();
    this._cycleIdx = null;
    if (p === "custom") {
      this._customStart = this._addDays(this._today(), -6);
      this._customEnd = this._today();
    }
    this._load();
  }

  // ---------------------------------------------------------------- dati
  async _loadCycles() {
    try {
      const res = await this._hass.callWS({ type: "energy_bill/cycles" });
      this._cycles = res.cycles || [];
    } catch (err) {
      this._cycles = [];
    }
    this._render();
  }

  async _load() {
    if (!this._hass || !this._config) return;
    const req = ++this._req;
    const { start, end } = this._range();
    this._loading = true;
    this._error = null;
    this._render();
    try {
      const res = await this._hass.callWS({
        type: "energy_bill/summary",
        start: this._key(start),
        end: this._key(end),
      });
      if (req !== this._req) return;
      this._summary = res;
    } catch (err) {
      if (req !== this._req) return;
      this._summary = null;
      this._error = err?.message || "Impossibile leggere i dati";
    } finally {
      if (req === this._req) {
        this._loading = false;
        this._render();
      }
    }
  }

  // ------------------------------------------------------------- viste
  _periodView() {
    const range = this._range();
    const s = this._summary;
    const unit = this._esc(this._config.unit);
    const periods = [
      ["day", "Giorno"],
      ["week", "Ultima settimana"],
      ["month", "Mese"],
      ["30days", "Ultimi 30 giorni"],
      ["cycle", "Ciclo di fatturazione"],
      ["custom", "Personalizzato"],
    ];
    const nav =
      this._period === "custom"
        ? `<div class="custom">
             <label>Dal <input type="date" id="cs" value="${this._key(this._customStart)}" max="${this._key(this._today())}"></label>
             <label>Al <input type="date" id="ce" value="${this._key(this._customEnd)}" max="${this._key(this._today())}"></label>
           </div>`
        : `<button class="nav" id="prev" ${this._canPrev() ? "" : "disabled"} aria-label="Precedente">‹</button>
           <div class="range">${
             this._period === "day"
               ? `<input type="date" id="day" value="${this._key(this._cursor)}" max="${this._key(this._today())}">`
               : this._period === "cycle"
                 ? `${this._short(range.start)} – ${this._label(range.end)}`
                 : range.start.getTime() === range.end.getTime()
                   ? this._label(range.start)
                   : `${this._short(range.start)} – ${this._label(range.end)}`
           }</div>
           <button class="nav" id="next" ${this._canNext() ? "" : "disabled"} aria-label="Successivo">›</button>`;

    let body;
    if (this._loading && !s) {
      body = `<div class="msg">Caricamento…</div>`;
    } else if (this._error) {
      body = `<div class="msg err">${this._esc(this._error)} <button id="retry">Riprova</button></div>`;
    } else if (s) {
      const sp = Math.max(0, Math.min(100, s.solar_percent));
      body = `
        <div class="total">
          <div class="cap">Consumo totale</div>
          <div class="big">${this._num(s.total_kwh)} <span>${unit}</span></div>
          <div class="cap">Energia consumata nel periodo selezionato</div>
        </div>
        <div class="content ${this._loading ? "dim" : ""}">
          <div class="donut" style="--solar:${sp}%" role="img"
               aria-label="Fotovoltaico ${this._num(s.solar_percent, 1)}%">
            <div class="donut-in"><span class="cap">Fotovoltaico</span>
              <span class="dv">${this._num(s.solar_percent, 2)}%</span></div>
          </div>
          <div class="legend">
            <div class="li"><i class="dot solar"></i>
              <div><b>Fotovoltaico</b><span class="cap">${this._num(s.solar_percent, 2)}%</span></div>
              <strong>${this._num(s.solar_kwh)} <small>${unit}</small></strong></div>
            <div class="li"><i class="dot grid"></i>
              <div><b>Rete elettrica</b><span class="cap">${this._num(s.grid_percent, 2)}%</span></div>
              <strong>${this._num(s.grid_kwh)} <small>${unit}</small></strong></div>
          </div>
        </div>
        <div class="costs">
          <div class="row"><span>Costo energia prelevata (IVA incl.)</span><strong>${this._eur(s.variable_cost)}</strong></div>
          <div class="row"><span>Risparmio fotovoltaico</span><strong>${this._eur(s.solar_saving)}</strong></div>
          ${this._billRows(s)}
          ${this._cycleRows(range)}
        </div>`;
    } else {
      body = `<div class="msg">In attesa dei dati…</div>`;
    }

    return `
      <div class="head">
        <div class="nav-row">${nav}</div>
        <select id="period" aria-label="Periodo">
          ${periods
            .map(
              ([v, l]) =>
                `<option value="${v}" ${this._period === v ? "selected" : ""}>${l}</option>`,
            )
            .join("")}
        </select>
      </div>${body}`;
  }

  _billRows(s) {
    const b = s.bill;
    if (!b) return "";
    const lines = [
      ["Energia", b.energy],
      ["Rete e oneri", b.network],
      ["Quota fissa", b.fixed],
      ["Quota potenza", b.power],
      ["Accise", b.excise],
      ["IVA", b.vat],
    ]
      .map(
        ([n, v]) =>
          `<div class="row sub"><span>${n}</span><span>${this._eur(v)}</span></div>`,
      )
      .join("");
    return `
      <details class="bill">
        <summary><span>Bolletta se il periodo finisse qui (${s.days} gg)</span>
          <strong>${this._eur(b.total)}</strong></summary>
        ${lines}
      </details>`;
  }

  _cycleRows(range) {
    const a = this._attrs();
    const c = range.cycle;
    if (!c) return "";
    if (c.current) {
      return `
        <div class="row"><span>Bolletta stimata finora</span><strong>${this._eur(a.bill_so_far?.total)}</strong></div>
        <div class="row"><span>Bolletta finale stimata</span><strong>${this._eur(a.bill_forecast?.total)}</strong></div>`;
    }
    const i = c.info;
    return `<div class="row"><span>Bolletta reale (${this._num(i.kwh_billed, 0)} kWh)</span><strong>${this._eur(i.amount)}</strong></div>`;
  }

  _cyclesView() {
    const a = this._attrs();
    const so = a.bill_so_far || {};
    const fc = a.bill_forecast || {};
    const progress = a.cycle_days
      ? Math.min(100, (a.days_elapsed / a.cycle_days) * 100)
      : 0;
    const detail = [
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
    const past = this._cycles || [];
    const max = Math.max(1, ...past.map((c) => c.amount), fc.total || 0);
    const admin = !!this._hass?.user?.is_admin;
    const rows = past.length
      ? past
          .map((c, i) => {
            const confirming = this._confirmDel === c.id;
            const actions = !admin
              ? ""
              : confirming
                ? `<div class="cyc-actions"><span>Eliminare questa bolletta?</span>
                     <button data-act="del-yes" data-id="${c.id}" class="danger">Sì, elimina</button>
                     <button data-act="del-no">Annulla</button></div>`
                : `<div class="cyc-actions">
                     <button data-act="edit" data-id="${c.id}">Modifica</button>
                     <button data-act="del" data-id="${c.id}">Elimina</button></div>`;
            return `
        <div class="cyc" data-i="${past.length - 1 - i}" role="button" tabindex="0">
          <div class="cyc-top"><span>${this._short(this._fromKey(c.start))} – ${this._label(this._fromKey(c.end))}</span>
            <strong>${this._eur(c.amount)}</strong></div>
          <div class="cyc-bar"><div style="width:${(c.amount / max) * 100}%"></div></div>
          <div class="cyc-meta">${this._num(c.kwh_billed, 0)} kWh · ${this._num(c.solar_percent, 0)}% solare${
            c.eur_per_kwh ? ` · ${this._num(c.eur_per_kwh * 100, 1)} c€/kWh` : ""
          }</div>
          ${actions}
        </div>`;
          })
          .join("")
      : `<div class="msg">Nessuna bolletta registrata.${admin ? " Aggiungila con il pulsante qui sopra." : ""}</div>`;
    const toolbar = !admin
      ? ""
      : this._form
        ? this._formView()
        : `<button class="primary" id="bill-add">+ Aggiungi bolletta</button>`;

    return `
      <div class="cur">
        <div class="cap">Ciclo in corso · ${a.cycle_start ? this._short(this._fromKey(a.cycle_start)) : ""} – ${a.cycle_end ? this._label(this._fromKey(a.cycle_end)) : ""} · ${this._num(a.days_remaining, 0)} giorni rimanenti</div>
        <div class="big">${this._eur(fc.total)}</div>
        <div class="cap">Previsione a fine ciclo (${this._num(fc.kwh, 0)} kWh)</div>
        <div class="bar"><div style="width:${progress}%"></div></div>
        <div class="tiles">
          <div class="tile"><span class="cap">Finora</span><b>${this._eur(so.total)}</b><span class="cap">${this._num(a.kwh)} kWh dalla rete</span></div>
          <div class="tile"><span class="cap">Risparmio FV</span><b>${this._eur(a.solar_saving)}</b><span class="cap">${this._num(a.solar_percent, 0)}% da solare</span></div>
        </div>
        <details><summary>Dettaglio previsione</summary>${detail}</details>
      </div>
      <div class="h3row"><h3>Cicli precedenti</h3>${this._form ? "" : toolbar}</div>
      ${this._form ? toolbar : ""}
      ${!this._form && this._formError ? `<div class="msg err">${this._esc(this._formError)}</div>` : ""}
      <div class="cycles">${rows}</div>`;
  }

  _formView() {
    const f = this._form;
    return `
      <form class="bill-form" id="bill-form">
        <h4>${f.id ? "Modifica bolletta" : "Nuova bolletta"}</h4>
        <div class="fields">
          <label>Dal <input type="date" name="start" value="${this._esc(f.start)}" required></label>
          <label>Al <input type="date" name="end" value="${this._esc(f.end)}" required></label>
          <label>kWh fatturati <input type="number" name="kwh" step="any" min="0" value="${this._esc(f.kwh)}" required></label>
          <label>Totale da pagare (€) <input type="number" name="amount" step="any" min="0" value="${this._esc(f.amount)}" required></label>
        </div>
        ${this._formError ? `<div class="msg err">${this._esc(this._formError)}</div>` : ""}
        <div class="form-actions">
          <button type="button" id="bill-cancel">Annulla</button>
          <button type="submit" class="primary">Salva</button>
        </div>
      </form>`;
  }

  _syncForm() {
    const form = this.shadowRoot?.querySelector("#bill-form");
    if (!form || !this._form) return;
    for (const name of ["start", "end", "kwh", "amount"]) {
      const el = form.elements[name];
      if (el) this._form[name] = el.value;
    }
  }

  _openForm(cycle) {
    const last = (this._cycles || [])[0];
    this._formError = null;
    this._confirmDel = null;
    this._form = cycle
      ? {
          id: cycle.id,
          start: cycle.start,
          end: cycle.end,
          kwh: String(cycle.kwh_billed),
          amount: String(cycle.amount),
        }
      : {
          id: null,
          start: last ? this._key(this._addDays(this._fromKey(last.end), 1)) : "",
          end: "",
          kwh: "",
          amount: "",
        };
    this._render();
  }

  async _saveForm() {
    this._syncForm();
    const f = this._form;
    const kwh = Number(f.kwh);
    const amount = Number(f.amount);
    if (!f.start || !f.end || f.kwh === "" || f.amount === "") {
      this._formError = "Compila tutti i campi";
      this._render();
      return;
    }
    if (f.end < f.start) {
      this._formError = "La data di fine precede l'inizio";
      this._render();
      return;
    }
    try {
      await this._hass.callWS({
        type: f.id ? "energy_bill/update_bill" : "energy_bill/add_bill",
        ...(f.id ? { bill_id: f.id } : {}),
        start: f.start,
        end: f.end,
        kwh,
        amount,
      });
      this._form = null;
      this._formError = null;
      await this._loadCycles();
      this._load();
    } catch (err) {
      this._formError = err?.message || "Salvataggio non riuscito";
      this._render();
    }
  }

  async _deleteBill(id) {
    try {
      await this._hass.callWS({ type: "energy_bill/delete_bill", bill_id: id });
      this._confirmDel = null;
      await this._loadCycles();
      this._load();
    } catch (err) {
      this._confirmDel = null;
      this._formError = err?.message || "Eliminazione non riuscita";
      this._render();
    }
  }

  // -------------------------------------------------------------- render
  _render() {
    if (!this._config || !this.shadowRoot) return;
    this._syncForm();
    const title = this._esc(this._config.title);
    const body =
      this._tab === "period" ? this._periodView() : this._cyclesView();
    this.shadowRoot.innerHTML = `
      <style>${EnergyBillCard.styles}</style>
      <ha-card><div class="card">
        <div class="title">${title}</div>
        <div class="tabs">
          <button data-tab="period" class="${this._tab === "period" ? "on" : ""}">Periodo</button>
          <button data-tab="cycles" class="${this._tab === "cycles" ? "on" : ""}">Cicli</button>
        </div>
        ${body}
      </div></ha-card>`;
    this._bind();
  }

  _bind() {
    const $ = (s) => this.shadowRoot.querySelector(s);
    this.shadowRoot.querySelectorAll(".tabs button").forEach((b) =>
      b.addEventListener("click", () => {
        this._tab = b.dataset.tab;
        if (this._tab === "cycles") this._loadCycles();
        else this._render();
      }),
    );
    $("#prev")?.addEventListener("click", () => this._shift(-1));
    $("#next")?.addEventListener("click", () => this._shift(1));
    $("#retry")?.addEventListener("click", () => this._load());
    $("#period")?.addEventListener("change", (e) =>
      this._setPeriod(e.target.value),
    );
    $("#day")?.addEventListener("change", (e) => {
      if (!e.target.value) return;
      const d = this._fromKey(e.target.value);
      this._cursor = d > this._today() ? this._today() : d;
      this._load();
    });
    const custom = () => {
      const s = $("#cs")?.value;
      const e = $("#ce")?.value;
      if (!s || !e) return;
      let a = this._fromKey(s);
      let b = this._fromKey(e);
      const t = this._today();
      if (b > t) b = t;
      if (a > b) a = b;
      this._customStart = a;
      this._customEnd = b;
      this._load();
    };
    $("#cs")?.addEventListener("change", custom);
    $("#ce")?.addEventListener("change", custom);
    this.shadowRoot.querySelectorAll(".cyc").forEach((row) =>
      row.addEventListener("click", (e) => {
        if (e.target.closest(".cyc-actions")) return;
        this._tab = "period";
        this._period = "cycle";
        this._cycleIdx = Number(row.dataset.i);
        this._load();
      }),
    );
    $("#bill-add")?.addEventListener("click", () => this._openForm(null));
    $("#bill-cancel")?.addEventListener("click", () => {
      this._form = null;
      this._formError = null;
      this._render();
    });
    $("#bill-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      this._saveForm();
    });
    this.shadowRoot.querySelectorAll("[data-act]").forEach((b) =>
      b.addEventListener("click", (e) => {
        e.stopPropagation();
        const id = b.dataset.id;
        const act = b.dataset.act;
        if (act === "edit") {
          this._openForm((this._cycles || []).find((c) => c.id === id));
        } else if (act === "del") {
          this._confirmDel = id;
          this._formError = null;
          this._render();
        } else if (act === "del-no") {
          this._confirmDel = null;
          this._render();
        } else if (act === "del-yes") {
          this._deleteBill(id);
        }
      }),
    );
  }
}

EnergyBillCard.styles = `
  :host { display: block; }
  .card { padding: 16px; }
  .title { text-align: center; font-size: 1.25em; font-weight: 600; margin-bottom: 10px; }
  .tabs { display: flex; gap: 6px; justify-content: center; margin-bottom: 12px; }
  .tabs button { border: 0; border-radius: 16px; padding: 6px 16px; cursor: pointer;
    background: var(--secondary-background-color); color: var(--secondary-text-color); font: inherit; }
  .tabs button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .head { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; align-items: center; }
  .nav-row, .custom { display: flex; align-items: center; gap: 6px; }
  .nav { width: 36px; height: 36px; border: 0; border-radius: 8px; cursor: pointer; font-size: 1.4em;
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .nav:disabled { opacity: .35; cursor: default; }
  .range { min-width: 120px; text-align: center; font-size: .9em; color: var(--secondary-text-color); }
  input[type=date], select { font: inherit; color: var(--primary-text-color);
    background: var(--secondary-background-color); border: 0; border-radius: 8px; padding: 8px; }
  .custom label { font-size: .85em; color: var(--secondary-text-color); display: flex; gap: 4px; align-items: center; }
  .total { text-align: center; margin: 18px 0 6px; }
  .cap { color: var(--secondary-text-color); font-size: .8em; }
  .big { font-size: 2.2em; font-weight: 600; }
  .big span { font-size: .45em; font-weight: 500; color: var(--secondary-text-color); }
  .content { display: flex; flex-wrap: wrap; gap: 20px; align-items: center; justify-content: center; margin: 16px 0; }
  .content.dim { opacity: .5; }
  .donut { width: 160px; height: 160px; border-radius: 50%; display: grid; place-items: center;
    background: conic-gradient(var(--success-color, #43a047) 0 var(--solar), var(--warning-color, #ff9800) var(--solar) 100%); }
  .donut-in { width: 118px; height: 118px; border-radius: 50%; background: var(--card-background-color);
    display: flex; flex-direction: column; align-items: center; justify-content: center; }
  .dv { font-size: 1.5em; font-weight: 600; }
  .legend { display: grid; gap: 14px; min-width: 190px; flex: 1; }
  .li { display: grid; grid-template-columns: 14px 1fr auto; gap: 10px; align-items: center; }
  .li b { display: block; font-size: .92em; }
  .li small { font-weight: 400; color: var(--secondary-text-color); }
  .dot { width: 12px; height: 12px; border-radius: 50%; }
  .dot.solar { background: var(--success-color, #43a047); }
  .dot.grid { background: var(--warning-color, #ff9800); }
  .costs { border-top: 1px solid var(--divider-color); padding-top: 10px; }
  .row { display: flex; justify-content: space-between; gap: 12px; padding: 4px 0; font-size: .92em; }
  .msg { text-align: center; padding: 28px 8px; color: var(--secondary-text-color); }
  .msg.err { color: var(--error-color); }
  .msg button { margin-left: 6px; }
  .bar { height: 8px; border-radius: 4px; margin: 12px 0 4px; background: var(--divider-color); overflow: hidden; }
  .bar > div { height: 100%; background: var(--primary-color); }
  .tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin: 12px 0; }
  .tile { padding: 10px; border-radius: 10px; background: var(--secondary-background-color); }
  .tile b { display: block; font-size: 1.15em; }
  details summary { cursor: pointer; color: var(--secondary-text-color); }
  details.bill { margin: 4px 0; }
  details.bill summary { display: flex; justify-content: space-between; gap: 12px;
    font-size: .92em; color: var(--primary-text-color); list-style-position: inside; }
  .row.sub { padding-left: 18px; color: var(--secondary-text-color); font-size: .85em; }
  h3 { margin: 18px 0 8px; font-size: 1em; font-weight: 500; }
  .cycles { display: grid; gap: 8px; }
  .cyc { text-align: left; border: 0; cursor: pointer; font: inherit; color: inherit;
    padding: 10px; border-radius: 10px; background: var(--secondary-background-color); }
  .cyc-top { display: flex; justify-content: space-between; font-size: .92em; }
  .cyc-bar { height: 6px; border-radius: 3px; margin: 8px 0 6px; background: var(--divider-color); overflow: hidden; }
  .cyc-bar > div { height: 100%; background: var(--primary-color); }
  .cyc-meta { font-size: .78em; color: var(--secondary-text-color); }
  .cyc { cursor: pointer; }
  .cyc-actions { display: flex; gap: 8px; align-items: center; margin-top: 8px; font-size: .85em; }
  .cyc-actions span { color: var(--secondary-text-color); }
  button { font: inherit; }
  .cyc-actions button, .form-actions button, #bill-add {
    border: 0; border-radius: 8px; padding: 6px 12px; cursor: pointer;
    background: var(--card-background-color); color: var(--primary-text-color); }
  button.primary { background: var(--primary-color) !important; color: var(--text-primary-color, #fff) !important; }
  button.danger { background: var(--error-color) !important; color: #fff !important; }
  .h3row { display: flex; justify-content: space-between; align-items: center; margin-top: 18px; }
  .h3row h3 { margin: 8px 0; }
  .bill-form { padding: 12px; border-radius: 10px; margin: 8px 0 12px;
    background: var(--secondary-background-color); }
  .bill-form h4 { margin: 0 0 10px; font-weight: 500; }
  .fields { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .fields label { display: flex; flex-direction: column; gap: 4px; font-size: .8em;
    color: var(--secondary-text-color); }
  .fields input { background: var(--card-background-color); }
  .form-actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 12px; }
  @media (max-width: 420px) { .fields { grid-template-columns: 1fr; } }
`;

class EnergyBillCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
  }

  _render() {
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (schema) =>
        EnergyBillCardEditor.labels[schema.name] || schema.name;
      this._form.addEventListener("value-changed", (ev) => {
        ev.stopPropagation();
        this._config = ev.detail.value;
        this.dispatchEvent(
          new CustomEvent("config-changed", {
            detail: { config: this._config },
            bubbles: true,
            composed: true,
          }),
        );
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = this._config;
    this._form.schema = EnergyBillCardEditor.schema;
  }
}

EnergyBillCardEditor.labels = {
  entity: "Sensore Energy Bill (Bolletta finale stimata)",
  title: "Titolo",
  default_period: "Periodo iniziale",
  unit: "Unità di misura",
};

EnergyBillCardEditor.schema = [
  {
    name: "entity",
    required: true,
    selector: { entity: { domain: "sensor", integration: "energy_bill" } },
  },
  { name: "title", selector: { text: {} } },
  {
    name: "default_period",
    selector: {
      select: {
        mode: "dropdown",
        options: [
          { value: "day", label: "Giorno" },
          { value: "week", label: "Ultima settimana" },
          { value: "month", label: "Mese" },
          { value: "30days", label: "Ultimi 30 giorni" },
          { value: "cycle", label: "Ciclo di fatturazione" },
        ],
      },
    },
  },
  { name: "unit", selector: { text: {} } },
];

if (!customElements.get("energy-bill-card-editor")) {
  customElements.define("energy-bill-card-editor", EnergyBillCardEditor);
}
if (!customElements.get("energy-bill-card")) {
  customElements.define("energy-bill-card", EnergyBillCard);
}
window.customCards = window.customCards || [];
window.customCards.push({
  type: "energy-bill-card",
  name: "Energy Bill",
  description: "Consumi per periodo, ciclo di fatturazione e storico bollette",
});
