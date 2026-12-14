import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowClockwise,
  Bell,
  DownloadSimple,
  Monitor,
  Moon,
  SignOut,
  Sun,
  Trash,
  WarningCircle,
} from '@phosphor-icons/react';
import {
  Button,
  InputField,
  PaperCard,
  SelectField,
  SkeletonCard,
  StampBadge,
} from '../components/ui';
import { useAuth } from '../context/AuthContext';
import { usePwa } from '../context/PwaContext';
import { useTheme, type ThemeMode } from '../context/ThemeContext';
import { useToast } from '../context/ToastContext';
import { apiFetch, ApiError } from '../lib/api';
import { reviewAndSettingsApi, type SettingsBundleRead } from '../lib/phase4Api';

export function SettingsPage() {
  const { logout, logoutAllDevices, refreshUser } = useAuth();
  const { pushSupported, pushSubscribed, vapidEnabled, pushBusy, subscribePush, unsubscribePush } = usePwa();
  const { mode, setMode } = useTheme();
  const { pushToast } = useToast();
  const navigate = useNavigate();

  const [bundle, setBundle] = useState<SettingsBundleRead | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  // Profile fields
  const [name, setName] = useState('');
  const [college, setCollege] = useState('');
  const [yearOfStudy, setYearOfStudy] = useState('');
  const [currentCgpa, setCurrentCgpa] = useState('');
  const [targetCgpa, setTargetCgpa] = useState('');
  const [weeklyFreeHours, setWeeklyFreeHours] = useState('');
  const [bestStudyTime, setBestStudyTime] = useState('morning');

  // Notifications & quiet hours
  const [notificationsEnabled, setNotificationsEnabled] = useState(true);
  const [morningNotify, setMorningNotify] = useState(true);
  const [eveningNotify, setEveningNotify] = useState(true);
  const [examNotify, setExamNotify] = useState(true);
  const [quietStart, setQuietStart] = useState('22:30');
  const [quietEnd, setQuietEnd] = useState('07:00');

  // Export & Delete confirmation
  const [exporting, setExporting] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [confirmEmail, setConfirmEmail] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [deleting, setDeleting] = useState(false);

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await reviewAndSettingsApi.getSettings();
      setBundle(data);
      setName(data.user.name || '');
      setCollege(data.user.college || '');
      setYearOfStudy(data.user.year_of_study || '');
      setCurrentCgpa(data.user.current_cgpa !== null ? String(data.user.current_cgpa) : '');
      setTargetCgpa(data.user.target_cgpa !== null ? String(data.user.target_cgpa) : '');
      setWeeklyFreeHours(data.user.weekly_free_hours !== null ? String(data.user.weekly_free_hours) : '');
      setBestStudyTime(data.user.best_study_time || 'morning');

      setNotificationsEnabled(data.preferences.notifications_enabled);
      setMorningNotify(data.preferences.morning_plan_notify);
      setEveningNotify(data.preferences.evening_checkin_notify);
      setExamNotify(data.preferences.exam_reminder_notify);
      setQuietStart(data.preferences.quiet_hours_start);
      setQuietEnd(data.preferences.quiet_hours_end);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't load settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await reviewAndSettingsApi.updateSettings({
        name: name.trim(),
        college: college.trim(),
        year_of_study: yearOfStudy.trim(),
        current_cgpa: currentCgpa.trim() ? Number(currentCgpa) : null,
        target_cgpa: targetCgpa.trim() ? Number(targetCgpa) : null,
        weekly_free_hours: weeklyFreeHours.trim() ? Number(weeklyFreeHours) : null,
        best_study_time: bestStudyTime,
        theme: mode,
        notifications_enabled: notificationsEnabled,
        morning_plan_notify: morningNotify,
        evening_checkin_notify: eveningNotify,
        exam_reminder_notify: examNotify,
        quiet_hours_start: quietStart,
        quiet_hours_end: quietEnd,
      });
      setBundle(updated);
      await refreshUser();
      pushToast('Settings saved.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't save settings.", 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleThemeChange = async (nextTheme: ThemeMode) => {
    setMode(nextTheme);
    try {
      await reviewAndSettingsApi.updateSettings({ theme: nextTheme });
    } catch {
      // Theme already persisted locally in ThemeContext
    }
  };

  const handleExport = async () => {
    setExporting(true);
    try {
      const data = await reviewAndSettingsApi.exportData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `sensei-notebook-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      pushToast('Downloaded your complete notebook JSON backup.', 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't export data.", 'error');
    } finally {
      setExporting(false);
    }
  };

  const handleResendVerification = async () => {
    try {
      const res = await apiFetch<{ message: string }>('/auth/resend-verification', { method: 'POST' });
      pushToast(res.message, 'success');
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : "Couldn't send verification link.", 'error');
    }
  };

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setDeleting(true);
    try {
      await reviewAndSettingsApi.deleteAccount(confirmEmail.trim(), confirmPassword);
      await refreshUser();
      pushToast('Your account was permanently deleted.', 'info');
      navigate('/', { replace: true });
    } catch (err) {
      pushToast(err instanceof ApiError ? err.message : 'Check confirmation email and password.', 'error');
    } finally {
      setDeleting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col gap-5">
        <SkeletonCard rows={3} />
        <SkeletonCard rows={4} />
      </div>
    );
  }

  if (error && !bundle) {
    return (
      <PaperCard padding="lg" className="flex flex-col items-start gap-4">
        <div className="flex items-center gap-2 text-[var(--color-pen-red-text)]">
          <WarningCircle size={22} weight="regular" />
          <h1 className="text-2xl">Couldn&apos;t load Settings</h1>
        </div>
        <p className="text-[var(--color-ink-muted)]">{error}</p>
        <Button variant="primary" onClick={loadSettings}>
          <ArrowClockwise size={16} weight="regular" />
          <span>Retry</span>
        </Button>
      </PaperCard>
    );
  }

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-3xl sm:text-4xl">Settings</h1>
          <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
            {bundle?.user.email} · {bundle?.user.college || 'College notebook'}
          </p>
        </div>
        <StampBadge variant={bundle?.user.email_verified ? 'done' : 'due'}>
          {bundle?.user.email_verified ? 'EMAIL VERIFIED' : 'EMAIL UNVERIFIED'}
        </StampBadge>
      </div>

      {!bundle?.user.email_verified && (
        <PaperCard padding="sm" className="flex flex-wrap items-center justify-between gap-2 bg-[var(--color-pen-red-tint)]">
          <span className="text-sm text-[var(--color-pen-red-text)]">
            Verify your email to secure password recovery.
          </span>
          <Button variant="secondary" size="sm" onClick={handleResendVerification}>
            Resend verification link
          </Button>
        </PaperCard>
      )}

      <form onSubmit={handleSave} className="flex flex-col gap-6">
        {/* Profile */}
        <PaperCard padding="lg" className="flex flex-col gap-4">
          <h2 className="text-xl">Student profile</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <InputField label="Name" value={name} onChange={(e) => setName(e.target.value)} required />
            <InputField label="Year & branch" value={yearOfStudy} onChange={(e) => setYearOfStudy(e.target.value)} />
          </div>
          <InputField label="College" value={college} onChange={(e) => setCollege(e.target.value)} />
          <div className="grid gap-4 sm:grid-cols-4">
            <InputField label="Current CGPA" type="number" step="0.01" min="0" max="10" value={currentCgpa} onChange={(e) => setCurrentCgpa(e.target.value)} />
            <InputField label="Target CGPA" type="number" step="0.01" min="0" max="10" value={targetCgpa} onChange={(e) => setTargetCgpa(e.target.value)} />
            <InputField label="Free hrs / week" type="number" step="0.5" min="1" max="100" value={weeklyFreeHours} onChange={(e) => setWeeklyFreeHours(e.target.value)} />
            <SelectField label="Best study time" value={bestStudyTime} onChange={(e) => setBestStudyTime(e.target.value)}>
              <option value="morning">Morning</option>
              <option value="afternoon">Afternoon</option>
              <option value="evening">Evening</option>
              <option value="night">Night</option>
            </SelectField>
          </div>
        </PaperCard>

        {/* Appearance */}
        <PaperCard padding="lg" className="flex flex-col gap-3">
          <h2 className="text-xl">Notebook appearance</h2>
          <div className="grid grid-cols-3 gap-3">
            {([
              { key: 'light', label: 'Paper Light', icon: Sun },
              { key: 'dark', label: 'Ink Dark', icon: Moon },
              { key: 'system', label: 'Match System', icon: Monitor },
            ] as const).map((opt) => {
              const Icon = opt.icon;
              const active = mode === opt.key;
              return (
                <button
                  key={opt.key}
                  type="button"
                  onClick={() => handleThemeChange(opt.key)}
                  className={`press-feedback flex flex-col items-center gap-1.5 rounded-[6px] border-[1.5px] p-3 text-sm font-medium ${
                    active
                      ? 'border-[var(--color-ink)] bg-[var(--color-highlighter)] text-[var(--color-highlighter-ink)] font-semibold'
                      : 'border-[var(--color-border-hairline)] bg-[var(--color-paper)] text-[var(--color-ink)]'
                  }`}
                >
                  <Icon size={20} weight="regular" />
                  <span>{opt.label}</span>
                </button>
              );
            })}
          </div>
        </PaperCard>

        {/* Notifications & Quiet Hours */}
        <PaperCard padding="lg" className="flex flex-col gap-4">
          <div className="flex items-center gap-2">
            <Bell size={20} weight="regular" />
            <h2 className="text-xl">Notifications &amp; quiet hours</h2>
          </div>

          <div className="flex flex-col gap-2.5 text-sm">
            {[
              { label: 'Enable study reminders', checked: notificationsEnabled, set: setNotificationsEnabled },
              { label: 'Morning daily plan (7:00 AM IST)', checked: morningNotify, set: setMorningNotify },
              { label: 'Evening check-in reminder (9:00 PM IST)', checked: eveningNotify, set: setEveningNotify },
              { label: 'Upcoming exam alerts (3 days before)', checked: examNotify, set: setExamNotify },
            ].map((item) => (
              <label key={item.label} className="flex cursor-pointer items-center gap-2.5">
                <input
                  type="checkbox"
                  checked={item.checked}
                  onChange={(e) => item.set(e.target.checked)}
                  className="h-4 w-4 accent-[var(--color-ink)]"
                />
                <span>{item.label}</span>
              </label>
            ))}
          </div>

          <div className="grid max-w-sm grid-cols-2 gap-3 pt-1">
            <InputField label="Quiet hours start" type="time" value={quietStart} onChange={(e) => setQuietStart(e.target.value)} />
            <InputField label="Quiet hours end" type="time" value={quietEnd} onChange={(e) => setQuietEnd(e.target.value)} />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 rounded-[6px] border border-[var(--color-border-hairline)] bg-[var(--color-paper)] p-3 text-sm">
            <div>
              <p className="font-semibold text-[var(--color-ink)]">Browser Push Notifications</p>
              <p className="text-xs text-[var(--color-ink-muted)]">
                {!pushSupported
                  ? 'Push API is not supported in this browser.'
                  : pushSubscribed
                    ? 'This device is subscribed to opt-in study reminders.'
                    : vapidEnabled
                      ? 'Opt in to receive morning plan, 1h due, evening check-in, and 3-day exam alerts.'
                      : 'VAPID keys not configured on server.'}
              </p>
            </div>
            {pushSupported && (
              pushSubscribed ? (
                <Button variant="danger" size="sm" onClick={unsubscribePush} disabled={pushBusy}>
                  {pushBusy ? 'Updating...' : 'Unsubscribe device'}
                </Button>
              ) : (
                <Button variant="secondary" size="sm" onClick={subscribePush} disabled={pushBusy || !vapidEnabled}>
                  {pushBusy ? 'Subscribing...' : 'Enable push on this device'}
                </Button>
              )
            )}
          </div>

          <div className="flex justify-end border-t border-[var(--color-border-hairline)] pt-3">
            <Button variant="highlighter" type="submit" disabled={saving}>
              {saving ? 'Saving changes...' : 'Save profile & preferences'}
            </Button>
          </div>
        </PaperCard>
      </form>

      {/* Data Export */}
      <PaperCard padding="lg" className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl">Export notebook data</h2>
          <p className="text-sm text-[var(--color-ink-muted)]">
            Download all tasks, marks, study sessions, placement progress, and plans as a plain JSON file.
          </p>
        </div>
        <Button variant="secondary" onClick={handleExport} disabled={exporting}>
          <DownloadSimple size={16} weight="regular" />
          <span>{exporting ? 'Preparing...' : 'Download JSON'}</span>
        </Button>
      </PaperCard>

      {/* Sessions & Danger Zone */}
      <PaperCard padding="lg" className="flex flex-col gap-4 border-[var(--color-pen-red)]">
        <h2 className="text-xl">Account &amp; sessions</h2>
        <div className="flex flex-wrap gap-3">
          <Button
            variant="secondary"
            size="sm"
            onClick={async () => {
              await logout();
              navigate('/login', { replace: true });
            }}
          >
            <SignOut size={15} weight="regular" />
            <span>Log out</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={async () => {
              await logoutAllDevices();
              pushToast('Logged out across all devices.', 'info');
              navigate('/login', { replace: true });
            }}
          >
            Log out all devices
          </Button>
          <Button variant="danger" size="sm" onClick={() => setDeleteOpen((p) => !p)}>
            <Trash size={15} weight="regular" />
            <span>{deleteOpen ? 'Cancel deletion' : 'Delete account'}</span>
          </Button>
        </div>

        {deleteOpen && (
          <form
            onSubmit={handleDeleteAccount}
            className="mt-2 flex flex-col gap-3 rounded-[6px] border border-[var(--color-pen-red)] bg-[var(--color-pen-red-tint)] p-4"
          >
            <p className="text-sm font-semibold text-[var(--color-pen-red-text)]">
              This permanently removes your account, onboarding profile, and active sessions. Type your email and password to confirm.
            </p>
            <InputField
              label={`Type "${bundle?.user.email}" to confirm`}
              type="email"
              value={confirmEmail}
              onChange={(e) => setConfirmEmail(e.target.value)}
              required
            />
            <InputField
              label="Current password"
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <Button variant="secondary" size="sm" onClick={() => setDeleteOpen(false)}>
                Keep account
              </Button>
              <Button variant="danger" size="sm" type="submit" disabled={deleting}>
                {deleting ? 'Deleting...' : 'Permanently delete account'}
              </Button>
            </div>
          </form>
        )}
      </PaperCard>
    </div>
  );
}
