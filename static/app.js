let cards = [];
let summary = {};

const grid = document.querySelector("#cardGrid");
const libraryTotal = document.querySelector("#libraryTotal");
const ownedKinds = document.querySelector("#ownedKinds");
const ownedTotal = document.querySelector("#ownedTotal");
const lastUpdated = document.querySelector("#lastUpdated");
const rarityFilter = document.querySelector("#rarityFilter");
const searchInput = document.querySelector("#searchInput");
const ownedOnly = document.querySelector("#ownedOnly");
const uploadForm = document.querySelector("#uploadForm");
const imageInput = document.querySelector("#imageInput");
const scanResult = document.querySelector("#scanResult");
const scanBtn = document.querySelector("#scanBtn");
const rebuildBtn = document.querySelector("#rebuildBtn");
const resetBtn = document.querySelector("#resetBtn");

function setBusy(button, busy, text) {
  button.disabled = busy;
  if (busy) {
    button.dataset.label = button.textContent;
    button.textContent = text;
  } else if (button.dataset.label) {
    button.textContent = button.dataset.label;
  }
}

function renderRarityOptions() {
  const current = rarityFilter.value;
  const rarities = [...new Set(cards.map((card) => card.rarity).filter(Boolean))].sort();
  rarityFilter.innerHTML = '<option value="">全部稀有度</option>';
  for (const rarity of rarities) {
    const option = document.createElement("option");
    option.value = rarity;
    option.textContent = rarity;
    rarityFilter.appendChild(option);
  }
  rarityFilter.value = rarities.includes(current) ? current : "";
}

function renderSummary() {
  libraryTotal.textContent = summary.library_total ?? 0;
  ownedKinds.textContent = summary.owned_kinds ?? 0;
  ownedTotal.textContent = summary.owned_total ?? 0;
  lastUpdated.textContent = summary.updated_at ? `上次更新 ${summary.updated_at}` : "尚未记录拆卡";
}

function renderCards() {
  const query = searchInput.value.trim().toLowerCase();
  const rarity = rarityFilter.value;
  const filtered = cards.filter((card) => {
    if (ownedOnly.checked && card.count <= 0) return false;
    if (rarity && card.rarity !== rarity) return false;
    if (!query) return true;
    return `${card.name} ${card.code}`.toLowerCase().includes(query);
  });

  grid.innerHTML = "";
  for (const card of filtered) {
    const article = document.createElement("article");
    article.className = `card-tile ${card.count > 0 ? "owned" : ""}`;
    article.innerHTML = `
      <div class="thumb-wrap">
        <img src="${card.image_url}" alt="${card.name}">
        <span class="count">x${card.count}</span>
      </div>
      <div class="card-meta">
        <strong>${card.name}</strong>
        <span>${card.code}</span>
      </div>
    `;
    grid.appendChild(article);
  }
}

async function loadInventory() {
  const response = await fetch("/api/inventory");
  const data = await response.json();
  cards = data.cards;
  summary = data.summary;
  renderRarityOptions();
  renderSummary();
  renderCards();
}

function renderScanResult(data) {
  const matched = data.scan.results.filter((item) => item.matched);
  if (!matched.length) {
    scanResult.innerHTML = '<p class="muted">没有识别到卡片。</p>';
    return;
  }
  const rows = matched
    .map((item) => `<li><strong>${item.name}</strong><span>${item.code}</span><em>${Math.round(item.confidence * 100)}%</em></li>`)
    .join("");
  scanResult.innerHTML = `
    <div class="result-layout">
      <img src="${data.annotated_url}" alt="识别结果">
      <ul>${rows}</ul>
    </div>
  `;
}

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!imageInput.files.length) return;

  const formData = new FormData();
  formData.append("image", imageInput.files[0]);
  setBusy(scanBtn, true, "识别中");
  scanResult.innerHTML = '<p class="muted">正在识别图片中的卡片...</p>';
  try {
    const response = await fetch("/api/scan", { method: "POST", body: formData });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "scan failed");
    cards = data.inventory.cards;
    summary = data.inventory.summary;
    renderSummary();
    renderCards();
    renderScanResult(data);
  } catch (error) {
    scanResult.innerHTML = `<p class="error">${error.message}</p>`;
  } finally {
    setBusy(scanBtn, false);
  }
});

rebuildBtn.addEventListener("click", async () => {
  setBusy(rebuildBtn, true, "重建中");
  try {
    const response = await fetch("/api/library/rebuild", { method: "POST" });
    const data = await response.json();
    cards = data.inventory.cards;
    summary = data.inventory.summary;
    renderRarityOptions();
    renderSummary();
    renderCards();
  } finally {
    setBusy(rebuildBtn, false);
  }
});

resetBtn.addEventListener("click", async () => {
  if (!confirm("确定清空所有已拆数量？")) return;
  const response = await fetch("/api/inventory/reset", { method: "POST" });
  const data = await response.json();
  cards = data.cards;
  summary = data.summary;
  renderSummary();
  renderCards();
});

for (const input of [searchInput, rarityFilter, ownedOnly]) {
  input.addEventListener("input", renderCards);
}

loadInventory();

