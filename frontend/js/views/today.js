import { escapeHtml, formatLongDate, friendlyErrorMessage, requestJson, todayIsoDate } from "../api.js";
import { iconSvg } from "../icons.js";

function getGreeting(hour) {
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export async function renderToday(container, { showNotice, clearNotice }) {
  const studentName = localStorage.getItem("sensei_student_name") || "Sharvesh";
  const todayStr = todayIsoDate();
  const now = new Date();

  let plan = null;
  let allTasks = [];

  try {
    const [planResult, tasksResult] = await Promise.allSettled([
      requestJson(`/scheduler/plan/today?plan_date=${todayStr}`),
      requestJson("/tasks"),
    ]);
    if (planResult.status === "fulfilled") {
      plan = planResult.value;
    }
    if (tasksResult.status === "fulfilled") {
      allTasks = tasksResult.value || [];
    } else {
      showNotice(friendlyErrorMessage(tasksResult.reason), "error");
    }
  } catch (err) {
    showNotice(friendlyErrorMessage(err), "error");
  }

  const taskStatusMap = new Map(allTasks.map((t) => [t.id, t]));
  let topThree = [];
  if (plan && Array.isArray(plan.must_do) && plan.must_do.length > 0) {
    topThree = plan.must_do.slice(0, 3).map((item) => {
      const live = taskStatusMap.get(item.task_id);
      return {
        id: item.task_id,
        title: item.title,
        course_category: item.course_category,
        estimated_minutes: item.estimated_minutes,
        status: live ? live.status : "pending",
        note: item.explanation,
      };
    });
  } else {
    topThree = allTasks
      .filter((t) => t.status !== "cancelled")
      .slice(0, 3)
      .map((t) => ({
        id: t.id,
        title: t.title,
        course_category: t.course_category,
        estimated_minutes: t.estimated_minutes,
        status: t.status,
        note: t.due_date ? `Due ${t.due_date}` : "No deadline set",
      }));
  }

  let nextTenLine = "";
  if (plan?.first_action) {
    nextTenLine = plan.first_action;
  } else if (topThree.length > 0) {
    const first = topThree.find((t) => t.status !== "completed") || topThree[0];
    nextTenLine = `Open '${first.title}' and work on the first step for 10 minutes.`;
  } else {
    nextTenLine = "Write down one task you have been putting off and give it a time estimate.";
  }

  const checklistHtml =
    topThree.length === 0
      ? `<div class="empty-state">Nothing planned yet. Add the first thing that's worrying you.</div>`
      : `<ul class="checklist">
          ${topThree
            .map((t) => {
              const done = t.status === "completed";
              return `
                <li class="checklist-item ${done ? "is-done" : ""}">
                  <label class="checklist-left">
                    <input type="checkbox" class="checklist-checkbox" data-toggle-task="${t.id}" ${done ? "checked" : ""} />
                    <div>
                      <div class="item-title">${escapeHtml(t.title)}</div>
                      <div class="item-meta">${escapeHtml(t.course_category)} · ${t.estimated_minutes} min · ${escapeHtml(t.note)}</div>
                    </div>
                  </label>
                  <span class="tag ${done ? "is-done" : ""}">${done ? "Done" : "To do"}</span>
                </li>
              `;
            })
            .join("")}
        </ul>`;

  const overloadHtml =
    plan?.overload?.is_overloaded
      ? `<div class="notice is-error" style="margin-top:1rem;margin-bottom:0;">
           <strong>Schedule overload:</strong> ${escapeHtml(plan.overload.message)}
         </div>`
      : "";

  container.innerHTML = `
    <section class="paper-card">
      <div class="section-header">
        <div>
          <h1>${getGreeting(now.getHours())}, <span id="student-name-display">${escapeHtml(studentName)}</span>.</h1>
          <p class="muted" style="margin-bottom:0;">${escapeHtml(formatLongDate(now))}</p>
        </div>
        <div style="display:flex;gap:0.5rem;flex-wrap:wrap;">
          <button id="edit-name-btn" class="btn-ghost btn-sm" type="button">Edit name</button>
          <button id="rebuild-plan-btn" class="btn-secondary btn-sm" type="button">Build morning plan</button>
        </div>
      </div>

      <h2 style="margin-top:1rem;">Three things for today</h2>
      ${checklistHtml}
      ${overloadHtml}

      <p class="next-ten-line">
        <span class="next-ten-label">Next 10 minutes:</span>
        <span>${escapeHtml(nextTenLine)}</span>
      </p>
    </section>

    <section class="paper-card subtle">
      <h3>Add a task quickly</h3>
      <form id="today-quick-add" class="form-grid">
        <div class="field" style="grid-column: span 2;">
          <label for="quick-title">Task</label>
          <input id="quick-title" type="text" placeholder="e.g. Solve 2 array problems without autocomplete" required />
        </div>
        <div class="field">
          <label for="quick-category">Subject or area</label>
          <input id="quick-category" type="text" value="general" />
        </div>
        <div class="field">
          <label for="quick-minutes">Minutes</label>
          <input id="quick-minutes" type="number" min="5" max="600" placeholder="e.g. 30" />
        </div>
        <div class="field">
          <button class="btn-primary" type="submit">${iconSvg("plus")}<span>Add task</span></button>
        </div>
      </form>
    </section>
  `;

  container.querySelector("#edit-name-btn")?.addEventListener("click", () => {
    const updated = window.prompt("Your first name:", studentName);
    if (updated && updated.trim()) {
      localStorage.setItem("sensei_student_name", updated.trim());
      renderToday(container, { showNotice, clearNotice });
    }
  });

  container.querySelector("#rebuild-plan-btn")?.addEventListener("click", async () => {
    clearNotice();
    const hoursRaw = window.prompt("How many free study hours do you have today?", "4");
    if (hoursRaw === null) return;
    const hours = Number(hoursRaw);
    if (!Number.isFinite(hours) || hours <= 0) {
      showNotice("Please enter a valid number of hours greater than 0.", "error");
      return;
    }
    try {
      await requestJson(`/scheduler/run-morning?plan_date=${todayStr}&free_hours=${hours}`, {
        method: "POST",
      });
      await renderToday(container, { showNotice, clearNotice });
      showNotice("Today's morning plan is ready.", "done");
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
    }
  });

  for (const box of container.querySelectorAll("[data-toggle-task]")) {
    box.addEventListener("change", async (e) => {
      clearNotice();
      const taskId = e.target.getAttribute("data-toggle-task");
      const nextStatus = e.target.checked ? "completed" : "pending";
      try {
        await requestJson(`/tasks/${taskId}`, {
          method: "PATCH",
          body: JSON.stringify({ status: nextStatus }),
        });
        await renderToday(container, { showNotice, clearNotice });
      } catch (err) {
        showNotice(friendlyErrorMessage(err), "error");
        e.target.checked = !e.target.checked;
      }
    });
  }

  container.querySelector("#today-quick-add")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearNotice();
    const title = container.querySelector("#quick-title").value.trim();
    const course_category = container.querySelector("#quick-category").value.trim() || "general";
    const minsRaw = container.querySelector("#quick-minutes").value.trim();
    const payload = {
      title,
      course_category,
      due_date: todayStr,
      priority: "high",
    };
    if (minsRaw !== "") {
      payload.estimated_minutes = Number(minsRaw);
    }

    try {
      await requestJson("/tasks", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      await requestJson(`/scheduler/run-morning?plan_date=${todayStr}`, { method: "POST" }).catch(() => null);
      await renderToday(container, { showNotice, clearNotice });
      showNotice("Task added.", "done");
    } catch (err) {
      showNotice(friendlyErrorMessage(err), "error");
      if (err.code === "missing_time_estimate") {
        container.querySelector("#quick-minutes")?.focus();
      }
    }
  });
}
