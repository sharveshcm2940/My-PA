import { escapeHtml, friendlyErrorMessage, requestJson } from "../api.js";

function loadDoneGoals() {
  try {
    return JSON.parse(localStorage.getItem("sensei_roadmap_done_goals") || "{}");
  } catch {
    return {};
  }
}

function saveDoneGoals(map) {
  localStorage.setItem("sensei_roadmap_done_goals", JSON.stringify(map));
}

export async function renderPlacement(container, { showNotice, clearNotice }) {
  let roadmap = null;
  let companies = [];

  try {
    const [rmRes, compRes] = await Promise.allSettled([
      requestJson("/placement/roadmap"),
      requestJson("/placement/companies"),
    ]);
    if (rmRes.status === "fulfilled") roadmap = rmRes.value;
    if (compRes.status === "fulfilled") companies = compRes.value || [];
    else showNotice(friendlyErrorMessage(compRes.reason), "error");
  } catch (err) {
    showNotice(friendlyErrorMessage(err), "error");
  }

  const doneMap = loadDoneGoals();
  let roadmapHtml = "";

  if (!roadmap) {
    roadmapHtml = `
      <div class="empty-state">
        No 12-week roadmap yet. Take the 15-question diagnostic so Sensei can build one around your weak spots.
        <div style="margin-top:0.85rem;">
          <button id="start-diag-btn" class="btn-primary" type="button">Start 15-question diagnostic</button>
        </div>
      </div>
      <div id="diagnostic-box"></div>
    `;
  } else {
    const totalGoals = roadmap.weeks.reduce((acc, wk) => acc + wk.goals.length, 0);
    const checkedGoals = roadmap.weeks.reduce(
      (acc, wk) =>
        acc + wk.goals.filter((_, gIdx) => Boolean(doneMap[`w${wk.week_number}-g${gIdx}`])).length,
      0
    );
    const overallPct = totalGoals > 0 ? Math.round((checkedGoals / totalGoals) * 100) : 0;

    roadmapHtml = `
      <div style="margin-bottom:1.25rem;">
        <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:0.35rem;">
          <span class="small-note">${escapeHtml(roadmap.summary_text)}</span>
          <span class="small-note"><strong>${checkedGoals}/${totalGoals}</strong> goals (${overallPct}%)</span>
        </div>
        <div class="progress-track" aria-label="Overall roadmap progress">
          <div class="progress-fill ${overallPct === 100 ? "is-complete" : ""}" style="width:${overallPct}%"></div>
        </div>
      </div>

      <div class="checklist">
        ${roadmap.weeks
          .map((wk) => {
            const wkDone = wk.goals.filter((_, gIdx) => Boolean(doneMap[`w${wk.week_number}-g${gIdx}`])).length;
            const wkPct = wk.goals.length > 0 ? Math.round((wkDone / wk.goals.length) * 100) : 0;
            return `
              <div class="roadmap-week">
                <div style="display:flex;justify-content:space-between;align-items:baseline;gap:0.75rem;flex-wrap:wrap;margin-bottom:0.45rem;">
                  <div>
                    <strong>Week ${wk.week_number}</strong>
                    <span class="small-note"> · Focus: ${escapeHtml(wk.focus_categories.join(", "))}</span>
                  </div>
                  <span class="small-note">${wkDone}/${wk.goals.length} done</span>
                </div>
                <div class="progress-track" style="margin-bottom:0.65rem;">
                  <div class="progress-fill ${wkPct === 100 ? "is-complete" : ""}" style="width:${wkPct}%"></div>
                </div>
                <ul class="checklist" style="gap:0.35rem;">
                  ${wk.goals
                    .map((goal, gIdx) => {
                      const key = `w${wk.week_number}-g${gIdx}`;
                      const checked = Boolean(doneMap[key]);
                      return `
                        <li style="display:flex;align-items:flex-start;gap:0.6rem;">
                          <input type="checkbox" class="checklist-checkbox" data-goal-key="${key}" ${checked ? "checked" : ""} />
                          <span class="${checked ? "muted" : ""}" style="${checked ? "text-decoration:line-through;" : ""}">${escapeHtml(goal)}</span>
                        </li>
                      `;
                    })
                    .join("")}
                </ul>
                <div class="small-note" style="margin-top:0.5rem;">Daily drill: ${escapeHtml(wk.daily_drill)}</div>
              </div>
            `;
          })
          .join("")}
      </div>
    `;
  }

  const companyTableHtml =
    companies.length === 0
      ? `<div class="empty-state">No companies added yet. Add the first company you plan to apply to below.</div>`
      : `<div class="table-wrap">
          <table class="paper-table">
            <thead>
              <tr>
                <th>Company</th>
                <th>Role</th>
                <th>Cutoff</th>
                <th>Last date</th>
                <th>Rounds</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              ${companies
                .map(
                  (c) => `
                  <tr>
                    <td>
                      <strong>${escapeHtml(c.company_name)}</strong>
                      ${c.cutoff_warning ? `<div class="item-meta"><span class="tag is-warn">Cutoff warning</span> ${escapeHtml(c.cutoff_warning)}</div>` : ""}
                    </td>
                    <td>${escapeHtml(c.role)}</td>
                    <td>${c.min_cgpa !== null ? `${c.min_cgpa.toFixed(2)} CGPA` : "—"}</td>
                    <td>${escapeHtml(c.deadline_date || "—")}</td>
                    <td>${c.rounds && c.rounds.length > 0 ? escapeHtml(c.rounds.join(" -> ")) : "—"}</td>
                    <td>
                      <select aria-label="Status for ${escapeHtml(c.company_name)}" data-company-status="${c.id}">
                        ${["target", "applied", "oa", "interview", "offer", "rejected"]
                          .map((st) => `<option value="${st}" ${c.status === st ? "selected" : ""}>${st}</option>`)
                          .join("")}
                      </select>
                    </td>
                  </tr>
                `
                )
                .join("")}
            </tbody>
          </table>
        </div>`;

  container.innerHTML = `
    <section class="paper-card">
      <div class="section-header">
        <div>
          <h1>12-Week Placement Roadmap</h1>
          <p class="muted" style="margin-bottom:0;">Checklist built from your diagnostic scores across aptitude, DSA, core CS, SQL, HR, and communication.</p>
        </div>
        ${roadmap ? `<button id="retake-diag-btn" class="btn-ghost btn-sm" type="button">Retake diagnostic</button>` : ""}
      </div>
      ${roadmapHtml}
      ${roadmap ? `<div id="diagnostic-box"></div>` : ""}
    </section>

    <section class="paper-card">
      <h2>Company tracker</h2>
      ${companyTableHtml}

      <h3 style="margin-top:1.5rem;">Add a company</h3>
      <form id="add-company-form" class="form-grid">
        <div class="field">
          <label for="comp-name">Company</label>
          <input id="comp-name" type="text" placeholder="e.g. Acme Systems" required />
        </div>
        <div class="field">
          <label for="comp-role">Role</label>
          <input id="comp-role" type="text" placeholder="Full Stack / ML Engineer" required />
        </div>
        <div class="field">
          <label for="comp-cutoff">Min CGPA cutoff</label>
          <input id="comp-cutoff" type="number" step="0.1" min="0" max="10" placeholder="e.g. 7.0" />
        </div>
        <div class="field">
          <label for="comp-date">Last date</label>
          <input id="comp-date" type="date" />
        </div>
        <div class="field">
          <label for="comp-rounds">Rounds (comma-separated)</label>
          <input id="comp-rounds" type="text" placeholder="OA, Tech 1, HR" />
        </div>
        <div class="field">
          <button class="btn-primary" type="submit">Add company</button>
        </div>
      </form>
    </section>
  `;

  for (const box of container.querySelectorAll("[data-goal-key]")) {
    box.addEventListener("change", (e) => {
      const key = e.target.getAttribute("data-goal-key");
      const current = loadDoneGoals();
      current[key] = e.target.checked;
      saveDoneGoals(current);
      renderPlacement(container, { showNotice, clearNotice });
    });
  }

  for (const sel of container.querySelectorAll("[data-company-status]")) {
    sel.addEventListener("change", async (e) => {
      clearNotice();
      const id = e.target.getAttribute("data-company-status");
      try {
        await requestJson(`/placement/companies/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status: e.target.value }),
        });
        await renderPlacement(container, { showNotice, clearNotice });
        showNotice("Company status updated.", "done");
      } catch (err) {
        showNotice(friendlyErrorMessage(err), "error");
      }
    });
  }

  container.querySelector("#add-company-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    const cutoffRaw = container.querySelector("#comp-cutoff").value.trim();
    const dateVal = container.querySelector("#comp-date").value || null;
    const roundsRaw = container.querySelector("#comp-rounds").value.trim();
    const rounds = roundsRaw ? roundsRaw.split(",").map((s) => s.trim()).filter(Boolean) : [];
    try {
      const created = await requestJson("/placement/companies", {
        method: "POST",
        body: JSON.stringify({
          company_name: container.querySelector("#comp-name").value.trim(),
          role: container.querySelector("#comp-role").value.trim(),
          min_cgpa: cutoffRaw === "" ? null : Number(cutoffRaw),
          deadline_date: dateVal,
          rounds,
        }),
      });
      await renderPlacement(container, { showNotice, clearNotice });
      if (created.cutoff_warning) {
        showNotice(created.cutoff_warning, "error");
      } else {
        showNotice("Company added to tracker.", "done");
      }
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });

  const launchDiagnostic = async () => {
    clearNotice();
    try {
      const diag = await requestJson("/placement/diagnostic/start", { method: "POST" });
      const box = container.querySelector("#diagnostic-box");
      box.innerHTML = `
        <form id="diag-submit-form" style="margin-top:1.25rem;display:flex;flex-direction:column;gap:0.9rem;">
          <h3>15-Question Placement Diagnostic</h3>
          ${diag.questions
            .map(
              (q, idx) => `
              <div class="field">
                <label for="diag-q-${idx}">${q.index}. [${escapeHtml(q.category)}] ${escapeHtml(q.prompt)}</label>
                <input id="diag-q-${idx}" type="text" data-diag-ans="${idx}" required />
              </div>
            `
            )
            .join("")}
          <div>
            <button class="btn-primary" type="submit">Score diagnostic &amp; build 12-week roadmap</button>
          </div>
        </form>
      `;

      box.querySelector("#diag-submit-form")?.addEventListener("submit", async (ev) => {
        ev.preventDefault();
        clearNotice();
        const answers = Array.from(box.querySelectorAll("[data-diag-ans]")).map((inp) => inp.value.trim());
        try {
          await requestJson(`/placement/diagnostic/${diag.diagnostic_id}/submit`, {
            method: "POST",
            body: JSON.stringify({ answers }),
          });
          await renderPlacement(container, { showNotice, clearNotice });
          showNotice("Diagnostic scored and 12-week roadmap saved.", "done");
        } catch (err) {
          showNotice(friendlyErrorMessage(err), "error");
        }
      });
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  };

  container.querySelector("#start-diag-btn")?.addEventListener("click", launchDiagnostic);
  container.querySelector("#retake-diag-btn")?.addEventListener("click", launchDiagnostic);
}
