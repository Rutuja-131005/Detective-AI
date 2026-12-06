import React, { useState } from 'react';
import { useAuth } from '../hooks/useAuth';
import type { SelfRegisterRole } from '../types/api';
import { ErrorBanner } from './StatusFeedback';

interface AuthViewProps {
  initialMode?: 'login' | 'register';
  onSuccess?: () => void;
  onEnableDemoMode?: () => void;
}

export const AuthView: React.FC<AuthViewProps> = ({
  initialMode = 'login',
  onSuccess,
  onEnableDemoMode,
}) => {
  const { login, register, sessionExpiredMessage, clearSessionExpiredMessage } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>(initialMode);
  const [identifier, setIdentifier] = useState('');
  const [email, setEmail] = useState('');
  const [username, setUsername] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState<SelfRegisterRole>('LEAD_DETECTIVE');
  const [password, setPassword] = useState('');
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const validate = (): string | null => {
    if (mode === 'login') {
      if (identifier.trim().length < 2) return 'Enter a valid username or email address.';
      if (!password) return 'Password is required.';
      return null;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      return 'Enter a valid email address.';
    }
    if (!/^[A-Za-z0-9_.-]{2,80}$/.test(username.trim())) {
      return 'Username must be 2-80 characters (letters, numbers, ., _, -).';
    }
    if (fullName.trim().length < 1) {
      return 'Full name is required.';
    }
    if (password.length < 8) {
      return 'Password must be at least 8 characters.';
    }
    return null;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    clearSessionExpiredMessage();
    setServerError(null);
    const validationErr = validate();
    if (validationErr) {
      setFieldError(validationErr);
      return;
    }
    setFieldError(null);
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(identifier.trim(), password);
      } else {
        await register({
          email: email.trim(),
          username: username.trim(),
          full_name: fullName.trim(),
          password,
          role,
        });
      }
      onSuccess?.();
    } catch (err) {
      setServerError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex-1 p-4 lg:p-6 flex items-center justify-center max-w-7xl w-full mx-auto">
      <section
        aria-label="Investigator authentication"
        className="w-full max-w-md rounded-sm bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant p-6 flex flex-col gap-gutter-md"
      >
        <div>
          <span className="font-mono text-mono-sm text-cyan-accent uppercase">
            Forensic Access Control
          </span>
          <h1 className="font-headline text-headline-lg text-light-on-surface dark:text-dark-on-surface mt-0.5">
            {mode === 'login' ? 'Sign In to Workspace' : 'Register Investigator'}
          </h1>
          <p className="font-body text-body-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mt-1">
            Authenticate with the FastAPI backend to manage live cases, suspects, and evidence.
          </p>
        </div>

        <div className="grid grid-cols-2 gap-1 p-1 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant">
          <button
            type="button"
            onClick={() => {
              setMode('login');
              setFieldError(null);
              setServerError(null);
            }}
            className={`py-1.5 rounded-sm font-label text-label-md transition-colors ${
              mode === 'login'
                ? 'bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary'
                : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setMode('register');
              setFieldError(null);
              setServerError(null);
            }}
            className={`py-1.5 rounded-sm font-label text-label-md transition-colors ${
              mode === 'register'
                ? 'bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary'
                : 'text-light-on-surface-variant dark:text-dark-on-surface-variant'
            }`}
          >
            Create Account
          </button>
        </div>

        {sessionExpiredMessage && (
          <ErrorBanner
            message={sessionExpiredMessage}
            onDismiss={clearSessionExpiredMessage}
          />
        )}
        {(fieldError || serverError) && (
          <ErrorBanner message={fieldError || serverError || ''} />
        )}

        <form onSubmit={handleSubmit} noValidate className="flex flex-col gap-gutter-sm">
          {mode === 'login' ? (
            <div>
              <label
                htmlFor="auth-identifier"
                className="block font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1"
              >
                Username or Email
              </label>
              <input
                id="auth-identifier"
                type="text"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="evance or elena@aidetective.local"
                className="w-full px-3 py-2 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
              />
            </div>
          ) : (
            <>
              <div>
                <label
                  htmlFor="auth-email"
                  className="block font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1"
                >
                  Email
                </label>
                <input
                  id="auth-email"
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="investigator@aidetective.local"
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
                <div>
                  <label
                    htmlFor="auth-username"
                    className="block font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1"
                  >
                    Username
                  </label>
                  <input
                    id="auth-username"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="detective_vance"
                    className="w-full px-3 py-2 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
                  />
                </div>
                <div>
                  <label
                    htmlFor="auth-role"
                    className="block font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1"
                  >
                    Role
                  </label>
                  <select
                    id="auth-role"
                    value={role}
                    onChange={(e) => setRole(e.target.value as SelfRegisterRole)}
                    className="w-full px-3 py-2 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
                  >
                    <option value="LEAD_DETECTIVE">Lead Detective</option>
                    <option value="ANALYST">Analyst</option>
                    <option value="VIEWER">Viewer</option>
                  </select>
                </div>
              </div>
              <div>
                <label
                  htmlFor="auth-fullname"
                  className="block font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1"
                >
                  Full Name
                </label>
                <input
                  id="auth-fullname"
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Dr. Elena Vance"
                  className="w-full px-3 py-2 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
                />
              </div>
            </>
          )}

          <div>
            <label
              htmlFor="auth-password"
              className="block font-label text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant mb-1"
            >
              Password
            </label>
            <input
              id="auth-password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimum 8 characters"
              className="w-full px-3 py-2 rounded-sm bg-light-surface-container dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-body-md focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-accent focus:border-cyan-accent"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="mt-1 px-4 py-2 rounded-sm bg-light-primary dark:bg-dark-primary text-light-on-primary dark:text-dark-on-primary font-label text-label-md disabled:opacity-60"
          >
            {submitting
              ? mode === 'login'
                ? 'Signing In...'
                : 'Creating Account...'
              : mode === 'login'
              ? 'Sign In'
              : 'Register & Sign In'}
          </button>
        </form>

        {onEnableDemoMode && (
          <div className="pt-3 border-t border-light-outline-variant dark:border-dark-outline-variant flex items-center justify-between gap-2">
            <span className="font-mono text-mono-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
              Offline preview only (separate from backend)
            </span>
            <button
              type="button"
              onClick={onEnableDemoMode}
              className="font-label text-label-sm text-light-primary dark:text-dark-primary hover:underline whitespace-nowrap"
            >
              Load Sample Demo
            </button>
          </div>
        )}
      </section>
    </main>
  );
};
