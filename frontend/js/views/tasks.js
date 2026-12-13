import { escapeHtml, friendlyErrorMessage, requestJson, todayIsoDate } from "../api.js";
import { iconSvg } from "../icons.js";

function addDaysIso(baseIso, offset) {
  const [y, m, d] = baseIso.split("-").map(Number);
  const dt = new Date(y, m - 1, d + offset);
  const yy = dt.getFullYear();
  const mm = String(dt.getMonth() + 1).padStart(2, "0");
  const dd = String(dt.getDate()).padStart(2, "0");
  return `${yy}-${mm}-${dd}`;
}

function formatShortDay(isoStr) {
  const [y, m, d] = isoStr.split("-").map(Number);
  const dt = new Date(y, m - 1, d);
  return dt.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}

let currentTaskViewMode = "list";

export async function renderTasks(container, { showNotice, clearNotice }) {
  const todayStr = todayIsoDate();
  let tasks = [];
  try {
    tasks = await requestJson("/tasks");
  } catch (err) {
    showNotice(friendlyErrorMessage(err), "error");
  }

  const activeOrDone = tasks.filter((t) => t.status !== "cancelled");

  const listViewHtml =
    activeOrDone.length === 0
      ? `<div class="empty-state">Nothing planned yet. Add the first thing that's worrying you.</div>`
      : `<ul class="checklist">
          ${activeOrDone
            .map((t) => {
              const done = t.status === "completed";
              return `
                <li class="checklist-item ${done ? "is-done" : ""}">
                  <label class="checklist-left">
                    <input type="checkbox" class="checklist-checkbox" data-task-toggle="${t.id}" ${done ? "checked" : ""} />
                    <div>
                      <div class="item-title">${escapeHtml(t.title)}</div>
                      <div class="item-meta">
                        ${escapeHtml(t.course_category)} · ${t.estimated_minutes} min · priority: ${escapeHtml(t.priority)}
                        · due: ${t.due_date ? escapeHtml(t.due_date) : "unscheduled"}
                        ${t.recurrence !== "none" ? `· repeats ${escapeHtml(t.recurrence)}` : ""}
                        ${t.slip_count > 0 ? `· slipped ${t.slip_count}x` : ""}
                      </div>
                    </div>
                  </label>
                  <div style="display:flex;align-items:center;gap:0.45rem;flex-wrap:wrap;">
                    <input type="date" aria-label="Reschedule ${escapeHtml(t.title)}" value="${t.due_date || ""}" data-task-reschedule="${t.id}" style="width:auto;" />
                    <button class="btn-ghost btn-sm" type="button" data-task-delete="${t.id}">Remove</button>
                  </div>
                </li>
              `;
            })
            .join("")}
        </ul>`;

  const weekDates = Array.from({ length: 7 }, (_, i) => addDaysIso(todayStr, i));
  const weekViewHtml =
    activeOrDone.length === 0
      ? `<div class="empty-state">Nothing planned yet. Add the first thing that's worrying you.</div>`
      : `
        <p class="small-note">Drag any task card onto another day column to reschedule it.</p>
        <div class="week-grid">
          ${weekDates
            .map((dayIso) => {
              const dayTasks = activeOrDone.filter((t) => t.due_date === dayIso);
              return `
                <div class="day-column" data-drop-date="${dayIso}">
                  <div class="day-col-header">${escapeHtml(formatShortDay(dayIso))}</div>
                  ${
                    dayTasks.length === 0
                      ? `<span class="small-note">Open</span>`
                      : dayTasks
                          .map(
                            (t) => `
                              <div class="week-task-card ${t.status === "completed" ? "is-done" : ""}" draggable="true" data-drag-task="${t.id}">
                                <div><strong>${escapeHtml(t.title)}</strong></div>
                                <div class="small-note">${escapeHtml(t.course_category)} · ${t.estimated_minutes}m</div>
                              </div>
                            `
                          )
                          .join("")
                  }
                </div>
              `;
            })
            .join("")}
        </div>
        ${(() => {
          const unscheduled = activeOrDone.filter((t) => !t.due_date || !weekDates.includes(t.due_date));
          if (unscheduled.length === 0) return "";
          return `
            <div style="margin-top:1rem;">
              <h3>Unscheduled or outside this 7-day window</h3>
              <div style="display:flex;flex-wrap:wrap;gap:0.5rem;">
                ${unscheduled
                  .map(
                    (t) => `
                      <div class="week-task-card" draggable="true" data-drag-task="${t.id}">
                        <strong>${escapeHtml(t.title)}</strong>
                        <span class="small-note"> (${t.due_date || "no date"}, ${t.estimated_minutes}m)</span>
                      </div>
                    `
                  )
                  .join("")}
              </div>
            </div>
          `;
        })()}
      `;

  container.innerHTML = `
    <section class="paper-card">
      <div class="section-header">
        <div>
          <h1>Tasks</h1>
          <p class="muted" style="margin-bottom:0;">Every task carries a time estimate so your daily hours stay honest.</p>
        </div>
        <div class="view-toggle" role="group" aria-label="Task view mode">
          <button type="button" data-mode="list" class="${currentTaskViewMode === "list" ? "active" : ""}">List</button>
          <button type="button" data-mode="week" class="${currentTaskViewMode === "week" ? "active" : ""}">Week</button>
        </div>
      </div>

      ${currentTaskViewMode === "list" ? listViewHtml : weekViewHtml}
    </section>

    <section class="paper-card subtle">
      <h3>New task</h3>
      <form id="tasks-add-form" class="form-grid">
        <div class="field" style="grid-column: span 2;">
          <label for="task-title">Title</label>
          <input id="task-title" type="text" placeholder="e.g. Revise Information Security Unit 1" required />
        </div>
        <div class="field">
          <label for="task-cat">Subject or category</label>
          <input id="task-cat" type="text" value="general" />
        </div>
        <div class="field">
          <label for="task-due">Due date</label>
          <input id="task-due" type="date" value="${todayStr}" />
        </div>
        <div class="field">
          <label for="task-priority">Priority</label>
          <select id="task-priority">
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
            <option value="low">Low</option>
          </select>
        </div>
        <div class="field">
          <label for="task-minutes">Estimated minutes</label>
          <input id="task-minutes" type="number" min="1" max="600" placeholder="Required" />
        </div>
        <div class="field">
          <label for="task-recur">Repeat</label>
          <select id="task-recur">
            <option value="none">Does not repeat</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
          </select>
        </div>
        <div class="field">
          <button class="btn-primary" type="submit">${iconSvg("plus")}<span>Add task</span></button>
        </div>
      </form>
    </section>
  `;

  for (const modeBtn of container.querySelectorAll("[data-mode]")) {
    modeBtn.addEventListener("click", () => {
      currentTaskViewMode = modeBtn.getAttribute("data-mode");
      renderTasks(container, { showNotice, clearNotice });
    });
  }

  for (const box of container.querySelectorAll("[data-task-toggle]")) {
    box.addEventListener("change", async (e) => {
      clearNotice();
      const id = e.target.getAttribute("data-task-toggle");
      const status = e.target.checked ? "completed" : "pending";
      try {
        await requestJson(`/tasks/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ status }),
        });
        await renderTasks(container, { showNotice, clearNotice });
      } catch (err) {
        showNotice(friendlyErrorMessage(err), "error");
        e.target.checked = !e.target.checked;
      }
    });
  }

  for (const dateInput of container.querySelectorAll("[data-task-reschedule]")) {
    dateInput.addEventListener("change", async (e) => {
      clearNotice();
      const id = e.target.getAttribute("data-task-reschedule");
      const due_date = e.target.value || null;
      try {
        await requestJson(`/tasks/${id}`, {
          method: "PATCH",
          body: JSON.stringify({ due_date }),
        });
        await renderTasks(container, { showNotice, clearNotice });
        showNotice("Task rescheduled.", "done");
      } catch (err) {
        showNotice(friendlyErrorMessage(err), "error");
      }
    });
  }

  for (const delBtn of container.querySelectorAll("[data-task-delete]")) {
    delBtn.addEventListener("click", async () => {
      clearNotice();
      const id = delBtn.getAttribute("data-task-delete");
      try {
        await requestJson(`/tasks/${id}`, { method: "DELETE" });
        await renderTasks(container, { showNotice, clearNotice });
      } catch (err) {
        showNotice(friendlyErrorMessage(err), "error");
      }
    });
  }

  // Drag-and-drop rescheduling in Week view
  let draggedTaskId = null;
  for (const card of container.querySelectorAll("[data-drag-task]")) {
    card.addEventListener("dragstart", (e) => {
      draggedTaskId = card.getAttribute("data-drag-task");
      if (e.dataTransfer) {
        e.dataTransfer.setData("text/plain", draggedTaskId);
        e.dataTransfer.effectAllowed = "move";
      }
    });
  }

  for (const col of container.querySelectorAll("[data-drop-date]")) {
    col.addEventListener("dragover", (e) => {
      e.preventDefault();
      col.classList.add("is-drop-target");
    });
    col.addEventListener("dragleave", () => {
      col.classList.remove("is-drop-target");
    });
    col.addEventListener("drop", async (e) => {
      e.preventDefault();
      col.classList.remove("is-drop-target");
      clearNotice();
      const taskId = draggedTaskId || e.dataTransfer?.getData("text/plain");
      const targetDate = col.getAttribute("data-drop-date");
      if (!taskId || !targetDate) return;
      try {
        await requestJson(`/tasks/${taskId}`, {
          method: "PATCH",
          body: JSON.stringify({ due_date: targetDate }),
        });
        await renderTasks(container, { showNotice, clearNotice });
        showNotice(`Moved task to ${formatShortDay(targetDate)}.`, "done");
      } catch (err) {
        showNotice(friendlyErrorMessage(err), "error");
      }
    });
  }

  container.querySelector("#tasks-add-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    const title = container.querySelector("#task-title").value.trim();
    const course_category = container.querySelector("#task-cat").value.trim() || "general";
    const due_date = container.querySelector("#task-due").value || null;
    const priority = container.querySelector("#task-priority").value;
    const minutesRaw = container.querySelector("#task-minutes").value.trim();
    const recurrence = container.querySelector("#task-recur").value;

    const payload = { title, course_category, due_date, priority, recurrence };
    if (minutesRaw !== "") {
      payload.estimated_minutes = Number(minutesRaw);
    }

    try {
      await requestJson("/tasks", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      await renderTasks(container, { showNotice, clearNotice });
      showNotice("Task added.", "done");
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
      if (err.code === "missing_time_estimate") {
        container.querySelector("#task-minutes")?.focus();
      }
    }
  });
}
