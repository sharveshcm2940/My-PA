import { escapeHtml, friendlyErrorMessage, requestJson } from "../api.js";

function renderSgpaLineChart(semesters) {
  if (!semesters || semesters.length === 0) {
    return `<div class="empty-state">No semester SGPA points recorded yet. Add your semesters below to see your trend.</div>`;
  }

  const w = 640;
  const h = 220;
  const padL = 44;
  const padR = 28;
  const padT = 24;
  const padB = 34;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const minY = 5.0;
  const maxY = 10.0;

  const yPos = (val) => {
    const clamped = Math.max(minY, Math.min(maxY, val));
    return padT + plotH - ((clamped - minY) / (maxY - minY)) * plotH;
  };
  const xPos = (idx) => {
    if (semesters.length === 1) return padL + plotW / 2;
    return padL + (idx / (semesters.length - 1)) * plotW;
  };

  const gridLines = [6, 7, 8, 9, 10]
    .map((tick) => {
      const y = yPos(tick);
      return `
        <line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="var(--border)" stroke-width="1" />
        <text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="var(--ink-muted)">${tick}</text>
      `;
    })
    .join("");

  const coords = semesters.map((s, i) => ({ x: xPos(i), y: yPos(s.sgpa), sem: s.semester, sgpa: s.sgpa }));
  const polylinePoints = coords.map((p) => `${p.x},${p.y}`).join(" ");

  const dotsAndLabels = coords
    .map(
      (p) => `
        <circle cx="${p.x}" cy="${p.y}" r="4.5" fill="var(--surface)" stroke="var(--accent)" stroke-width="2" />
        <text x="${p.x}" y="${p.y - 10}" text-anchor="middle" font-size="12" font-weight="600" fill="var(--ink)">${p.sgpa.toFixed(2)}</text>
        <text x="${p.x}" y="${h - 10}" text-anchor="middle" font-size="12" fill="var(--ink-muted)">Sem ${p.sem}</text>
      `
    )
    .join("");

  return `
    <div class="sgpa-chart-wrap">
      <svg class="sgpa-chart" viewBox="0 0 ${w} ${h}" role="img" aria-label="SGPA by semester line chart">
        ${gridLines}
        <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${h - padB}" stroke="var(--border-strong)" stroke-width="1" />
        <line x1="${padL}" y1="${h - padB}" x2="${w - padR}" y2="${h - padB}" stroke="var(--border-strong)" stroke-width="1" />
        ${coords.length > 1 ? `<polyline fill="none" stroke="var(--accent)" stroke-width="2.2" points="${polylinePoints}" />` : ""}
        ${dotsAndLabels}
      </svg>
    </div>
  `;
}

