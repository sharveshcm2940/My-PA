import { useEffect, useMemo, useState } from 'react';
import { ChartLineUp, Check, PencilSimple, Plus, Trash, X } from '@phosphor-icons/react';
import { Button, HighlighterMark, InputField, SelectField, StampBadge } from './ui';
import { useToast } from '../context/ToastContext';
import { ApiError } from '../lib/api';
import {
  academicsApi,
  type CGPASummary,
  type InternalMarksEntryItem,
  type SemesterRecordItem,
} from '../lib/phase4Api';

function fmt2(value: number | null | undefined, fallback = 'NA'): string {
  if (value === null || value === undefined || Number.isNaN(value)) return fallback;
  return value.toFixed(2);
}

function fmt3(value: number | null | undefined, fallback = '—'): string {
  if (value === null || value === undefined || Number.isNaN(value)) return fallback;
  return value.toFixed(3);
}

function parseNullableNum(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  return Number.isFinite(num) ? num : null;
}

export function InternalMarksLedger({
  entries,
  onChanged,
  defaultSemester,
}: {
  entries: InternalMarksEntryItem[];
  onChanged?: () => Promise<void> | void;
  defaultSemester?: number;
}) {
  const { pushToast } = useToast();

  const availableSemesters = useMemo(() => {
    const sems = new Set<number>(entries.map((e) => e.semester));
    if (sems.size === 0 && defaultSemester) sems.add(defaultSemester);
    return Array.from(sems).sort((a, b) => b - a);
  }, [entries, defaultSemester]);

  const preferredSemester =
    defaultSemester && availableSemesters.includes(defaultSemester)
      ? defaultSemester
      : availableSemesters[0] ?? defaultSemester ?? 6;

  const [selectedSemester, setSelectedSemester] = useState<number>(preferredSemester);
  const [selectedEntryId, setSelectedEntryId] = useState<number | null>(null);

  useEffect(() => {
    if (availableSemesters.length > 0 && !availableSemesters.includes(selectedSemester)) {
      setSelectedSemester(preferredSemester);
    }
  }, [availableSemesters, preferredSemester, selectedSemester]);

  const visibleEntries = useMemo(() => {
    const filtered = entries.filter((e) => e.semester === selectedSemester);
    return filtered.length > 0 ? filtered : entries;
  }, [entries, selectedSemester]);

  const activeSession = visibleEntries[0]?.session_label ?? 'MAY-27';
  const activeSemester = visibleEntries[0]?.semester ?? selectedSemester;

  // Add row form
  const [showAdd, setShowAdd] = useState(false);
  const [addSession, setAddSession] = useState(activeSession);
  const [addSemester, setAddSemester] = useState(String(activeSemester));
  const [addCode, setAddCode] = useState('');
  const [addName, setAddName] = useState('');
  const [addSubid, setAddSubid] = useState('1');
  const [addCourseno, setAddCourseno] = useState('');
  const [addCat1, setAddCat1] = useState('');
  const [addAssign1, setAddAssign1] = useState('');
  const [addCat2, setAddCat2] = useState('');
  const [addAssign2, setAddAssign2] = useState('');
  const [addCat3, setAddCat3] = useState('');
  const [addAssign3, setAddAssign3] = useState('');
  const [addModel, setAddModel] = useState('');
  const [savingAdd, setSavingAdd] = useState(false);

  // Inline row edit state
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<{
    course_code: string;
    course_name: string;
    courseno: string;
    cat1: string;
    assign1: string;
    cat2: string;
    assign2: string;
    cat3: string;
    assign3: string;
    model_exam: string;
  }>({
    course_code: '',
    course_name: '',
    courseno: '',
    cat1: '',
    assign1: '',
    cat2: '',
    assign2: '',
    cat3: '',
    assign3: '',
    model_exam: '',
  });
  const [savingEdit, setSavingEdit] = useState(false);

  const focusedEntry =
    visibleEntries.find((e) => e.id === selectedEntryId) ?? visibleEntries[0] ?? null;
  const hasAnyNumericScore = useMemo(
    () =>
      visibleEntries.some(
        (r) => r.cat_avg_50 !== null || r.assign_avg_50 !== null || r.model_exam !== null,
      ),
    [visibleEntries],
  );

  const startEdit = (row: InternalMarksEntryItem) => {
    setEditingId(row.id);
    setEditDraft({
      course_code: row.course_code,
      course_name: row.course_name,
      courseno: row.courseno ?? '',
      cat1: row.cat1 !== null ? String(row.cat1) : '',
      assign1: row.assign1 !== null ? String(row.assign1) : '',
      cat2: row.cat2 !== null ? String(row.cat2) : '',
      assign2: row.assign2 !== null ? String(row.assign2) : '',
      cat3: row.cat3 !== null ? String(row.cat3) : '',
      assign3: row.assign3 !== null ? String(row.assign3) : '',
      model_exam: row.model_exam !== null ? String(row.model_exam) : '',
    });
  };

  const saveEdit = async (entryId: number) => {
    setSavingEdit(true);
    try {
      await academicsApi.updateInternalMarks(entryId, {
        course_code: editDraft.course_code.trim().toUpperCase() || undefined,
        course_name: editDraft.course_name.trim() || undefined,
        courseno: editDraft.courseno.trim(),
        cat1: parseNullableNum(editDraft.cat1),
        assign1: parseNullableNum(editDraft.assign1),
        cat2: parseNullableNum(editDraft.cat2),
        assign2: parseNullableNum(editDraft.assign2),
        cat3: parseNullableNum(editDraft.cat3),
        assign3: parseNullableNum(editDraft.assign3),
        model_exam: parseNullableNum(editDraft.model_exam),
      });
      setEditingId(null);
      pushToast('Internal marks updated.', 'success');
      await onChanged?.();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Could not update internal marks.', 'error');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addCode.trim() || !addName.trim()) return;
    setSavingAdd(true);
    try {
      await academicsApi.upsertInternalMarks({
        session_label: addSession.trim() || 'DEC-26',
        semester: Number(addSemester) || 6,
        course_code: addCode.trim().toUpperCase(),
        course_name: addName.trim(),
        cat1: parseNullableNum(addCat1),
        assign1: parseNullableNum(addAssign1),
        cat2: parseNullableNum(addCat2),
        assign2: parseNullableNum(addAssign2),
        cat3: parseNullableNum(addCat3),
        assign3: parseNullableNum(addAssign3),
        model_exam: parseNullableNum(addModel),
        subid: Number(addSubid) || 1,
        courseno: addCourseno.trim(),
      });
      setSelectedSemester(Number(addSemester) || 6);
      setAddCode('');
      setAddName('');
      setAddCourseno('');
      setAddCat1('');
      setAddAssign1('');
      setAddCat2('');
      setAddAssign2('');
      setAddCat3('');
      setAddAssign3('');
      setAddModel('');
      setShowAdd(false);
      pushToast('Internal marks row saved.', 'success');
      await onChanged?.();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Could not save internal marks.', 'error');
    } finally {
      setSavingAdd(false);
    }
  };

  const handleDelete = async (row: InternalMarksEntryItem) => {
    try {
      await academicsApi.deleteInternalMarks(row.id);
      pushToast(`Removed ${row.course_code} internal row.`, 'info');
      await onChanged?.();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Could not remove internal row.', 'error');
    }
  };

  // Chart dimensions for Internal Marks bar graph
  const chartW = 680;
  const chartH = 228;
  const padL = 36;
  const padR = 18;
  const padT = 22;
  const padB = 46;
  const plotW = chartW - padL - padR;
  const plotH = chartH - padT - padB;
  const maxY = 50;

  return (
    <section aria-labelledby="internals-ledger-heading" className="flex flex-col gap-4">
      <div className="paper-card p-5">
        <div className="flex flex-col justify-between gap-3 border-b border-[var(--color-border-hairline)] pb-4 sm:flex-row sm:items-end">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
              Session : <strong className="text-[var(--color-sky-blue)]">{activeSession}</strong>
              {' · '}
              Semester :{' '}
              <strong className="tabular-nums text-[var(--color-sky-blue)]">
                {String(activeSemester).padStart(2, '0')}
              </strong>
            </span>
            <h2 id="internals-ledger-heading" className="mt-0.5 text-2xl">
              <HighlighterMark>Internal assessment sheet</HighlighterMark>
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {availableSemesters.length > 1 && (
              <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Select internals semester">
                {availableSemesters.map((sem) => (
                  <button
                    key={sem}
                    type="button"
                    onClick={() => {
                      const nextRows = entries.filter((e) => e.semester === sem);
                      setSelectedSemester(sem);
                      setSelectedEntryId(null);
                      setAddSemester(String(sem));
                      setAddSession(nextRows[0]?.session_label ?? (sem === 6 ? 'MAY-27' : 'DEC-26'));
                    }}
                    className={`rounded-[6px] border px-2.5 py-1 text-xs font-semibold tabular-nums ${
                      activeSemester === sem
                        ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)]'
                        : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink)]'
                    }`}
                  >
                    Sem {String(sem).padStart(2, '0')}
                  </button>
                ))}
              </div>
            )}
            <Button variant="secondary" size="sm" onClick={() => setShowAdd((prev) => !prev)}>
              <Plus size={14} weight="regular" />
              <span>{showAdd ? 'Close form' : 'Add subject'}</span>
            </Button>
          </div>
        </div>

        {showAdd && (
          <form
            onSubmit={handleAdd}
            className="mt-4 grid gap-3 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3.5 sm:grid-cols-12"
          >
            <div className="sm:col-span-2">
              <InputField
                label="Session"
                value={addSession}
                onChange={(e) => setAddSession(e.target.value)}
                placeholder="MAY-26"
                required
              />
            </div>
            <div className="sm:col-span-2">
              <InputField
                label="Semester"
                type="number"
                min={1}
                max={16}
                value={addSemester}
                onChange={(e) => setAddSemester(e.target.value)}
                required
              />
            </div>
            <div className="sm:col-span-2">
              <InputField
                label="Code"
                value={addCode}
                onChange={(e) => setAddCode(e.target.value)}
                placeholder="IT22601"
                required
              />
            </div>
            <div className="sm:col-span-4">
              <InputField
                label="Subject name"
                value={addName}
                onChange={(e) => setAddName(e.target.value)}
                placeholder="Machine Learning Algorithms"
                required
              />
            </div>
            <div className="sm:col-span-1">
              <SelectField label="SUBID" value={addSubid} onChange={(e) => setAddSubid(e.target.value)}>
                <option value="1">1 (Th)</option>
                <option value="2">2 (Lab)</option>
              </SelectField>
            </div>
            <div className="sm:col-span-1">
              <InputField
                label="Course #"
                value={addCourseno}
                onChange={(e) => setAddCourseno(e.target.value)}
                placeholder="7158"
              />
            </div>

            <div className="sm:col-span-2">
              <InputField label="CAT-1" type="number" step="0.5" min={0} max={100} value={addCat1} onChange={(e) => setAddCat1(e.target.value)} />
            </div>
            <div className="sm:col-span-2">
              <InputField label="ASSIGN-1" type="number" step="0.5" min={0} max={100} value={addAssign1} onChange={(e) => setAddAssign1(e.target.value)} />
            </div>
            <div className="sm:col-span-2">
              <InputField label="CAT-2" type="number" step="0.5" min={0} max={100} value={addCat2} onChange={(e) => setAddCat2(e.target.value)} />
            </div>
            <div className="sm:col-span-2">
              <InputField label="ASSIGN-2" type="number" step="0.5" min={0} max={100} value={addAssign2} onChange={(e) => setAddAssign2(e.target.value)} />
            </div>
            <div className="sm:col-span-2">
              <InputField label="CAT-3" type="number" step="0.5" min={0} max={100} value={addCat3} onChange={(e) => setAddCat3(e.target.value)} />
            </div>
            <div className="sm:col-span-2">
              <InputField label="ASSIGN-3" type="number" step="0.5" min={0} max={100} value={addAssign3} onChange={(e) => setAddAssign3(e.target.value)} />
            </div>

            <div className="sm:col-span-3">
              <InputField label="Model Exam (/100)" type="number" step="0.5" min={0} max={100} value={addModel} onChange={(e) => setAddModel(e.target.value)} />
            </div>
            <div className="flex items-end justify-end sm:col-span-9">
              <Button variant="highlighter" size="sm" type="submit" disabled={savingAdd}>
                {savingAdd ? 'Saving...' : 'Save internal row'}
              </Button>
            </div>
          </form>
        )}

        {visibleEntries.length === 0 ? (
          <p className="mt-4 text-sm text-[var(--color-ink-muted)]">
            No internal marks recorded yet. Use Add subject above to log CAT and assignment scores.
          </p>
        ) : (
          <div className="mt-4 grid gap-5 xl:grid-cols-12">
            {/* ERP Grouped Sheet */}
            <div className="overflow-x-auto rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] xl:col-span-7">
              <table className="w-full min-w-[740px] border-collapse text-xs">
                <thead>
                  <tr className="bg-[var(--color-sky-blue)] text-white">
                    <th rowSpan={2} className="border border-white/25 px-3 py-2 text-left font-bold">
                      Subject Code -- Subject Name
                    </th>
                    <th colSpan={2} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                      CAT-1
                    </th>
                    <th colSpan={2} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                      CAT-2
                    </th>
                    <th colSpan={2} className="border border-white/25 px-2 py-1.5 text-center font-bold">
                      CAT-3
                    </th>
                    <th rowSpan={2} className="border border-white/25 px-2 py-2 text-center font-bold">
                      MODEL EXAM
                    </th>
                    <th rowSpan={2} className="border border-white/25 px-2 py-2 text-center font-bold">
                      SUBID
                    </th>
                    <th rowSpan={2} className="border border-white/25 px-2 py-2 text-center font-bold">
                      COURSENO
                    </th>
                    <th rowSpan={2} className="border border-white/25 px-2 py-2 text-center font-bold">
                      FA /40
                    </th>
                    <th rowSpan={2} className="border border-white/25 px-2 py-2 text-center font-bold">
                      Edit
                    </th>
                  </tr>
                  <tr className="bg-[var(--color-sky-blue)] text-white">
                    <th className="border border-white/25 px-1.5 py-1 text-center font-semibold">CAT-1</th>
                    <th className="border border-white/25 px-1.5 py-1 text-center font-semibold">ASSIGN-1</th>
                    <th className="border border-white/25 px-1.5 py-1 text-center font-semibold">CAT-2</th>
                    <th className="border border-white/25 px-1.5 py-1 text-center font-semibold">ASSIGN-2</th>
                    <th className="border border-white/25 px-1.5 py-1 text-center font-semibold">CAT-3</th>
                    <th className="border border-white/25 px-1.5 py-1 text-center font-semibold">ASSIGN-3</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleEntries.map((row) => {
                    const isEditing = editingId === row.id;
                    const isSelected = focusedEntry?.id === row.id;
                    return (
                      <tr
                        key={row.id}
                        onClick={() => setSelectedEntryId(row.id)}
                        className={`cursor-pointer border-b border-[var(--color-border-hairline)] transition-colors ${
                          isSelected
                            ? 'bg-[var(--color-highlighter)]/20'
                            : 'hover:bg-[var(--color-paper-muted)]/60'
                        }`}
                      >
                        <td className="px-3 py-2 font-medium text-[var(--color-ink)]">
                          {isEditing ? (
                            <div className="flex flex-wrap gap-1.5" onClick={(ev) => ev.stopPropagation()}>
                              <input
                                aria-label={`${row.course_code} code`}
                                type="text"
                                value={editDraft.course_code}
                                onChange={(ev) =>
                                  setEditDraft((prev) => ({ ...prev, course_code: ev.target.value }))
                                }
                                className="w-20 rounded border border-[var(--color-ink)] bg-white px-1.5 py-0.5 text-xs font-bold uppercase"
                              />
                              <input
                                aria-label={`${row.course_code} name`}
                                type="text"
                                value={editDraft.course_name}
                                onChange={(ev) =>
                                  setEditDraft((prev) => ({ ...prev, course_name: ev.target.value }))
                                }
                                className="min-w-[140px] flex-1 rounded border border-[var(--color-ink)] bg-white px-1.5 py-0.5 text-xs"
                              />
                            </div>
                          ) : (
                            <>
                              <span className="font-bold">{row.course_code}</span> -- {row.course_name}
                            </>
                          )}
                        </td>
                        {isEditing ? (
                          <>
                            {(
                              ['cat1', 'assign1', 'cat2', 'assign2', 'cat3', 'assign3', 'model_exam'] as const
                            ).map((field) => (
                              <td
                                key={field}
                                className="px-1 py-1 text-center"
                                onClick={(ev) => ev.stopPropagation()}
                              >
                                <input
                                  aria-label={`${row.course_code} ${field}`}
                                  type="number"
                                  step="0.5"
                                  min={0}
                                  max={100}
                                  value={editDraft[field]}
                                  onChange={(ev) =>
                                    setEditDraft((prev) => ({ ...prev, [field]: ev.target.value }))
                                  }
                                  className="tabular-nums w-14 rounded border border-[var(--color-ink)] bg-white px-1 py-0.5 text-center text-xs"
                                />
                              </td>
                            ))}
                          </>
                        ) : (
                          <>
                            <td className="tabular-nums px-2 py-2 text-center">{fmt2(row.cat1, '—')}</td>
                            <td className="tabular-nums px-2 py-2 text-center text-[var(--color-ink-muted)]">
                              {fmt2(row.assign1, row.subid === 2 ? 'NA' : '—')}
                            </td>
                            <td className="tabular-nums px-2 py-2 text-center">{fmt2(row.cat2, '—')}</td>
                            <td className="tabular-nums px-2 py-2 text-center text-[var(--color-ink-muted)]">
                              {fmt2(row.assign2, row.subid === 2 ? 'NA' : '—')}
                            </td>
                            <td className="tabular-nums px-2 py-2 text-center">{fmt2(row.cat3, '—')}</td>
                            <td className="tabular-nums px-2 py-2 text-center text-[var(--color-ink-muted)]">
                              {fmt2(row.assign3, row.subid === 2 ? 'NA' : '—')}
                            </td>
                            <td className="tabular-nums px-2 py-2 text-center font-medium">
                              {fmt2(row.model_exam, row.subid === 1 ? 'NA' : '—')}
                            </td>
                          </>
                        )}
                        <td className="tabular-nums px-2 py-2 text-center">{row.subid}</td>
                        <td className="tabular-nums px-2 py-2 text-center text-[var(--color-ink-muted)]" onClick={(ev) => isEditing && ev.stopPropagation()}>
                          {isEditing ? (
                            <input
                              aria-label={`${row.course_code} courseno`}
                              type="text"
                              value={editDraft.courseno}
                              onChange={(ev) =>
                                setEditDraft((prev) => ({ ...prev, courseno: ev.target.value }))
                              }
                              className="tabular-nums w-14 rounded border border-[var(--color-ink)] bg-white px-1 py-0.5 text-center text-xs"
                            />
                          ) : (
                            row.courseno || '—'
                          )}
                        </td>
                        <td className="tabular-nums px-2 py-2 text-center font-bold text-[var(--color-ink)]">
                          {row.fa_out_of_40 !== null ? row.fa_out_of_40.toFixed(1) : '—'}
                        </td>
                        <td
                          className="px-2 py-2 text-center"
                          onClick={(ev) => ev.stopPropagation()}
                        >
                          {isEditing ? (
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                aria-label={`Save ${row.course_code}`}
                                disabled={savingEdit}
                                onClick={() => saveEdit(row.id)}
                                className="rounded border border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] p-1 text-[var(--color-margin-green-text)]"
                              >
                                <Check size={13} weight="bold" />
                              </button>
                              <button
                                type="button"
                                aria-label={`Cancel editing ${row.course_code}`}
                                onClick={() => setEditingId(null)}
                                className="rounded border border-[var(--color-border-hairline)] p-1 text-[var(--color-ink-muted)]"
                              >
                                <X size={13} weight="bold" />
                              </button>
                            </div>
                          ) : (
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                aria-label={`Edit ${row.course_code}`}
                                onClick={() => startEdit(row)}
                                className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
                              >
                                <PencilSimple size={14} weight="regular" />
                              </button>
                              <button
                                type="button"
                                aria-label={`Delete ${row.course_code}`}
                                onClick={() => handleDelete(row)}
                                className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-pen-red)]"
                              >
                                <Trash size={14} weight="regular" />
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Companion Internal Marks Graph */}
            <div className="flex flex-col justify-between rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-4 xl:col-span-5">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-base font-bold">Internal score graph</h3>
                    <p className="text-xs text-[var(--color-ink-muted)]">
                      CAT average (/50), Assignment average (/50), and scaled SVCE FA (/40)
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-3 text-[11px] font-medium">
                    <span className="inline-flex items-center gap-1">
                      <span className="inline-block h-2.5 w-2.5 rounded-xs border border-[var(--color-ink)] bg-[var(--color-ink)]" />
                      CAT avg
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="inline-block h-2.5 w-2.5 rounded-xs border border-[var(--color-ink)] bg-[var(--color-sky-blue)]" />
                      Assign / Model
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <span className="inline-block h-2.5 w-2.5 rounded-xs border border-[var(--color-ink)] bg-[var(--color-highlighter)]" />
                      FA /40
                    </span>
                  </div>
                </div>

                <svg
                  viewBox={`0 0 ${chartW} ${chartH}`}
                  className="mt-3 h-auto w-full"
                  role="img"
                  aria-label="Internal assessment scores by subject bar chart"
                >
                  {[0, 10, 20, 30, 40, 50].map((tick) => {
                    const y = padT + ((maxY - tick) / maxY) * plotH;
                    return (
                      <g key={tick}>
                        <line
                          x1={padL}
                          y1={y}
                          x2={chartW - padR}
                          y2={y}
                          stroke="var(--color-border-hairline)"
                          strokeWidth="1"
                          strokeDasharray={tick === 0 ? undefined : '3 3'}
                        />
                        <text
                          x={padL - 6}
                          y={y + 4}
                          textAnchor="end"
                          fill="var(--color-ink-muted)"
                          fontSize="10"
                          className="tabular-nums"
                        >
                          {tick}
                        </text>
                      </g>
                    );
                  })}

                  {visibleEntries.map((row, idx) => {
                    const groupW = plotW / Math.max(visibleEntries.length, 1);
                    const gx = padL + idx * groupW;
                    const barW = Math.min(14, Math.max(8, (groupW - 14) / 3));
                    const gap = 3;
                    const barsTotalW = barW * 3 + gap * 2;
                    const startX = gx + (groupW - barsTotalW) / 2;
                    const baselineY = padT + plotH;

                    const catVal = row.cat_avg_50;
                    // For labs with no assignments, plot Model Exam normalized to /50 so scale matches
                    const secondVal =
                      row.assign_avg_50 !== null
                        ? row.assign_avg_50
                        : row.model_exam !== null
                          ? row.model_exam / 2
                          : null;
                    const faVal = row.fa_out_of_40;
                    const isActive = focusedEntry?.id === row.id;

                    const hFor = (val: number) => Math.max(3, (Math.min(maxY, val) / maxY) * plotH);

                    return (
                      <g
                        key={row.id}
                        className="cursor-pointer"
                        onClick={() => setSelectedEntryId(row.id)}
                      >
                        {isActive && (
                          <rect
                            x={gx + 2}
                            y={padT}
                            width={Math.max(groupW - 4, 16)}
                            height={plotH}
                            rx={4}
                            fill="var(--color-highlighter)"
                            fillOpacity={0.18}
                          />
                        )}
                        {catVal !== null && catVal > 0 && (
                          <rect
                            x={startX}
                            y={baselineY - hFor(catVal)}
                            width={barW}
                            height={hFor(catVal)}
                            rx={2}
                            fill="var(--color-ink)"
                          />
                        )}
                        {secondVal !== null && secondVal > 0 && (
                          <rect
                            x={startX + barW + gap}
                            y={baselineY - hFor(secondVal)}
                            width={barW}
                            height={hFor(secondVal)}
                            rx={2}
                            fill="var(--color-sky-blue)"
                          />
                        )}
                        {faVal !== null && faVal > 0 && (
                          <rect
                            x={startX + (barW + gap) * 2}
                            y={baselineY - hFor(faVal)}
                            width={barW}
                            height={hFor(faVal)}
                            rx={2}
                            fill="var(--color-highlighter)"
                            stroke="var(--color-ink)"
                            strokeWidth="1"
                          />
                        )}
                        <text
                          x={gx + groupW / 2}
                          y={baselineY + 14}
                          textAnchor="middle"
                          fill="var(--color-ink)"
                          fontSize="9.5"
                          fontWeight={isActive ? '700' : '600'}
                        >
                          {row.course_code}
                        </text>
                        <text
                          x={gx + groupW / 2}
                          y={baselineY + 26}
                          textAnchor="middle"
                          fill="var(--color-ink-muted)"
                          fontSize="9"
                          className="tabular-nums"
                        >
                          {row.fa_out_of_40 !== null
                            ? `FA ${row.fa_out_of_40.toFixed(1)}`
                            : row.model_exam !== null
                              ? `M ${row.model_exam.toFixed(0)}`
                              : 'Pending'}
                        </text>
                      </g>
                    );
                  })}
                  {!hasAnyNumericScore && (
                    <g>
                      <rect
                        x={padL + 14}
                        y={padT + plotH * 0.32}
                        width={plotW - 28}
                        height={44}
                        rx={6}
                        fill="var(--color-paper-card)"
                        stroke="var(--color-border-hairline)"
                      />
                      <text
                        x={padL + plotW / 2}
                        y={padT + plotH * 0.32 + 26}
                        textAnchor="middle"
                        fill="var(--color-ink-muted)"
                        fontSize="11.5"
                        fontWeight="600"
                      >
                        No {activeSession} marks logged yet — click Edit on any row to add CAT / Assign scores.
                      </text>
                    </g>
                  )}
                </svg>
              </div>

              {focusedEntry && (
                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] px-3 py-2 text-xs">
                  <div>
                    <span className="font-bold text-[var(--color-ink)]">
                      {focusedEntry.course_code} · {focusedEntry.course_name}
                    </span>
                    <p className="mt-0.5 text-[var(--color-ink-muted)] tabular-nums">
                      CAT avg {fmt2(focusedEntry.cat_avg_50, '—')}/50
                      {focusedEntry.assign_avg_50 !== null
                        ? ` · Assign avg ${fmt2(focusedEntry.assign_avg_50, '—')}/50`
                        : ''}
                      {focusedEntry.model_exam !== null
                        ? ` · Model ${fmt2(focusedEntry.model_exam, '—')}/100`
                        : ''}
                    </p>
                  </div>
                  <StampBadge variant={focusedEntry.subid === 2 ? 'info' : 'done'} className="tabular-nums">
                    {focusedEntry.fa_out_of_40 !== null
                      ? `FA ${focusedEntry.fa_out_of_40.toFixed(1)}/40`
                      : focusedEntry.subid === 2
                        ? `LAB CAT ${fmt2(focusedEntry.cat_avg_50, '—')}/50`
                        : 'AWAITING SCORES'}
                  </StampBadge>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

export function SemesterResultsLedger({
  semesters,
  cgpaSummary,
  targetCgpa,
  onChanged,
}: {
  semesters: SemesterRecordItem[];
  cgpaSummary: CGPASummary | null;
  targetCgpa?: number | null;
  onChanged?: () => Promise<void> | void;
}) {
  const { pushToast } = useToast();

  // Merge exact semester records (ordered descending for table, ascending for chart)
  const mergedRows = useMemo(() => {
    const map = new Map<
      number,
      {
        semester: number;
        total_credits: number;
        earned_credits: number;
        sgpa: number;
        cumulative_cgpa: number | null;
        isPersistedRecord: boolean;
      }
    >();

    for (const s of cgpaSummary?.semesters ?? []) {
      map.set(s.semester, {
        semester: s.semester,
        total_credits: s.credits,
        earned_credits: s.earned_credits ?? s.credits,
        sgpa: s.sgpa,
        cumulative_cgpa: s.cumulative_cgpa ?? null,
        isPersistedRecord: false,
      });
    }

    for (const r of semesters) {
      const summarySem = cgpaSummary?.semesters.find((s) => s.semester === r.semester);
      map.set(r.semester, {
        semester: r.semester,
        total_credits: r.total_credits,
        earned_credits: r.earned_credits ?? r.total_credits,
        sgpa: r.sgpa,
        cumulative_cgpa: r.cumulative_cgpa ?? summarySem?.cumulative_cgpa ?? null,
        isPersistedRecord: true,
      });
    }

    const asc = Array.from(map.values()).sort((a, b) => a.semester - b.semester);
    // Compute cumulative fallback if missing on any row
    let runPts = 0;
    let runCreds = 0;
    for (const row of asc) {
      runPts += row.total_credits * row.sgpa;
      runCreds += row.total_credits;
      if (row.cumulative_cgpa === null && runCreds > 0) {
        row.cumulative_cgpa = Math.round((runPts / runCreds) * 1000) / 1000;
      }
    }
    return asc;
  }, [semesters, cgpaSummary]);

  const descRows = useMemo(() => [...mergedRows].sort((a, b) => b.semester - a.semester), [mergedRows]);
  const [selectedSem, setSelectedSem] = useState<number | null>(null);

  const focusedRow =
    mergedRows.find((r) => r.semester === selectedSem) ?? descRows[0] ?? null;

  // Add / Edit state
  const [showAdd, setShowAdd] = useState(false);
  const [addSem, setAddSem] = useState('6');
  const [addTotalCr, setAddTotalCr] = useState('22');
  const [addEarnedCr, setAddEarnedCr] = useState('22');
  const [addGpa, setAddGpa] = useState('');
  const [addCgpa, setAddCgpa] = useState('');
  const [savingAdd, setSavingAdd] = useState(false);

  const [editingSem, setEditingSem] = useState<number | null>(null);
  const [editTotalCr, setEditTotalCr] = useState('');
  const [editEarnedCr, setEditEarnedCr] = useState('');
  const [editGpa, setEditGpa] = useState('');
  const [editCgpa, setEditCgpa] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);

  const handleAddSemester = async (e: React.FormEvent) => {
    e.preventDefault();
    const semNum = Number(addSem);
    const totNum = Number(addTotalCr);
    const gpaNum = Number(addGpa);
    if (!Number.isFinite(semNum) || !Number.isFinite(totNum) || !Number.isFinite(gpaNum)) return;
    setSavingAdd(true);
    try {
      await academicsApi.createSemester({
        semester: semNum,
        total_credits: totNum,
        earned_credits: parseNullableNum(addEarnedCr) ?? totNum,
        sgpa: gpaNum,
        cumulative_cgpa: parseNullableNum(addCgpa),
        status: 'completed',
      });
      setShowAdd(false);
      setAddGpa('');
      setAddCgpa('');
      pushToast(`Semester ${semNum} result saved.`, 'success');
      await onChanged?.();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Could not save semester result.', 'error');
    } finally {
      setSavingAdd(false);
    }
  };

  const handleSaveEdit = async (sem: number) => {
    const totNum = Number(editTotalCr);
    const gpaNum = Number(editGpa);
    if (!Number.isFinite(totNum) || !Number.isFinite(gpaNum)) return;
    setSavingEdit(true);
    try {
      await academicsApi.updateSemester(sem, {
        total_credits: totNum,
        earned_credits: parseNullableNum(editEarnedCr) ?? totNum,
        sgpa: gpaNum,
        cumulative_cgpa: parseNullableNum(editCgpa),
      });
      setEditingSem(null);
      pushToast(`Semester ${sem} updated.`, 'success');
      await onChanged?.();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Could not update semester.', 'error');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleDeleteSem = async (sem: number) => {
    try {
      await academicsApi.deleteSemester(sem);
      pushToast(`Removed semester ${sem} record.`, 'info');
      await onChanged?.();
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Could not delete semester.', 'error');
    }
  };

  // Chart geometry
  const width = 580;
  const height = 240;
  const padL = 40;
  const padR = 26;
  const padT = 24;
  const padB = 42;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;
  const minY = 6.0;
  const maxY = 8.5;

  const dynamicMaxY = useMemo(() => {
    const values = mergedRows.flatMap((r) => [r.sgpa, r.cumulative_cgpa ?? r.sgpa]);
    if (targetCgpa) values.push(targetCgpa);
    const peak = Math.max(...values, 8.0);
    return Math.min(10.0, Math.ceil((peak + 0.3) * 2) / 2);
  }, [mergedRows, targetCgpa]);

  const dynamicMinY = useMemo(() => {
    const values = mergedRows.flatMap((r) => [r.sgpa, r.cumulative_cgpa ?? r.sgpa]);
    const low = Math.min(...values, 6.5);
    return Math.max(0.0, Math.floor((low - 0.4) * 2) / 2);
  }, [mergedRows]);

  const yLow = mergedRows.length > 0 ? dynamicMinY : minY;
  const yHigh = mergedRows.length > 0 ? Math.max(yLow + 1.0, dynamicMaxY) : maxY;
  const maxCredits = Math.max(...mergedRows.map((r) => r.total_credits), 25);

  const xFor = (idx: number) =>
    mergedRows.length === 1
      ? padL + plotW / 2
      : padL + (idx / (mergedRows.length - 1)) * plotW;

  const yFor = (val: number) => {
    const clamped = Math.max(yLow, Math.min(yHigh, val));
    return padT + ((yHigh - clamped) / (yHigh - yLow)) * plotH;
  };

  const gpaPoints = mergedRows.map((r, idx) => `${xFor(idx).toFixed(1)},${yFor(r.sgpa).toFixed(1)}`).join(' ');
  const cgpaPoints = mergedRows
    .filter((r) => r.cumulative_cgpa !== null)
    .map((r) => {
      const idx = mergedRows.indexOf(r);
      return `${xFor(idx).toFixed(1)},${yFor(r.cumulative_cgpa as number).toFixed(1)}`;
    })
    .join(' ');

  const yTicks = useMemo(() => {
    const steps = 4;
    const arr: number[] = [];
    for (let i = 0; i <= steps; i++) {
      arr.push(yLow + ((yHigh - yLow) * i) / steps);
    }
    return arr;
  }, [yLow, yHigh]);

  return (
    <section aria-labelledby="semester-results-heading" className="paper-card p-5">
      <div className="flex flex-col justify-between gap-3 border-b border-[var(--color-border-hairline)] pb-4 sm:flex-row sm:items-end">
        <div>
          <span className="text-xs font-bold uppercase tracking-wider text-[var(--color-ink-muted)]">
            Semester-by-semester progression
          </span>
          <h2 id="semester-results-heading" className="mt-0.5 text-2xl">
            <HighlighterMark>Result details &amp; GPA graph</HighlighterMark>
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <StampBadge variant="info" className="tabular-nums">
            {cgpaSummary?.completed_credits?.toFixed(2) ?? '0.00'} CREDITS
          </StampBadge>
          {focusedRow?.cumulative_cgpa !== null && focusedRow?.cumulative_cgpa !== undefined && (
            <StampBadge variant="done" className="tabular-nums">
              CGPA {fmt3(cgpaSummary?.official_cgpa ?? focusedRow.cumulative_cgpa)}
            </StampBadge>
          )}
          <Button variant="secondary" size="sm" onClick={() => setShowAdd((prev) => !prev)}>
            <Plus size={14} weight="regular" />
            <span>{showAdd ? 'Close form' : 'Add semester'}</span>
          </Button>
        </div>
      </div>

      {showAdd && (
        <form
          onSubmit={handleAddSemester}
          className="mt-4 grid gap-3 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3.5 sm:grid-cols-12"
        >
          <div className="sm:col-span-2">
            <InputField
              label="Semester"
              type="number"
              min={1}
              max={16}
              value={addSem}
              onChange={(e) => setAddSem(e.target.value)}
              required
            />
          </div>
          <div className="sm:col-span-2">
            <InputField
              label="Total credits"
              type="number"
              step="0.5"
              min={0.5}
              value={addTotalCr}
              onChange={(e) => setAddTotalCr(e.target.value)}
              required
            />
          </div>
          <div className="sm:col-span-2">
            <InputField
              label="Earned credits"
              type="number"
              step="0.5"
              min={0}
              value={addEarnedCr}
              onChange={(e) => setAddEarnedCr(e.target.value)}
            />
          </div>
          <div className="sm:col-span-2">
            <InputField
              label="GPA"
              type="number"
              step="0.001"
              min={0}
              max={10}
              value={addGpa}
              onChange={(e) => setAddGpa(e.target.value)}
              placeholder="7.650"
              required
            />
          </div>
          <div className="sm:col-span-2">
            <InputField
              label="CGPA (optional)"
              type="number"
              step="0.001"
              min={0}
              max={10}
              value={addCgpa}
              onChange={(e) => setAddCgpa(e.target.value)}
              placeholder="Auto"
            />
          </div>
          <div className="flex items-end justify-end sm:col-span-2">
            <Button variant="highlighter" size="sm" type="submit" disabled={savingAdd} className="w-full">
              {savingAdd ? 'Saving...' : 'Save'}
            </Button>
          </div>
        </form>
      )}

      {mergedRows.length === 0 ? (
        <p className="mt-4 text-sm text-[var(--color-ink-muted)]">
          No semester results saved yet. Add Semester 1 to start tracking credits, GPA, and CGPA.
        </p>
      ) : (
        <div className="mt-4 grid gap-5 lg:grid-cols-12">
          {/* ERP Result Details Table */}
          <div className="overflow-x-auto rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper-card)] lg:col-span-6">
            <table className="w-full min-w-[480px] border-collapse text-xs">
              <thead>
                <tr className="bg-[var(--color-sky-blue)] text-white">
                  <th className="border border-white/25 px-3 py-2.5 text-center font-bold">SEMESTER</th>
                  <th className="border border-white/25 px-3 py-2.5 text-center font-bold">TOTAL CREDITS</th>
                  <th className="border border-white/25 px-3 py-2.5 text-center font-bold">EARNED CREDITS</th>
                  <th className="border border-white/25 px-3 py-2.5 text-center font-bold">GPA</th>
                  <th className="border border-white/25 px-3 py-2.5 text-center font-bold">CGPA</th>
                  <th className="border border-white/25 px-2 py-2.5 text-center font-bold">EDIT</th>
                </tr>
              </thead>
              <tbody>
                {descRows.map((row) => {
                  const isEditing = editingSem === row.semester;
                  const isSelected = focusedRow?.semester === row.semester;
                  return (
                    <tr
                      key={row.semester}
                      onClick={() => setSelectedSem(row.semester)}
                      className={`cursor-pointer border-b border-[var(--color-border-hairline)] transition-colors ${
                        isSelected
                          ? 'bg-[var(--color-highlighter)]/20'
                          : 'hover:bg-[var(--color-paper-muted)]/60'
                      }`}
                    >
                      <td className="tabular-nums px-3 py-2.5 text-center font-bold">{row.semester}</td>
                      {isEditing ? (
                        <>
                          <td className="px-1.5 py-1.5 text-center" onClick={(ev) => ev.stopPropagation()}>
                            <input
                              aria-label={`Sem ${row.semester} total credits`}
                              type="number"
                              step="0.5"
                              value={editTotalCr}
                              onChange={(e) => setEditTotalCr(e.target.value)}
                              className="tabular-nums w-16 rounded border border-[var(--color-ink)] bg-white px-1 py-0.5 text-center text-xs"
                            />
                          </td>
                          <td className="px-1.5 py-1.5 text-center" onClick={(ev) => ev.stopPropagation()}>
                            <input
                              aria-label={`Sem ${row.semester} earned credits`}
                              type="number"
                              step="0.5"
                              value={editEarnedCr}
                              onChange={(e) => setEditEarnedCr(e.target.value)}
                              className="tabular-nums w-16 rounded border border-[var(--color-ink)] bg-white px-1 py-0.5 text-center text-xs"
                            />
                          </td>
                          <td className="px-1.5 py-1.5 text-center" onClick={(ev) => ev.stopPropagation()}>
                            <input
                              aria-label={`Sem ${row.semester} GPA`}
                              type="number"
                              step="0.001"
                              value={editGpa}
                              onChange={(e) => setEditGpa(e.target.value)}
                              className="tabular-nums w-16 rounded border border-[var(--color-ink)] bg-white px-1 py-0.5 text-center text-xs"
                            />
                          </td>
                          <td className="px-1.5 py-1.5 text-center" onClick={(ev) => ev.stopPropagation()}>
                            <input
                              aria-label={`Sem ${row.semester} CGPA`}
                              type="number"
                              step="0.001"
                              value={editCgpa}
                              onChange={(e) => setEditCgpa(e.target.value)}
                              className="tabular-nums w-16 rounded border border-[var(--color-ink)] bg-white px-1 py-0.5 text-center text-xs"
                            />
                          </td>
                        </>
                      ) : (
                        <>
                          <td className="tabular-nums px-3 py-2.5 text-center">
                            {row.total_credits.toFixed(2)}
                          </td>
                          <td className="tabular-nums px-3 py-2.5 text-center">
                            {row.earned_credits.toFixed(2)}
                          </td>
                          <td className="tabular-nums px-3 py-2.5 text-center font-semibold">
                            {row.sgpa.toFixed(3)}
                          </td>
                          <td className="tabular-nums px-3 py-2.5 text-center font-bold text-[var(--color-sky-blue)]">
                            {fmt3(row.cumulative_cgpa)}
                          </td>
                        </>
                      )}
                      <td className="px-2 py-2 text-center" onClick={(ev) => ev.stopPropagation()}>
                        {row.isPersistedRecord ? (
                          isEditing ? (
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                aria-label={`Save semester ${row.semester}`}
                                disabled={savingEdit}
                                onClick={() => handleSaveEdit(row.semester)}
                                className="rounded border border-[var(--color-margin-green)] bg-[var(--color-margin-green-tint)] p-1 text-[var(--color-margin-green-text)]"
                              >
                                <Check size={13} weight="bold" />
                              </button>
                              <button
                                type="button"
                                aria-label={`Cancel editing semester ${row.semester}`}
                                onClick={() => setEditingSem(null)}
                                className="rounded border border-[var(--color-border-hairline)] p-1 text-[var(--color-ink-muted)]"
                              >
                                <X size={13} weight="bold" />
                              </button>
                            </div>
                          ) : (
                            <div className="inline-flex items-center gap-1">
                              <button
                                type="button"
                                aria-label={`Edit semester ${row.semester}`}
                                onClick={() => {
                                  setEditingSem(row.semester);
                                  setEditTotalCr(String(row.total_credits));
                                  setEditEarnedCr(String(row.earned_credits));
                                  setEditGpa(String(row.sgpa));
                                  setEditCgpa(
                                    row.cumulative_cgpa !== null ? String(row.cumulative_cgpa) : '',
                                  );
                                }}
                                className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
                              >
                                <PencilSimple size={14} weight="regular" />
                              </button>
                              <button
                                type="button"
                                aria-label={`Delete semester ${row.semester}`}
                                onClick={() => handleDeleteSem(row.semester)}
                                className="rounded p-1 text-[var(--color-ink-muted)] hover:text-[var(--color-pen-red)]"
                              >
                                <Trash size={14} weight="regular" />
                              </button>
                            </div>
                          )
                        ) : (
                          <span className="text-[10px] text-[var(--color-ink-muted)]">Calc</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Dual-Line GPA / CGPA & Credit Bars Graph */}
          <div className="flex flex-col justify-between rounded-[6px] border-[1.5px] border-[var(--color-ink)] bg-[var(--color-paper)] p-4 lg:col-span-6">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <ChartLineUp size={18} weight="regular" />
                  <h3 className="text-base font-bold">GPA, CGPA &amp; credits trajectory</h3>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-[11px] font-medium">
                  <span className="inline-flex items-center gap-1">
                    <span className="inline-block h-0.5 w-3.5 bg-[var(--color-ink)]" />
                    GPA
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="inline-block h-0.5 w-3.5 border-t-2 border-dashed border-[var(--color-sky-blue)]" />
                    CGPA
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="inline-block h-2.5 w-2.5 bg-[var(--color-ink)]/15" />
                    Credits
                  </span>
                </div>
              </div>

              <svg
                viewBox={`0 0 ${width} ${height}`}
                className="mt-2 h-auto w-full"
                role="img"
                aria-label="Semester GPA, cumulative CGPA, and earned credits chart"
              >
                {yTicks.map((tick) => {
                  const y = yFor(tick);
                  return (
                    <g key={tick.toFixed(2)}>
                      <line
                        x1={padL}
                        y1={y}
                        x2={width - padR}
                        y2={y}
                        stroke="var(--color-border-hairline)"
                        strokeWidth="1"
                        strokeDasharray="3 3"
                      />
                      <text
                        x={padL - 8}
                        y={y + 4}
                        textAnchor="end"
                        fill="var(--color-ink-muted)"
                        fontSize="10.5"
                        className="tabular-nums"
                      >
                        {tick.toFixed(2)}
                      </text>
                    </g>
                  );
                })}

                {/* Credit bars subtly anchored at baseline */}
                {mergedRows.map((r, idx) => {
                  const cx = xFor(idx);
                  const barH = Math.max(8, (r.earned_credits / maxCredits) * 34);
                  const baseline = padT + plotH;
                  return (
                    <g key={`cr-${r.semester}`}>
                      <rect
                        x={cx - 14}
                        y={baseline - barH}
                        width={28}
                        height={barH}
                        rx={3}
                        fill="var(--color-ink)"
                        fillOpacity={focusedRow?.semester === r.semester ? 0.18 : 0.09}
                      />
                      <text
                        x={cx}
                        y={baseline - barH - 4}
                        textAnchor="middle"
                        fill="var(--color-ink-muted)"
                        fontSize="9"
                        className="tabular-nums"
                      >
                        {r.earned_credits.toFixed(1)}c
                      </text>
                    </g>
                  );
                })}

                {targetCgpa !== null &&
                  targetCgpa !== undefined &&
                  targetCgpa >= yLow &&
                  targetCgpa <= yHigh && (
                    <g>
                      <line
                        x1={padL}
                        y1={yFor(targetCgpa)}
                        x2={width - padR}
                        y2={yFor(targetCgpa)}
                        stroke="var(--color-margin-green)"
                        strokeWidth="1.6"
                        strokeDasharray="6 4"
                      />
                      <text
                        x={width - padR}
                        y={yFor(targetCgpa) - 5}
                        textAnchor="end"
                        fill="var(--color-margin-green-text)"
                        fontSize="10.5"
                        fontWeight="700"
                      >
                        Target {targetCgpa.toFixed(2)}
                      </text>
                    </g>
                  )}

                {mergedRows.length > 1 && cgpaPoints && (
                  <polyline
                    fill="none"
                    stroke="var(--color-sky-blue)"
                    strokeWidth="2.2"
                    strokeDasharray="5 4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    points={cgpaPoints}
                  />
                )}

                {mergedRows.length > 1 && (
                  <polyline
                    fill="none"
                    stroke="var(--color-ink)"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    points={gpaPoints}
                  />
                )}

                {mergedRows.map((r, idx) => {
                  const cx = xFor(idx);
                  const cyGpa = yFor(r.sgpa);
                  const cyCgpa =
                    r.cumulative_cgpa !== null ? yFor(r.cumulative_cgpa) : null;
                  const active = focusedRow?.semester === r.semester;
                  return (
                    <g
                      key={r.semester}
                      className="cursor-pointer"
                      onClick={() => setSelectedSem(r.semester)}
                    >
                      {cyCgpa !== null && (
                        <circle
                          cx={cx}
                          cy={cyCgpa}
                          r={active ? 5.5 : 4.2}
                          fill="var(--color-paper-card)"
                          stroke="var(--color-sky-blue)"
                          strokeWidth="2"
                        />
                      )}
                      <circle
                        cx={cx}
                        cy={cyGpa}
                        r={active ? 6.5 : 5.2}
                        fill="var(--color-highlighter)"
                        stroke="var(--color-ink)"
                        strokeWidth="2"
                      />
                      <text
                        x={cx}
                        y={cyGpa - 10}
                        textAnchor="middle"
                        fill="var(--color-ink)"
                        fontSize="11"
                        fontWeight="700"
                        className="tabular-nums"
                      >
                        {r.sgpa.toFixed(3)}
                      </text>
                      <text
                        x={cx}
                        y={height - 10}
                        textAnchor="middle"
                        fill="var(--color-ink)"
                        fontSize="11"
                        fontWeight={active ? '700' : '500'}
                      >
                        Sem {r.semester}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            {focusedRow && (
              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper-card)] px-3 py-2 text-xs">
                <span className="font-bold text-[var(--color-ink)]">
                  Semester {focusedRow.semester}
                </span>
                <span className="tabular-nums text-[var(--color-ink-muted)]">
                  Credits {focusedRow.earned_credits.toFixed(2)}/{focusedRow.total_credits.toFixed(2)} · GPA{' '}
                  <strong className="text-[var(--color-ink)]">{focusedRow.sgpa.toFixed(3)}</strong> · CGPA{' '}
                  <strong className="text-[var(--color-sky-blue)]">
                    {fmt3(focusedRow.cumulative_cgpa)}
                  </strong>
                </span>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
