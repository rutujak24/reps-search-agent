const companySelect = document.getElementById("companySelect");
const userSelect = document.getElementById("userSelect");
const scopeBar = document.getElementById("scopeBar");
const healthBadge = document.getElementById("healthBadge");
const searchForm = document.getElementById("searchForm");
const queryInput = document.getElementById("queryInput");
const searchBtn = document.getElementById("searchBtn");
const resultSection = document.getElementById("resultSection");
const tierBadge = document.getElementById("tierBadge");
const intentLabel = document.getElementById("intentLabel");
const skeleton = document.getElementById("skeleton");
const answerText = document.getElementById("answerText");
const citationsWrap = document.getElementById("citationsWrap");
const citationsList = document.getElementById("citationsList");
const thoughtTrace = document.getElementById("thoughtTrace");
const traceJson = document.getElementById("traceJson");

async function loadHealth() {
  try {
    const res = await fetch("/health");
    const data = await res.json();
    healthBadge.textContent = `Ready (${data.qdrant_points} chunks)`;
    healthBadge.className = "badge";
  } catch {
    healthBadge.textContent = "API Offline";
    healthBadge.className = "badge badge-danger";
  }
}

async function loadCompanies() {
  const res = await fetch("/api/companies");
  const { companies } = await res.json();
  companySelect.innerHTML = companies
    .map((c) => `<option value="${c.id}">${c.name}</option>`)
    .join("");
  await loadUsers();
}

async function loadUsers() {
  const companyId = companySelect.value;
  const res = await fetch(`/api/companies/${companyId}/users`);
  const { users } = await res.json();
  userSelect.innerHTML = users
    .map((u) => `<option value="${u.id}">${u.display_name} (${u.username})</option>`)
    .join("");
  await loadScope();
}

async function loadScope() {
  const companyId = companySelect.value;
  const userId = userSelect.value;
  if (!companyId || !userId) return;

  const res = await fetch(`/api/companies/${companyId}/users/${userId}/scope`);
  const scope = await res.json();

  const pills = scope.assigned_plays.map(
    (p) => `<span class="scope-pill">Play: ${p.title} (${p.id})</span>`
  );
  pills.push(
    `<span class="scope-pill">My Submissions: ${scope.allowed_submission_ids.length}</span>`
  );
  scopeBar.innerHTML = pills.join("");
}

function setTierStyle(tier) {
  tierBadge.textContent = tier.replaceAll("_", " ");
  if (tier === "GROUNDED") {
    tierBadge.className = "badge";
  } else if (tier.includes("GENERAL")) {
    tierBadge.className = "badge badge-warn";
  } else {
    tierBadge.className = "badge badge-danger";
  }
}

function renderCitations(citations) {
  if (!citations || citations.length === 0) {
    citationsWrap.classList.add("hidden");
    citationsList.innerHTML = "";
    return;
  }
  citationsList.innerHTML = citations
    .map((c) => {
      if (c.raw_file) {
        const pageMatch = c.locator && c.locator.match(/Page\s+(\d+)/i);
        const href = pageMatch ? `${c.raw_file}#page=${pageMatch[1]}` : c.raw_file;
        return `<a class="citation-chip" href="${href}" target="_blank" rel="noopener">${c.citation}</a>`;
      }
      return `<span class="citation-chip">${c.citation}</span>`;
    })
    .join("");
  citationsWrap.classList.remove("hidden");
}

async function runStreamingSearch(query) {
  resultSection.classList.remove("hidden");
  skeleton.classList.remove("hidden");
  answerText.textContent = "";
  citationsWrap.classList.add("hidden");
  thoughtTrace.classList.add("hidden");
  thoughtTrace.open = false;
  intentLabel.textContent = "Routing query...";
  tierBadge.textContent = "SEARCHING";
  tierBadge.className = "badge badge-muted";
  searchBtn.disabled = true;

  try {
    const resp = await fetch("/api/search/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company_id: companySelect.value,
        user_id: userSelect.value,
        query,
      }),
    });

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split("\n\n");
      buffer = frames.pop() || "";

      for (const frame of frames) {
        const lines = frame.split("\n");
        const eventLine = lines.find((l) => l.startsWith("event: "));
        const dataLine = lines.find((l) => l.startsWith("data: "));
        if (!eventLine || !dataLine) continue;

        const evt = eventLine.slice(7).trim();
        const data = JSON.parse(dataLine.slice(6));

        if (evt === "trace") {
          setTierStyle(data.tier);
          intentLabel.textContent = `Intent: ${data.intent}`;
          traceJson.textContent = JSON.stringify(data, null, 2);
          thoughtTrace.classList.remove("hidden");
        } else if (evt === "token") {
          skeleton.classList.add("hidden");
          answerText.textContent += data.text;
        } else if (evt === "done") {
          skeleton.classList.add("hidden");
          setTierStyle(data.tier);
          if (!answerText.textContent && data.answer) {
            answerText.textContent = data.answer;
          }
          renderCitations(data.citations);
        }
      }
    }
  } catch (err) {
    skeleton.classList.add("hidden");
    answerText.textContent = `Search error: ${err.message}`;
    tierBadge.textContent = "ERROR";
    tierBadge.className = "badge badge-danger";
  } finally {
    searchBtn.disabled = false;
  }
}

companySelect.addEventListener("change", loadUsers);
userSelect.addEventListener("change", loadScope);
searchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = queryInput.value.trim();
  if (q) runStreamingSearch(q);
});

document.querySelectorAll(".chip").forEach((btn) => {
  btn.addEventListener("click", () => {
    queryInput.value = btn.dataset.q;
    runStreamingSearch(btn.dataset.q);
  });
});

loadHealth();
loadCompanies();