export async function renderMarks(container, { showNotice, clearNotice }) {
  let cgpa = null;
  let courses = [];
  let assessments = [];
  let scale = [];

  try {
    [cgpa, courses, assessments, scale] = await Promise.all([
      requestJson("/academics/cgpa"),
      requestJson("/academics/courses"),
      requestJson("/academics/assessments"),
      requestJson("/academics/grading-scale"),
    ]);
  } catch (err) {
    showNotice(friendlyErrorMessage(err), "error");
  }

  const courseRowsHtml =
    courses.length === 0
      ? `<div class="empty-state">No courses recorded yet. Add your Semester 6 courses below so Sensei can track marks and study plans.</div>`
      : `<div class="table-wrap">
          <table class="paper-table">
            <thead>
              <tr>
                <th>Code</th>
                <th>Course</th>
                <th>Sem</th>
                <th>Credits</th>
                <th>Internals (wt)</th>
                <th>Assignments (wt)</th>
                <th>Current %</th>
                <th>Est. GP</th>
              </tr>
            </thead>
            <tbody>
              ${courses
                .map(
                  (c) => `
                  <tr>
                    <td><strong>${escapeHtml(c.code)}</strong></td>
                    <td>${escapeHtml(c.name)}</td>
                    <td>${c.semester}</td>
                    <td>${c.credits}</td>
                    <td>${c.internal_earned_weightage !== null ? `${c.internal_earned_weightage}` : "—"}</td>
                    <td>${c.assignment_earned_weightage !== null ? `${c.assignment_earned_weightage}` : "—"}</td>
                    <td>${c.estimated_percentage !== null ? `${c.estimated_percentage}%` : "—"}</td>
                    <td>${c.grade_point !== null ? c.grade_point : (c.estimated_grade_point ?? "—")}</td>
                  </tr>
                `
                )
                .join("")}
            </tbody>
          </table>
        </div>`;

  const assessRowsHtml =
    assessments.length === 0
      ? `<p class="small-note">No internal marks or exam dates entered yet.</p>`
      : `<div class="table-wrap">
          <table class="paper-table">
            <thead>
              <tr>
                <th>Course</th>
                <th>Assessment</th>
                <th>Type</th>
                <th>Date</th>
                <th>Marks</th>
                <th>Weightage</th>
              </tr>
            </thead>
            <tbody>
              ${assessments
                .map(
                  (a) => `
                  <tr>
                    <td>${escapeHtml(a.course_code || "")}</td>
                    <td>${escapeHtml(a.title)}</td>
                    <td>${escapeHtml(a.kind)}</td>
                    <td>${escapeHtml(a.exam_date || "—")}</td>
                    <td>${a.marks_obtained !== null ? `${a.marks_obtained} / ${a.max_marks}` : `Upcoming (/${a.max_marks})`}</td>
                    <td>${a.weightage}%</td>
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
          <h1>Marks &amp; CGPA</h1>
          <p class="muted" style="margin-bottom:0;">
            Recorded CGPA: <strong>${cgpa?.recorded_cgpa ?? "—"}</strong>
            · Projected CGPA: <strong>${cgpa?.projected_cgpa ?? "—"}</strong>
            · Completed credits: <strong>${cgpa?.completed_credits ?? 0}</strong>
          </p>
        </div>
      </div>

      <h3>SGPA by semester</h3>
      ${renderSgpaLineChart(cgpa?.semesters || [])}
    </section>

    <section class="paper-card">
      <h2>Courses</h2>
      ${courseRowsHtml}

      <h3 style="margin-top:1.5rem;">Assessments &amp; exam dates</h3>
      ${assessRowsHtml}
    </section>

    <section class="paper-card subtle">
      <h3>End-semester marks calculator</h3>
      <form id="endsem-calc-form" class="form-grid">
        <div class="field">
          <label for="calc-sem">Semester</label>
          <input id="calc-sem" type="number" min="1" max="16" value="6" required />
        </div>
        <div class="field">
          <label for="calc-sgpa">Target SGPA (optional)</label>
          <input id="calc-sgpa" type="number" step="0.01" min="0" max="10" placeholder="e.g. 8.5" />
        </div>
        <div class="field">
          <label for="calc-cgpa">Or target CGPA</label>
          <input id="calc-cgpa" type="number" step="0.01" min="0" max="10" placeholder="e.g. 7.3" />
        </div>
        <div class="field">
          <button class="btn-primary" type="submit">Show marks needed</button>
        </div>
      </form>
      <div id="endsem-result" style="margin-top:1rem;"></div>
    </section>

    <section class="paper-card">
      <div class="form-grid" style="align-items:start;">
        <div>
          <h3>Record a semester</h3>
          <form id="add-sem-form" class="form-grid">
            <div class="field">
              <label for="sem-num">Semester</label>
              <input id="sem-num" type="number" min="1" max="16" required />
            </div>
            <div class="field">
              <label for="sem-cr">Credits</label>
              <input id="sem-cr" type="number" step="0.5" min="1" required />
            </div>
            <div class="field">
              <label for="sem-sgpa">SGPA</label>
              <input id="sem-sgpa" type="number" step="0.01" min="0" max="10" required />
            </div>
            <div class="field">
              <button class="btn-secondary" type="submit">Save semester</button>
            </div>
          </form>
        </div>

        <div>
          <h3>Add a course</h3>
          <form id="add-course-form" class="form-grid">
            <div class="field">
              <label for="course-code">Code</label>
              <input id="course-code" type="text" placeholder="IT22601" required />
            </div>
            <div class="field">
              <label for="course-name">Name</label>
              <input id="course-name" type="text" placeholder="Machine Learning" required />
            </div>
            <div class="field">
              <label for="course-credits">Credits</label>
              <input id="course-credits" type="number" step="0.5" min="0" value="3" required />
            </div>
            <div class="field">
              <label for="course-sem">Semester</label>
              <input id="course-sem" type="number" min="1" max="16" value="6" required />
            </div>
            <div class="field">
              <button class="btn-secondary" type="submit">Add course</button>
            </div>
          </form>
        </div>
      </div>

      ${
        courses.length > 0
          ? `
            <h3 style="margin-top:1.5rem;">Add marks or exam date</h3>
            <form id="add-assess-form" class="form-grid">
              <div class="field">
                <label for="assess-course">Course</label>
                <select id="assess-course">
                  ${courses.map((c) => `<option value="${c.id}">${escapeHtml(c.code)} — ${escapeHtml(c.name)}</option>`).join("")}
                </select>
              </div>
              <div class="field">
                <label for="assess-title">Title</label>
                <input id="assess-title" type="text" placeholder="Internal 1 / End Sem" required />
              </div>
              <div class="field">
                <label for="assess-kind">Type</label>
                <select id="assess-kind">
                  <option value="midterm">Internal / Midterm</option>
                  <option value="assignment">Assignment</option>
                  <option value="quiz">Quiz</option>
                  <option value="lab">Lab</option>
                  <option value="exam">End-Semester Exam</option>
                </select>
              </div>
              <div class="field">
                <label for="assess-date">Date (optional)</label>
                <input id="assess-date" type="date" />
              </div>
              <div class="field">
                <label for="assess-marks">Marks scored (leave blank if upcoming)</label>
                <input id="assess-marks" type="number" step="0.5" min="0" />
              </div>
              <div class="field">
                <label for="assess-max">Max marks</label>
                <input id="assess-max" type="number" step="0.5" min="1" value="50" required />
              </div>
              <div class="field">
                <label for="assess-wt">Weightage %</label>
                <input id="assess-wt" type="number" step="0.5" min="0" max="100" value="25" required />
              </div>
              <div class="field">
                <button class="btn-secondary" type="submit">Save assessment</button>
              </div>
            </form>
          `
          : ""
      }

      <p class="small-note" style="margin-top:1.25rem;margin-bottom:0;">
        Active grading scale: ${scale.map((b) => `${b.letter_grade} (>=${b.min_percentage}% = ${b.grade_point})`).join(", ")}.
      </p>
    </section>
  `;

  container.querySelector("#add-sem-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    try {
      await requestJson("/academics/semesters", {
        method: "POST",
        body: JSON.stringify({
          semester: Number(container.querySelector("#sem-num").value),
          total_credits: Number(container.querySelector("#sem-cr").value),
          sgpa: Number(container.querySelector("#sem-sgpa").value),
          status: "completed",
        }),
      });
      await renderMarks(container, { showNotice, clearNotice });
      showNotice("Semester record saved.", "done");
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });

  container.querySelector("#add-course-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    try {
      await requestJson("/academics/courses", {
        method: "POST",
        body: JSON.stringify({
          code: container.querySelector("#course-code").value.trim(),
          name: container.querySelector("#course-name").value.trim(),
          credits: Number(container.querySelector("#course-credits").value),
          semester: Number(container.querySelector("#course-sem").value),
        }),
      });
      await renderMarks(container, { showNotice, clearNotice });
      showNotice("Course added.", "done");
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });

  container.querySelector("#add-assess-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    const marksRaw = container.querySelector("#assess-marks").value.trim();
    const dateVal = container.querySelector("#assess-date").value || null;
    try {
      await requestJson("/academics/assessments", {
        method: "POST",
        body: JSON.stringify({
          course_id: Number(container.querySelector("#assess-course").value),
          title: container.querySelector("#assess-title").value.trim(),
          kind: container.querySelector("#assess-kind").value,
          exam_date: dateVal,
          marks_obtained: marksRaw === "" ? null : Number(marksRaw),
          max_marks: Number(container.querySelector("#assess-max").value),
          weightage: Number(container.querySelector("#assess-wt").value),
        }),
      });
      await renderMarks(container, { showNotice, clearNotice });
      showNotice("Assessment saved.", "done");
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });

  container.querySelector("#endsem-calc-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    const sem = Number(container.querySelector("#calc-sem").value);
    const sgpaRaw = container.querySelector("#calc-sgpa").value.trim();
    const cgpaRaw = container.querySelector("#calc-cgpa").value.trim();
    const payload = { semester: sem };
    if (sgpaRaw !== "") payload.target_sgpa = Number(sgpaRaw);
    if (cgpaRaw !== "") payload.target_cgpa = Number(cgpaRaw);

    try {
      const res = await requestJson("/academics/cgpa/endsem-targets", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const outEl = container.querySelector("#endsem-result");
      outEl.innerHTML = `
        <p><strong>Plan SGPA:</strong> ${res.achieved_sgpa_with_plan} (Target: ${res.target_sgpa}) · ${res.is_feasible ? "Achievable" : "Not achievable on current scale"}</p>
        <ul class="checklist">
          ${res.courses
            .map(
              (c) => `
              <li class="checklist-item">
                <div>
                  <strong>${escapeHtml(c.code)} — Need ${c.needed_endsem_marks}/${c.endsem_max_marks} (${c.needed_endsem_percentage}%) for ${escapeHtml(c.target_letter_grade)}</strong>
                  <div class="item-meta">${escapeHtml(c.working)}</div>
                </div>
              </li>
            `
            )
            .join("")}
        </ul>
      `;
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });
}
