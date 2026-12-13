import { useEffect, useState, type ReactNode } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  BookOpen,
  Briefcase,
  ChartLineUp,
  ChatText,
  CheckSquare,
  GearSix,
  Monitor,
  Moon,
  Notebook,
  Plus,
  SidebarSimple,
  Sun,
  SunHorizon,
  Swatches,
  UserCircle,
  X,
} from '@phosphor-icons/react';
import { useTheme } from '../../context/ThemeContext';
import { useToast } from '../../context/ToastContext';
import { ApiError } from '../../lib/api';
import {
  createTask,
  getTodayIstIso,
  listCourses,
  notifyTasksChanged,
  type CourseItem,
  type TaskPriority,
  type TaskRecurrence,
} from '../../lib/sensei';
import { Button, InputField, PaperCard, SelectField, SenseiLogoMark } from '../ui';

const PRIMARY_NAV = [
  { to: '/today', label: 'Today', icon: SunHorizon },
  { to: '/tasks', label: 'Tasks', icon: CheckSquare },
  { to: '/study', label: 'Study', icon: BookOpen },
  { to: '/placement', label: 'Placement', icon: Briefcase },
  { to: '/me', label: 'Me', icon: UserCircle },
] as const;

const SECONDARY_NAV = [
  { to: '/chat', label: 'Chat with Sensei', icon: ChatText },
  { to: '/marks', label: 'Marks & CGPA', icon: ChartLineUp },
  { to: '/review', label: 'Weekly Review', icon: Notebook },
  { to: '/settings', label: 'Settings', icon: GearSix },
  { to: '/styleguide', label: 'Style Guide', icon: Swatches },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [quickAddOpen, setQuickAddOpen] = useState(false);
  const [quickTitle, setQuickTitle] = useState('');
  const [quickMinutes, setQuickMinutes] = useState('');
  const [quickCategory, setQuickCategory] = useState('general');
  const [quickPriority, setQuickPriority] = useState<TaskPriority>('medium');
  const [quickDueDate, setQuickDueDate] = useState(getTodayIstIso);
  const [quickRecurrence, setQuickRecurrence] = useState<TaskRecurrence>('none');
  const [courses, setCourses] = useState<CourseItem[]>([]);
  const [quickSaving, setQuickSaving] = useState(false);
  const [quickError, setQuickError] = useState('');

  const { mode, cycleMode } = useTheme();
  const { pushToast } = useToast();
  const location = useLocation();

  useEffect(() => {
    if (!quickAddOpen) return;
    listCourses()
      .then((rows) => setCourses(rows))
      .catch(() => setCourses([]));
  }, [quickAddOpen]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && quickAddOpen) {
        setQuickAddOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [quickAddOpen]);

  const ThemeIcon = mode === 'dark' ? Moon : mode === 'light' ? Sun : Monitor;
  const themeLabel = mode === 'dark' ? 'Dark' : mode === 'light' ? 'Light' : 'System';

  const handleQuickAddSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickTitle.trim()) {
      setQuickError('Write down the task first.');
      return;
    }
    const mins = Number(quickMinutes);
    if (!quickMinutes.trim() || !Number.isFinite(mins) || mins <= 0) {
      setQuickError('How many minutes will this take? Estimate required.');
      return;
    }

    setQuickError('');
    setQuickSaving(true);
    try {
      const created = await createTask({
        title: quickTitle.trim(),
        course_category: quickCategory,
        due_date: quickDueDate || null,
        priority: quickPriority,
        estimated_minutes: Math.round(mins),
        recurrence: quickRecurrence,
      });
      notifyTasksChanged();
      pushToast(`Added "${created.title}" (${created.estimated_minutes} min).`, 'success');
      setQuickTitle('');
      setQuickMinutes('');
      setQuickCategory('general');
      setQuickPriority('medium');
      setQuickRecurrence('none');
      setQuickAddOpen(false);
    } catch (err) {
      setQuickError(
        err instanceof ApiError ? err.message : "Couldn't save that. Check your connection and try again.",
      );
    } finally {
      setQuickSaving(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      {/* Desktop Left Sidebar */}
      <aside
        aria-label="Primary navigation"
        className={`hidden md:flex md:flex-col md:justify-between md:border-r-[1.5px] md:border-[var(--color-ink)] md:bg-[var(--color-paper-card)] md:transition-[width] md:duration-200 ${
          collapsed ? 'md:w-20' : 'md:w-64'
        }`}
      >
        <div className="flex flex-col gap-5 p-4">
          <div className="flex items-center justify-between gap-2">
            <NavLink to="/today" className="flex items-center gap-2.5 text-[var(--color-ink)] no-underline">
              <SenseiLogoMark size={32} />
              {!collapsed && (
                <div className="flex flex-col leading-tight">
                  <span className="font-heading text-xl font-bold">Sensei</span>
                  <span className="font-note text-base text-[var(--color-ink-muted)]">campus notebook</span>
                </div>
              )}
            </NavLink>
            <button
              type="button"
              onClick={() => setCollapsed((prev) => !prev)}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="press-feedback rounded-[6px] p-1.5 text-[var(--color-ink-muted)] hover:bg-[var(--color-paper-muted)] hover:text-[var(--color-ink)]"
            >
              <SidebarSimple size={18} weight="regular" />
            </button>
          </div>

          <Button
            variant="highlighter"
            size={collapsed ? 'sm' : 'md'}
            onClick={() => setQuickAddOpen(true)}
            aria-label="Quick add task"
            className="w-full"
          >
            <Plus size={18} weight="regular" />
            {!collapsed && <span>Add task</span>}
          </Button>

          <nav className="flex flex-col gap-1" aria-label="Main sections">
            {PRIMARY_NAV.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    `press-feedback flex items-center gap-3 rounded-[6px] px-3 py-2 text-base font-medium no-underline transition-colors ${
                      isActive
                        ? 'border-[1.5px] border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold shadow-[2px_2px_0_var(--color-shadow-ink)]'
                        : 'text-[var(--color-ink)] hover:bg-[var(--color-paper-muted)]'
                    }`
                  }
                >
                  <Icon size={20} weight="regular" className="shrink-0" />
                  {!collapsed && <span>{item.label}</span>}
                </NavLink>
              );
            })}
          </nav>

          <div className="border-t border-[var(--color-border-hairline)] pt-4">
            {!collapsed && (
              <p className="mb-2 px-3 text-xs font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
                Notebook Pages
              </p>
            )}
            <nav className="flex flex-col gap-1" aria-label="Additional pages">
              {SECONDARY_NAV.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    title={collapsed ? item.label : undefined}
                    className={({ isActive }) =>
                      `press-feedback flex items-center gap-3 rounded-[6px] px-3 py-1.5 text-sm font-medium no-underline transition-colors ${
                        isActive
                          ? 'border-[1.5px] border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                          : 'text-[var(--color-ink-muted)] hover:bg-[var(--color-paper-muted)] hover:text-[var(--color-ink)]'
                      }`
                    }
                  >
                    <Icon size={18} weight="regular" className="shrink-0" />
                    {!collapsed && <span>{item.label}</span>}
                  </NavLink>
                );
              })}
            </nav>
          </div>
        </div>

        <div className="border-t border-[var(--color-border-hairline)] p-4">
          <button
            type="button"
            onClick={cycleMode}
            className="press-feedback flex w-full items-center gap-3 rounded-[6px] border-[1.5px] border-[var(--color-border-hairline)] bg-[var(--color-paper)] px-3 py-2 text-sm font-medium text-[var(--color-ink)] hover:border-[var(--color-ink)]"
          >
            <ThemeIcon size={18} weight="regular" className="shrink-0" />
            {!collapsed && <span>Theme: {themeLabel}</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Top Header */}
      <header className="flex items-center justify-between border-b-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] px-4 py-3 md:hidden">
        <NavLink to="/today" className="flex items-center gap-2 text-[var(--color-ink)] no-underline">
          <SenseiLogoMark size={28} />
          <span className="font-heading text-lg font-bold">Sensei</span>
        </NavLink>
        <div className="flex items-center gap-2">
          <NavLink
            to="/chat"
            className="rounded-[6px] border border-[var(--color-border-hairline)] px-2.5 py-1 text-sm font-medium text-[var(--color-ink)] no-underline"
          >
            Chat
          </NavLink>
          <NavLink
            to="/styleguide"
            className="rounded-[6px] border border-[var(--color-border-hairline)] px-2.5 py-1 text-sm font-medium text-[var(--color-ink)] no-underline"
          >
            Guide
          </NavLink>
          <button
            type="button"
            onClick={cycleMode}
            aria-label={`Theme ${themeLabel}`}
            className="press-feedback rounded-[6px] border border-[var(--color-border-hairline)] p-1.5 text-[var(--color-ink)]"
          >
            <ThemeIcon size={18} weight="regular" />
          </button>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-12 md:pt-8">
        <div key={location.pathname} className="page-transition mx-auto max-w-[1120px]">
          {children}
        </div>
      </main>

      {/* Mobile Bottom Tab Bar: Today, Tasks, [+], Study, Placement, Me */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-6 items-center border-t-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] px-1 py-1.5 md:hidden"
      >
        {PRIMARY_NAV.slice(0, 2).map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center gap-0.5 rounded-[6px] py-1 text-[11px] font-medium no-underline ${
                  isActive
                    ? 'bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                    : 'text-[var(--color-ink-muted)]'
                }`
              }
            >
              <Icon size={20} weight="regular" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}

        <div className="flex items-center justify-center">
          <button
            type="button"
            onClick={() => setQuickAddOpen(true)}
            aria-label="Add task"
            className="press-feedback -mt-4 flex h-11 w-11 items-center justify-center rounded-[8px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] shadow-[2px_2px_0_var(--color-ink)]"
          >
            <Plus size={22} weight="bold" />
          </button>
        </div>

        {PRIMARY_NAV.slice(2).map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center gap-0.5 rounded-[6px] py-1 text-[11px] font-medium no-underline ${
                  isActive
                    ? 'bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                    : 'text-[var(--color-ink-muted)]'
                }`
              }
            >
              <Icon size={20} weight="regular" />
              <span>{item.label}</span>
            </NavLink>
          );
        })}
      </nav>

      {/* Quick Add Modal */}
      {quickAddOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="quick-add-heading"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <PaperCard className="w-full max-w-md">
            <div className="mb-4 flex items-center justify-between">
              <h2 id="quick-add-heading" className="text-xl">
                Quick add task
              </h2>
              <button
                type="button"
                aria-label="Close dialog"
                onClick={() => setQuickAddOpen(false)}
                className="press-feedback rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
              >
                <X size={20} weight="regular" />
              </button>
            </div>
            <form onSubmit={handleQuickAddSubmit} className="flex flex-col gap-3.5" noValidate>
              <InputField
                label="What needs doing?"
                placeholder="e.g. Solve 2 array problems without AI"
                value={quickTitle}
                onChange={(e) => setQuickTitle(e.target.value)}
                autoFocus
                required
              />
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <InputField
                  label="Estimated minutes (required)"
                  type="number"
                  min={1}
                  max={600}
                  placeholder="e.g. 45"
                  value={quickMinutes}
                  onChange={(e) => setQuickMinutes(e.target.value)}
                  required
                />
                <SelectField
                  label="Course / category"
                  value={quickCategory}
                  onChange={(e) => setQuickCategory(e.target.value)}
                >
                  <option value="general">general</option>
                  <option value="placement">placement</option>
                  {courses.map((c) => (
                    <option key={c.id} value={c.code}>
                      {c.code} · {c.name}
                    </option>
                  ))}
                </SelectField>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <InputField
                  label="Due date"
                  type="date"
                  value={quickDueDate}
                  onChange={(e) => setQuickDueDate(e.target.value)}
                />
                <SelectField
                  label="Priority"
                  value={quickPriority}
                  onChange={(e) => setQuickPriority(e.target.value as TaskPriority)}
                >
                  <option value="urgent">Urgent</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </SelectField>
                <SelectField
                  label="Repeat"
                  value={quickRecurrence}
                  onChange={(e) => setQuickRecurrence(e.target.value as TaskRecurrence)}
                >
                  <option value="none">One-time</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </SelectField>
              </div>
              {quickError && (
                <p role="alert" className="text-sm font-medium text-[var(--color-pen-red-text)]">
                  {quickError}
                </p>
              )}
              <div className="flex justify-end gap-2 pt-1">
                <Button variant="secondary" onClick={() => setQuickAddOpen(false)}>
                  Cancel
                </Button>
                <Button variant="highlighter" type="submit" disabled={quickSaving}>
                  {quickSaving ? 'Saving...' : 'Save task'}
                </Button>
              </div>
            </form>
          </PaperCard>
        </div>
      )}
    </div>
  );
}
