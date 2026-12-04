/**
 * Yochananof Shopping List Card for Home Assistant
 *
 * Provides live Yochananof catalog search (with thumbnails, brands, prices, SKUs),
 * Smart Cart shopping list management (add, quantity +/-, check off),
 * multi-account switching, and syncing between accounts.
 */

const CARD_TAG = "yochananof-shopping-list-card";

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatPrice(price) {
  if (price === null || price === undefined || Number.isNaN(Number(price))) {
    return "";
  }
  return `₪${Number(price).toFixed(2)}`;
}

function formatQty(qty) {
  const num = Number(qty ?? 1);
  return Number.isInteger(num) ? String(num) : num.toFixed(1);
}

class YochananofShoppingListCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._selectedEntity = null;
    this._searchResults = [];
    this._searching = false;
    this._searchError = null;
    this._dropdownOpen = false;
    this._syncPanelOpen = false;
    this._syncMode = "replace";
    this._syncing = false;
    this._statusTimer = null;
    this._debounceTimer = null;
    this._searchSeq = 0;
    this._busyIds = new Set();
    this._renderedShell = false;
    this._lastItemsJson = null;
    this._lastAccountsSig = null;

    this._onDocumentClick = (ev) => {
      if (!this._dropdownOpen) return;
      const path = ev.composedPath ? ev.composedPath() : [];
      if (!path.includes(this._searchWrap)) {
        this._dropdownOpen = false;
        this._renderDropdown();
      }
    };
  }

  connectedCallback() {
    document.addEventListener("click", this._onDocumentClick);
  }

  disconnectedCallback() {
    document.removeEventListener("click", this._onDocumentClick);
    if (this._debounceTimer) {
      clearTimeout(this._debounceTimer);
      this._debounceTimer = null;
    }
    if (this._statusTimer) {
      clearTimeout(this._statusTimer);
      this._statusTimer = null;
    }
  }

  setConfig(config) {
    this._config = {
      entity: config?.entity || "todo.yochananof_shopping_list",
      title: config?.title ?? "יוחננוף - רשימת קניות",
      dir: config?.dir || "rtl",
      search_limit: config?.search_limit || 8,
    };
    this._selectedEntity = this._config.entity;
    this._ensureShell();
    this._updateHeader();
    this._renderAccountBar(true);
    this._renderList(true);
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._renderedShell) {
      this._ensureShell();
    }
    this._renderAccountBar(false);
    this._renderList(false);
  }

  getCardSize() {
    const items = this._getItems();
    return Math.max(3, 2 + Math.ceil(items.length * 0.8));
  }

  static getStubConfig() {
    return {
      entity: "todo.yochananof_shopping_list",
      title: "יוחננוף - רשימת קניות",
    };
  }

  static getConfigForm() {
    return {
      schema: [
        {
          name: "entity",
          required: true,
          selector: { entity: { domain: "todo" } },
        },
        {
          name: "title",
          selector: { text: {} },
        },
        {
          name: "dir",
          selector: {
            select: {
              options: [
                { value: "rtl", label: "RTL (Hebrew)" },
                { value: "ltr", label: "LTR" },
              ],
            },
          },
        },
      ],
    };
  }

  _getAllAccounts() {
    if (!this._hass?.states) return [];
    const accounts = [];
    for (const [entityId, stateObj] of Object.entries(this._hass.states)) {
      if (!entityId.startsWith("todo.")) continue;
      const entryId = stateObj?.attributes?.yochananof_entry_id;
      if (!entryId) continue;
      accounts.push({
        entityId,
        entryId,
        phone: stateObj.attributes.yochananof_phone || "",
        name:
          stateObj.attributes.yochananof_account_name ||
          stateObj.attributes.friendly_name ||
          entityId,
      });
    }
    accounts.sort((a, b) => a.name.localeCompare(b.name));
    return accounts;
  }

  _getActiveEntityId() {
    const accounts = this._getAllAccounts();
    if (
      this._selectedEntity &&
      this._hass?.states?.[this._selectedEntity]
    ) {
      return this._selectedEntity;
    }
    if (this._config.entity && this._hass?.states?.[this._config.entity]) {
      return this._config.entity;
    }
    if (accounts.length > 0) {
      return accounts[0].entityId;
    }
    return this._config.entity || "todo.yochananof_shopping_list";
  }

  _getEntityState() {
    if (!this._hass) return null;
    return this._hass.states[this._getActiveEntityId()] || null;
  }

  _getActiveEntryId() {
    const stateObj = this._getEntityState();
    return stateObj?.attributes?.yochananof_entry_id || null;
  }

  _getItems() {
    const stateObj = this._getEntityState();
    const items = stateObj?.attributes?.items;
    return Array.isArray(items) ? items : [];
  }

  _ensureShell() {
    if (this._renderedShell) return;
    this._renderedShell = true;

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
        }
        ha-card {
          overflow: visible;
        }
        .card {
          padding: 16px;
          color: var(--primary-text-color);
          font-family: var(--paper-font-body1_-_font-family, inherit);
        }
        .header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          margin-bottom: 10px;
        }
        .title {
          font-size: 1.15rem;
          font-weight: 600;
          margin: 0;
        }
        .meta {
          display: flex;
          align-items: center;
          gap: 6px;
          font-size: 0.85rem;
          color: var(--secondary-text-color);
        }
        .meta-badges {
          display: inline-flex;
          align-items: center;
          gap: 6px;
        }
        .badge {
          background: var(--secondary-background-color, rgba(127,127,127,0.15));
          padding: 2px 8px;
          border-radius: 999px;
          font-weight: 500;
        }
        .icon-btn {
          border: none;
          background: transparent;
          color: var(--secondary-text-color);
          cursor: pointer;
          font-size: 1.05rem;
          width: 28px;
          height: 28px;
          border-radius: 50%;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          padding: 0;
        }
        .icon-btn:hover {
          background: var(--secondary-background-color, rgba(127,127,127,0.15));
          color: var(--primary-text-color);
        }
        .account-bar {
          display: none;
          align-items: center;
          gap: 8px;
          margin-bottom: 10px;
          flex-wrap: wrap;
        }
        .account-bar.visible {
          display: flex;
        }
        .account-select {
          flex: 1;
          min-width: 140px;
          padding: 6px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, rgba(127,127,127,0.3));
          background: var(--secondary-background-color, rgba(127,127,127,0.08));
          color: var(--primary-text-color);
          font-size: 0.88rem;
          outline: none;
        }
        .account-select:focus {
          border-color: var(--primary-color);
        }
        .sync-toggle-btn {
          border: 1px solid var(--divider-color, rgba(127,127,127,0.3));
          background: var(--secondary-background-color, rgba(127,127,127,0.08));
          color: var(--primary-text-color);
          padding: 6px 10px;
          border-radius: 8px;
          cursor: pointer;
          font-size: 0.84rem;
          font-weight: 500;
          display: inline-flex;
          align-items: center;
          gap: 5px;
          white-space: nowrap;
        }
        .sync-toggle-btn:hover,
        .sync-toggle-btn.active {
          border-color: var(--primary-color);
          color: var(--primary-color);
        }
        .sync-panel {
          display: none;
          margin-bottom: 12px;
          padding: 10px 12px;
          border-radius: 10px;
          border: 1px solid var(--divider-color, rgba(127,127,127,0.28));
          background: var(--secondary-background-color, rgba(127,127,127,0.07));
        }
        .sync-panel.open {
          display: block;
        }
        .sync-panel-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          margin-bottom: 8px;
          font-size: 0.85rem;
          font-weight: 600;
        }
        .sync-modes {
          display: inline-flex;
          gap: 4px;
          background: var(--card-background-color, #fff);
          border: 1px solid var(--divider-color, rgba(127,127,127,0.25));
          border-radius: 999px;
          padding: 2px;
        }
        .mode-btn {
          border: none;
          background: transparent;
          color: var(--secondary-text-color);
          padding: 3px 9px;
          border-radius: 999px;
          cursor: pointer;
          font-size: 0.78rem;
          font-weight: 500;
        }
        .mode-btn.active {
          background: var(--primary-color);
          color: var(--text-primary-color, #fff);
        }
        .sync-targets {
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        .sync-target-btn {
          display: flex;
          align-items: center;
          justify-content: space-between;
          width: 100%;
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, rgba(127,127,127,0.25));
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color);
          cursor: pointer;
          font-size: 0.88rem;
          text-align: start;
        }
        .sync-target-btn:hover:not(:disabled) {
          border-color: var(--primary-color);
        }
        .sync-target-btn:disabled {
          opacity: 0.55;
          cursor: default;
        }
        .sync-cta {
          color: var(--primary-color);
          font-weight: 600;
          font-size: 0.82rem;
        }
        .search-wrap {
          position: relative;
          margin-bottom: 12px;
        }
        .search-box {
          display: flex;
          align-items: center;
          gap: 8px;
          background: var(--secondary-background-color, rgba(127,127,127,0.1));
          border: 1px solid var(--divider-color, rgba(127,127,127,0.25));
          border-radius: 10px;
          padding: 6px 10px;
        }
        .search-box:focus-within {
          border-color: var(--primary-color);
        }
        .search-input {
          flex: 1;
          border: none;
          background: transparent;
          color: var(--primary-text-color);
          font-size: 0.95rem;
          outline: none;
          min-width: 0;
        }
        .search-clear {
          border: none;
          background: transparent;
          color: var(--secondary-text-color);
          cursor: pointer;
          font-size: 1rem;
          padding: 2px 6px;
          border-radius: 6px;
          display: none;
        }
        .search-clear.visible {
          display: inline-flex;
        }
        .dropdown {
          position: absolute;
          top: calc(100% + 4px);
          inset-inline-start: 0;
          inset-inline-end: 0;
          background: var(--card-background-color, #fff);
          border: 1px solid var(--divider-color, rgba(127,127,127,0.3));
          border-radius: 10px;
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
          z-index: 50;
          max-height: 340px;
          overflow-y: auto;
          display: none;
        }
        .dropdown.open {
          display: block;
        }
        .dropdown-status {
          padding: 12px;
          text-align: center;
          font-size: 0.88rem;
          color: var(--secondary-text-color);
        }
        .result-row {
          display: flex;
          align-items: center;
          gap: 10px;
          padding: 8px 12px;
          cursor: pointer;
          border-bottom: 1px solid var(--divider-color, rgba(127,127,127,0.15));
          transition: background 0.12s ease;
        }
        .result-row:last-child {
          border-bottom: none;
        }
        .result-row:hover {
          background: var(--secondary-background-color, rgba(127,127,127,0.1));
        }
        .thumb {
          width: 40px;
          height: 40px;
          border-radius: 8px;
          object-fit: contain;
          background: #fff;
          flex-shrink: 0;
          border: 1px solid var(--divider-color, rgba(127,127,127,0.15));
        }
        .thumb-placeholder {
          width: 40px;
          height: 40px;
          border-radius: 8px;
          background: var(--secondary-background-color, rgba(127,127,127,0.12));
          display: flex;
          align-items: center;
          justify-content: center;
          flex-shrink: 0;
          font-size: 1.1rem;
          color: var(--secondary-text-color);
        }
        .info {
          flex: 1;
          min-width: 0;
        }
        .name {
          font-size: 0.92rem;
          font-weight: 500;
          line-height: 1.25;
          word-break: break-word;
        }
        .sub {
          font-size: 0.78rem;
          color: var(--secondary-text-color);
          margin-top: 2px;
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
        }
        .price {
          font-weight: 600;
          color: var(--primary-color);
        }
        .add-btn {
          border: none;
          background: var(--primary-color);
          color: var(--text-primary-color, #fff);
          width: 30px;
          height: 30px;
          border-radius: 50%;
          font-size: 1.2rem;
          line-height: 1;
          cursor: pointer;
          flex-shrink: 0;
          display: inline-flex;
          align-items: center;
          justify-content: center;
        }
        .free-text-row {
          padding: 10px 12px;
          font-size: 0.85rem;
          color: var(--primary-color);
          cursor: pointer;
          text-align: center;
          border-top: 1px solid var(--divider-color, rgba(127,127,127,0.2));
        }
        .free-text-row:hover {
          background: var(--secondary-background-color, rgba(127,127,127,0.1));
        }
        .list {
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        .item-row {
          display: flex;
          align-items: center;
          gap: 10px;
          padding: 8px;
          border-radius: 10px;
          background: var(--secondary-background-color, rgba(127,127,127,0.06));
          transition: opacity 0.15s ease;
        }
        .item-row.busy {
          opacity: 0.5;
          pointer-events: none;
        }
        .check-btn {
          width: 24px;
          height: 24px;
          border-radius: 50%;
          border: 2px solid var(--secondary-text-color);
          background: transparent;
          cursor: pointer;
          flex-shrink: 0;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          color: transparent;
          font-size: 0.85rem;
          padding: 0;
        }
        .check-btn:hover {
          border-color: var(--primary-color);
          color: var(--primary-color);
        }
        .stepper {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          background: var(--card-background-color, #fff);
          border: 1px solid var(--divider-color, rgba(127,127,127,0.25));
          border-radius: 999px;
          padding: 2px 4px;
          flex-shrink: 0;
        }
        .qty-btn {
          border: none;
          background: transparent;
          color: var(--primary-text-color);
          width: 24px;
          height: 24px;
          border-radius: 50%;
          cursor: pointer;
          font-size: 1rem;
          line-height: 1;
          display: inline-flex;
          align-items: center;
          justify-content: center;
        }
        .qty-btn:hover {
          background: var(--secondary-background-color, rgba(127,127,127,0.15));
        }
        .qty-val {
          min-width: 20px;
          text-align: center;
          font-size: 0.88rem;
          font-weight: 600;
        }
        .empty {
          text-align: center;
          padding: 20px 8px;
          color: var(--secondary-text-color);
          font-size: 0.9rem;
        }
        .banner {
          font-size: 0.85rem;
          margin-bottom: 8px;
          padding: 6px 10px;
          border-radius: 8px;
          display: none;
        }
        .banner.visible {
          display: block;
        }
        .banner.error {
          color: var(--error-color, #db4437);
          background: rgba(219, 68, 55, 0.1);
        }
        .banner.success {
          color: var(--success-color, #2e7d32);
          background: rgba(46, 125, 50, 0.12);
        }
      </style>
      <ha-card>
        <div class="card" dir="${escapeHtml(this._config.dir || "rtl")}">
          <div class="header">
            <h2 class="title"></h2>
            <div class="meta">
              <span class="meta-badges"></span>
              <button type="button" class="icon-btn refresh-btn" title="רענן רשימה">↻</button>
            </div>
          </div>
          <div class="account-bar">
            <select class="account-select" aria-label="בחר חשבון"></select>
            <button type="button" class="sync-toggle-btn" title="סנכרן רשימה לחשבון אחר">
              <span>⇄</span>
              <span>סנכרן לחשבון אחר</span>
            </button>
          </div>
          <div class="sync-panel"></div>
          <div class="banner"></div>
          <div class="search-wrap">
            <div class="search-box">
              <input
                type="text"
                class="search-input"
                placeholder="חיפוש מוצר להוספה (או ברקוד)..."
                autocomplete="off"
              />
              <button type="button" class="search-clear" title="נקה">✕</button>
            </div>
            <div class="dropdown"></div>
          </div>
          <div class="list"></div>
        </div>
      </ha-card>
    `;

    this._cardEl = this.shadowRoot.querySelector(".card");
    this._titleEl = this.shadowRoot.querySelector(".title");
    this._metaEl = this.shadowRoot.querySelector(".meta-badges");
    this._refreshBtn = this.shadowRoot.querySelector(".refresh-btn");
    this._accountBar = this.shadowRoot.querySelector(".account-bar");
    this._accountSelect = this.shadowRoot.querySelector(".account-select");
    this._syncToggleBtn = this.shadowRoot.querySelector(".sync-toggle-btn");
    this._syncPanel = this.shadowRoot.querySelector(".sync-panel");
    this._bannerEl = this.shadowRoot.querySelector(".banner");
    this._searchWrap = this.shadowRoot.querySelector(".search-wrap");
    this._inputEl = this.shadowRoot.querySelector(".search-input");
    this._clearBtn = this.shadowRoot.querySelector(".search-clear");
    this._dropdownEl = this.shadowRoot.querySelector(".dropdown");
    this._listEl = this.shadowRoot.querySelector(".list");

    this._refreshBtn.addEventListener("click", async () => {
      if (!this._hass) return;
      this._showBanner(null);
      try {
        await this._hass.callService("homeassistant", "update_entity", {
          entity_id: this._getActiveEntityId(),
        });
      } catch (err) {
        this._showBanner(err?.message || "שגיאה ברענון הרשימה", "error");
      }
    });

    this._accountSelect.addEventListener("change", () => {
      this._selectedEntity = this._accountSelect.value;
      this._syncPanelOpen = false;
      this._syncToggleBtn.classList.remove("active");
      this._renderSyncPanel();
      this._renderList(true);
    });

    this._syncToggleBtn.addEventListener("click", () => {
      this._syncPanelOpen = !this._syncPanelOpen;
      this._syncToggleBtn.classList.toggle("active", this._syncPanelOpen);
      this._renderSyncPanel();
    });

    this._inputEl.addEventListener("input", () => this._onSearchInput());
    this._inputEl.addEventListener("focus", () => {
      if (this._inputEl.value.trim().length >= 2) {
        this._dropdownOpen = true;
        this._renderDropdown();
      }
    });
    this._inputEl.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        const q = this._inputEl.value.trim();
        if (!q) return;
        if (this._searchResults.length > 0) {
          this._addProduct(this._searchResults[0]);
        } else {
          this._addFreeText(q);
        }
      } else if (ev.key === "Escape") {
        this._dropdownOpen = false;
        this._renderDropdown();
      }
    });

    this._clearBtn.addEventListener("click", () => {
      this._inputEl.value = "";
      this._clearBtn.classList.remove("visible");
      this._searchResults = [];
      this._dropdownOpen = false;
      this._renderDropdown();
      this._inputEl.focus();
    });

    this._updateHeader();
  }

  _updateHeader() {
    if (!this._titleEl) return;
    this._cardEl.setAttribute("dir", this._config.dir || "rtl");
    this._titleEl.textContent = this._config.title ?? "יוחננוף - רשימת קניות";
  }

  _showBanner(msg, type = "error", autoClearMs = 0) {
    if (!this._bannerEl) return;
    if (this._statusTimer) {
      clearTimeout(this._statusTimer);
      this._statusTimer = null;
    }
    if (msg) {
      this._bannerEl.textContent = msg;
      this._bannerEl.className = `banner visible ${type}`;
      if (autoClearMs > 0) {
        this._statusTimer = setTimeout(() => this._showBanner(null), autoClearMs);
      }
    } else {
      this._bannerEl.textContent = "";
      this._bannerEl.className = "banner";
    }
  }

  _renderAccountBar(force) {
    if (!this._accountBar || !this._hass) return;
    const accounts = this._getAllAccounts();
    const activeEntityId = this._getActiveEntityId();
    const sig = JSON.stringify(accounts) + "|" + activeEntityId;
    if (!force && sig === this._lastAccountsSig) return;
    this._lastAccountsSig = sig;

    const multi = accounts.length >= 2;
    this._accountBar.classList.toggle("visible", multi);
    if (!multi) {
      this._syncPanelOpen = false;
      this._syncToggleBtn.classList.remove("active");
      this._renderSyncPanel();
      return;
    }

    this._accountSelect.innerHTML = accounts
      .map(
        (acc) =>
          `<option value="${escapeHtml(acc.entityId)}"${
            acc.entityId === activeEntityId ? " selected" : ""
          }>${escapeHtml(acc.name)}</option>`
      )
      .join("");

    if (this._syncPanelOpen) {
      this._renderSyncPanel();
    }
  }

  _renderSyncPanel() {
    if (!this._syncPanel) return;
    if (!this._syncPanelOpen) {
      this._syncPanel.classList.remove("open");
      return;
    }

    const activeEntryId = this._getActiveEntryId();
    const others = this._getAllAccounts().filter(
      (acc) => acc.entryId !== activeEntryId
    );
    if (others.length === 0) {
      this._syncPanel.classList.remove("open");
      return;
    }

    this._syncPanel.classList.add("open");
    this._syncPanel.innerHTML = `
      <div class="sync-panel-header">
        <span>בחר חשבון יעד לסנכרון:</span>
        <div class="sync-modes">
          <button type="button" class="mode-btn${this._syncMode === "replace" ? " active" : ""}" data-mode="replace">החלף</button>
          <button type="button" class="mode-btn${this._syncMode === "merge" ? " active" : ""}" data-mode="merge">מזג</button>
        </div>
      </div>
      <div class="sync-targets">
        ${others
          .map(
            (acc) => `
              <button type="button" class="sync-target-btn" data-entry-id="${escapeHtml(acc.entryId)}" data-name="${escapeHtml(acc.name)}"${this._syncing ? " disabled" : ""}>
                <span>${escapeHtml(acc.name)}</span>
                <span class="sync-cta">${this._syncing ? "מסנכרן..." : "סנכרן ⇄"}</span>
              </button>
            `
          )
          .join("")}
      </div>
    `;

    this._syncPanel.querySelectorAll(".mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._syncMode = btn.dataset.mode;
        this._renderSyncPanel();
      });
    });

    this._syncPanel.querySelectorAll(".sync-target-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._syncToAccount(btn.dataset.entryId, btn.dataset.name);
      });
    });
  }

  async _syncToAccount(targetEntryId, targetName) {
    const sourceEntryId = this._getActiveEntryId();
    if (!this._hass || !sourceEntryId || !targetEntryId || this._syncing) return;

    this._syncing = true;
    this._showBanner(null);
    this._renderSyncPanel();

    try {
      await this._hass.callService("yochananof", "sync_list", {
        source_entry_id: sourceEntryId,
        target_entry_id: targetEntryId,
        mode: this._syncMode,
      });
      this._syncPanelOpen = false;
      this._syncToggleBtn.classList.remove("active");
      this._showBanner(`הרשימה סונכרנה אל ${targetName}`, "success", 3500);
    } catch (err) {
      this._showBanner(err?.message || "שגיאה בסנכרון הרשימה", "error");
    } finally {
      this._syncing = false;
      this._renderSyncPanel();
    }
  }

  _onSearchInput() {
    const q = this._inputEl.value.trim();
    this._clearBtn.classList.toggle("visible", q.length > 0);
    if (this._debounceTimer) {
      clearTimeout(this._debounceTimer);
      this._debounceTimer = null;
    }
    if (q.length < 2) {
      this._searchResults = [];
      this._searching = false;
      this._searchError = null;
      this._dropdownOpen = false;
      this._renderDropdown();
      return;
    }

    this._searching = true;
    this._searchError = null;
    this._dropdownOpen = true;
    this._renderDropdown();

    const seq = ++this._searchSeq;
    this._debounceTimer = setTimeout(() => this._runSearch(q, seq), 300);
  }

  async _runSearch(query, seq) {
    if (!this._hass) return;
    try {
      const res = await this._hass.callWS({
        type: "call_service",
        domain: "yochananof",
        service: "search_products",
        service_data: {
          query,
          limit: this._config.search_limit || 8,
        },
        return_response: true,
      });
      if (seq !== this._searchSeq) return;
      const products = res?.response?.products ?? res?.products ?? [];
      this._searchResults = Array.isArray(products) ? products : [];
      this._searching = false;
      this._searchError = null;
      this._renderDropdown();
    } catch (err) {
      if (seq !== this._searchSeq) return;
      this._searching = false;
      this._searchResults = [];
      this._searchError = err?.message || "שגיאה בחיפוש מוצרים";
      this._renderDropdown();
    }
  }

  _renderDropdown() {
    if (!this._dropdownEl) return;
    if (!this._dropdownOpen) {
      this._dropdownEl.classList.remove("open");
      return;
    }
    this._dropdownEl.classList.add("open");

    const q = this._inputEl.value.trim();
    if (this._searching) {
      this._dropdownEl.innerHTML = `<div class="dropdown-status">מחפש...</div>`;
      return;
    }
    if (this._searchError) {
      this._dropdownEl.innerHTML = `<div class="dropdown-status">${escapeHtml(this._searchError)}</div>`;
      return;
    }

    let html = "";
    if (this._searchResults.length === 0) {
      html += `<div class="dropdown-status">לא נמצאו מוצרים בקטלוג</div>`;
    } else {
      html += this._searchResults
        .map((p, idx) => {
          const thumb = p.image_url
            ? `<img class="thumb" src="${escapeHtml(p.image_url)}" alt="" loading="lazy" />`
            : `<div class="thumb-placeholder">🛒</div>`;
          const priceStr = formatPrice(p.price);
          const metaParts = [
            p.brand ? `<span>${escapeHtml(p.brand)}</span>` : "",
            priceStr ? `<span class="price">${escapeHtml(priceStr)}</span>` : "",
          ]
            .filter(Boolean)
            .join("<span>·</span>");

          return `
            <div class="result-row" data-idx="${idx}">
              ${thumb}
              <div class="info">
                <div class="name">${escapeHtml(p.name || p.sku)}</div>
                ${metaParts ? `<div class="sub">${metaParts}</div>` : ""}
              </div>
              <button type="button" class="add-btn" title="הוסף לרשימה">+</button>
            </div>
          `;
        })
        .join("");
    }

    if (q) {
      html += `<div class="free-text-row" data-free="1">הוסף כטקסט חופשי: "${escapeHtml(q)}"</div>`;
    }

    this._dropdownEl.innerHTML = html;

    this._dropdownEl.querySelectorAll(".result-row").forEach((row) => {
      row.addEventListener("click", () => {
        const idx = Number(row.dataset.idx);
        const product = this._searchResults[idx];
        if (product) this._addProduct(product);
      });
    });

    const freeRow = this._dropdownEl.querySelector(".free-text-row");
    if (freeRow) {
      freeRow.addEventListener("click", () => this._addFreeText(q));
    }
  }

  async _addProduct(product) {
    if (!this._hass) return;
    this._showBanner(null);
    this._dropdownOpen = false;
    this._inputEl.value = "";
    this._clearBtn.classList.remove("visible");
    this._searchResults = [];
    this._renderDropdown();

    const data = {
      sku: product.sku,
      name: product.name,
      quantity: 1,
    };
    const entryId = this._getActiveEntryId();
    if (entryId) data.entry_id = entryId;

    try {
      await this._hass.callService("yochananof", "add_item", data);
    } catch (err) {
      this._showBanner(err?.message || "שגיאה בהוספת מוצר", "error");
    }
  }

  async _addFreeText(text) {
    if (!this._hass) return;
    this._showBanner(null);
    this._dropdownOpen = false;
    this._inputEl.value = "";
    this._clearBtn.classList.remove("visible");
    this._searchResults = [];
    this._renderDropdown();

    const isBarcode = /^\d{6,14}$/.test(text);
    const data = isBarcode ? { sku: text, quantity: 1 } : { name: text, quantity: 1 };
    const entryId = this._getActiveEntryId();
    if (entryId) data.entry_id = entryId;

    try {
      await this._hass.callService("yochananof", "add_item", data);
    } catch (err) {
      this._showBanner(err?.message || "שגיאה בהוספת פריט", "error");
    }
  }

  async _updateQty(itemId, newQty) {
    if (!this._hass || this._busyIds.has(itemId)) return;
    this._showBanner(null);
    this._busyIds.add(itemId);
    this._renderList(true);

    const data = {
      item_id: String(itemId),
      quantity: Math.max(0, newQty),
    };
    const entryId = this._getActiveEntryId();
    if (entryId) data.entry_id = entryId;

    try {
      await this._hass.callService("yochananof", "update_item", data);
    } catch (err) {
      this._showBanner(err?.message || "שגיאה בעדכון כמות", "error");
    } finally {
      this._busyIds.delete(itemId);
      this._renderList(true);
    }
  }

  _renderList(force) {
    if (!this._listEl || !this._hass) return;

    const entityId = this._getActiveEntityId();
    const stateObj = this._getEntityState();
    if (!stateObj) {
      this._metaEl.innerHTML = "";
      this._listEl.innerHTML = `<div class="empty">הישות ${escapeHtml(entityId)} לא נמצאה</div>`;
      return;
    }

    const items = this._getItems();
    const sig = entityId + "|" + JSON.stringify(items) + "|" + Array.from(this._busyIds).join(",");
    if (!force && sig === this._lastItemsJson) return;
    this._lastItemsJson = sig;

    let total = 0;
    let hasPrice = false;
    for (const item of items) {
      if (item.price !== null && item.price !== undefined) {
        total += Number(item.price) * Number(item.quantity ?? 1);
        hasPrice = true;
      }
    }

    const metaParts = [`<span class="badge">${items.length} פריטים</span>`];
    if (hasPrice && total > 0) {
      metaParts.push(`<span class="badge">${formatPrice(total)}</span>`);
    }
    this._metaEl.innerHTML = metaParts.join("");

    if (items.length === 0) {
      this._listEl.innerHTML = `<div class="empty">רשימת הקניות ריקה</div>`;
      return;
    }

    this._listEl.innerHTML = items
      .map((item) => {
        const busy = this._busyIds.has(item.id) ? " busy" : "";
        const thumb = item.image_url
          ? `<img class="thumb" src="${escapeHtml(item.image_url)}" alt="" loading="lazy" />`
          : `<div class="thumb-placeholder">🛒</div>`;
        const priceStr = formatPrice(item.price);
        const subParts = [
          item.brand ? `<span>${escapeHtml(item.brand)}</span>` : "",
          priceStr ? `<span class="price">${escapeHtml(priceStr)}</span>` : "",
          item.note ? `<span>${escapeHtml(item.note)}</span>` : "",
        ]
          .filter(Boolean)
          .join("<span>·</span>");

        return `
          <div class="item-row${busy}" data-id="${escapeHtml(item.id)}">
            <button type="button" class="check-btn" data-action="remove" title="סמן כנרכש / הסר">✓</button>
            ${thumb}
            <div class="info">
              <div class="name">${escapeHtml(item.name)}</div>
              ${subParts ? `<div class="sub">${subParts}</div>` : ""}
            </div>
            <div class="stepper">
              <button type="button" class="qty-btn" data-action="inc" title="הוסף 1">+</button>
              <span class="qty-val">${escapeHtml(formatQty(item.quantity))}</span>
              <button type="button" class="qty-btn" data-action="dec" title="הפחת 1">−</button>
            </div>
          </div>
        `;
      })
      .join("");

    this._listEl.querySelectorAll(".item-row").forEach((row) => {
      const id = row.dataset.id;
      const item = items.find((i) => String(i.id) === String(id));
      if (!item) return;

      row.querySelector('[data-action="remove"]').addEventListener("click", () => {
        this._updateQty(id, 0);
      });
      row.querySelector('[data-action="inc"]').addEventListener("click", () => {
        this._updateQty(id, Number(item.quantity ?? 1) + 1);
      });
      row.querySelector('[data-action="dec"]').addEventListener("click", () => {
        this._updateQty(id, Number(item.quantity ?? 1) - 1);
      });
    });
  }
}

if (!customElements.get(CARD_TAG)) {
  customElements.define(CARD_TAG, YochananofShoppingListCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: "Yochananof Shopping List",
    description: "Search Yochananof's catalog and manage your Smart Cart shopping list.",
    preview: false,
  });
}
