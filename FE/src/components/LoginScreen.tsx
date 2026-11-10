/// <reference types="vite/client" />
/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useMemo } from 'react';
import {
  Sparkle,
  KeyRound,
  ShieldCheck,
  ArrowRight,
  ArrowLeft,
  Loader2,
  Eye,
  EyeOff,
  CheckCircle2,
  AlertCircle,
  Lock,
  Mail,
  User as UserIcon,
  UserPlus,
  LogIn,
  ChevronDown,
  ChevronUp,
  Sun,
  Moon,
  RotateCcw,
  Copy,
  Check,
  Keyboard,
} from 'lucide-react';
import { AuthSession } from '../types';
import { setAccessToken } from '../authClient';

interface LoginScreenProps {
  apiBase: string;
  onLoginSuccess: (session: AuthSession, openAdminImmediately?: boolean) => void;
  theme?: 'light' | 'dark';
  onToggleTheme?: () => void;
}

function extractErrorMessage(data: any, fallback: string): string {
  if (!data) return fallback;
  if (typeof data.detail === 'string' && data.detail.trim()) {
    return data.detail;
  }
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    return data.detail
      .map((item: any) => {
        if (typeof item === 'string') return item;
        if (item && typeof item.msg === 'string') {
          const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : '';
          return field ? `${field}: ${item.msg}` : item.msg;
        }
        return JSON.stringify(item);
      })
      .join(' | ');
  }
  if (typeof data.error === 'string' && data.error.trim()) {
    return data.error;
  }
  if (typeof data.message === 'string' && data.message.trim()) {
    return data.message;
  }
  return fallback;
}

const DEFAULT_WORKSPACE_ACCOUNTS = import.meta.env.DEV
  ? [
      {
        username: 'admin',
        email: 'admin@claude.local',
        password: 'admin123',
        label: 'Admin Console',
        badge: 'ADMIN',
        roleDesc: 'Full Workspace & Admin',
      },
      {
        username: 'pro_user',
        email: 'pro@claude.local',
        password: 'ProUser2026!',
        label: 'Claude Pro User',
        badge: 'PRO',
        roleDesc: 'Flagship Reasoning Models',
      },
      {
        username: 'fast_user',
        email: 'fast@claude.local',
        password: 'FastUser2026!',
        label: 'Claude Fast User',
        badge: 'FAST',
        roleDesc: 'Daily Fast Models',
      },
    ]
  : [];

export default function LoginScreen({
  apiBase,
  onLoginSuccess,
  theme = 'light',
  onToggleTheme,
}: LoginScreenProps) {
  const [mode, setMode] = useState<'signin' | 'register' | 'forgot'>('signin');
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [capsLockOn, setCapsLockOn] = useState(false);

  // Registration state
  const [fullName, setFullName] = useState('');
  const [regUsername, setRegUsername] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regConfirmPassword, setRegConfirmPassword] = useState('');
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  // Forgot / Reset Password state
  const [forgotStep, setForgotStep] = useState<1 | 2>(1);
  const [forgotIdentifier, setForgotIdentifier] = useState('');
  const [resetCode, setResetCode] = useState('');
  const [devResetCodeHint, setDevResetCodeHint] = useState<string | null>(null);
  const [resetNewPassword, setResetNewPassword] = useState('');
  const [resetConfirmPassword, setResetConfirmPassword] = useState('');
  const [copiedOtp, setCopiedOtp] = useState(false);

  // Optional Personal API Key & Demo Accounts sections
  const [showApiKeySection, setShowApiKeySection] = useState(false);
  const [showDemoSection, setShowDemoSection] = useState(true);
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [showApiKey, setShowApiKey] = useState(false);

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successBanner, setSuccessBanner] = useState<string | null>(null);

  const handleKeyEventCapsCheck = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (typeof e.getModifierState === 'function') {
      setCapsLockOn(e.getModifierState('CapsLock'));
    }
  };

  const evaluatePasswordMetrics = (pw: string) => {
    const hasLength = pw.length >= 8;
    const hasLetter = /[A-Za-z]/.test(pw);
    const hasDigit = /\d/.test(pw);
    const hasSpecial = /[^A-Za-z0-9]/.test(pw);
    const score = [hasLength, hasLetter, hasDigit, hasSpecial].filter(Boolean).length;
    return { hasLength, hasLetter, hasDigit, hasSpecial, score };
  };

  const passwordMetrics = useMemo(() => evaluatePasswordMetrics(regPassword || ''), [regPassword]);
  const resetPasswordMetrics = useMemo(
    () => evaluatePasswordMetrics(resetNewPassword || ''),
    [resetNewPassword]
  );

  const performCredentialLogin = async (identValue: string, pwValue: string) => {
    const cleanIdent = identValue.trim();
    if (!cleanIdent || !pwValue) {
      setError('Vui lòng nhập đầy đủ Email/Username và mật khẩu.');
      return;
    }

    setIsLoading(true);
    setError(null);
    setSuccessBanner(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          identifier: cleanIdent,
          username: cleanIdent,
          password: pwValue,
          remember_me: rememberMe,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.valid) {
        setError(extractErrorMessage(data, 'Tài khoản hoặc mật khẩu không chính xác.'));
        return;
      }
      if (data.access_token) {
        setAccessToken(data.access_token);
      }
      onLoginSuccess(data as AuthSession, false);
    } catch {
      setError('Không thể kết nối tới máy chủ Backend. Vui lòng kiểm tra server.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    await performCredentialLogin(identifier, password);
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanEmail = regEmail.trim().toLowerCase();
    const cleanUser = regUsername.trim().toLowerCase();
    const cleanName = fullName.trim() || cleanUser;

    if (!cleanEmail || !cleanUser || !regPassword) {
      setError('Vui lòng điền đầy đủ thông tin đăng ký.');
      return;
    }
    if (regPassword.length < 8 || !/[A-Za-z]/.test(regPassword) || !/\d/.test(regPassword)) {
      setError('Mật khẩu phải có ít nhất 8 ký tự, bao gồm cả chữ cái và chữ số.');
      return;
    }
    if (regPassword !== regConfirmPassword) {
      setError('Mật khẩu xác nhận không khớp.');
      return;
    }

    setIsLoading(true);
    setError(null);
    setSuccessBanner(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          email: cleanEmail,
          username: cleanUser,
          full_name: cleanName,
          password: regPassword,
          remember_me: rememberMe,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.valid) {
        setError(
          extractErrorMessage(data, 'Không thể đăng ký tài khoản. Vui lòng thử lại.')
        );
        return;
      }
      if (data.access_token) {
        setAccessToken(data.access_token);
      }
      onLoginSuccess(data as AuthSession, false);
    } catch {
      setError('Không thể kết nối tới máy chủ Backend.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSignInWithApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    const keyToUse = apiKeyInput.trim();
    if (!keyToUse) {
      setError('Vui lòng nhập Personal API Key để tiếp tục.');
      return;
    }
    setIsLoading(true);
    setError(null);
    setSuccessBanner(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ api_key: keyToUse, remember_me: rememberMe }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.valid) {
        setError(
          extractErrorMessage(data, 'API Key không hợp lệ hoặc đã bị vô hiệu hóa.')
        );
        return;
      }
      if (data.access_token) {
        setAccessToken(data.access_token);
      }
      onLoginSuccess(data as AuthSession, false);
    } catch {
      setError('Không thể kết nối tới máy chủ Backend.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleRequestPasswordReset = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanIdent = forgotIdentifier.trim();
    if (!cleanIdent) {
      setError('Vui lòng nhập Email hoặc Username cần khôi phục.');
      return;
    }

    setIsLoading(true);
    setError(null);
    setSuccessBanner(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/forgot-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ identifier: cleanIdent }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(extractErrorMessage(data, 'Không tìm thấy tài khoản tương ứng.'));
        return;
      }
      if (data.dev_reset_code) {
        setDevResetCodeHint(String(data.dev_reset_code));
        setResetCode(String(data.dev_reset_code));
      } else {
        setDevResetCodeHint(null);
      }
      setForgotStep(2);
      setSuccessBanner(
        data.message || 'Đã tạo mã khôi phục gồm 6 chữ số (hiệu lực 15 phút).'
      );
    } catch {
      setError('Không thể kết nối tới máy chủ Backend.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleConfirmPasswordReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!resetCode.trim()) {
      setError('Vui lòng nhập mã khôi phục 6 chữ số.');
      return;
    }
    if (
      resetNewPassword.length < 8 ||
      !/[A-Za-z]/.test(resetNewPassword) ||
      !/\d/.test(resetNewPassword)
    ) {
      setError('Mật khẩu mới phải có ít nhất 8 ký tự, bao gồm cả chữ cái và chữ số.');
      return;
    }
    if (resetNewPassword !== resetConfirmPassword) {
      setError('Mật khẩu xác nhận không khớp.');
      return;
    }

    setIsLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/reset-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          identifier: forgotIdentifier.trim(),
          reset_code: resetCode.trim(),
          new_password: resetNewPassword,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(extractErrorMessage(data, 'Không thể đặt lại mật khẩu.'));
        return;
      }
      setIdentifier(forgotIdentifier.trim());
      setPassword('');
      setResetCode('');
      setResetNewPassword('');
      setResetConfirmPassword('');
      setDevResetCodeHint(null);
      setForgotStep(1);
      setMode('signin');
      setSuccessBanner(
        data.message ||
          'Đặt lại mật khẩu thành công! Tài khoản đã được mở khóa, vui lòng đăng nhập.'
      );
    } catch {
      setError('Không thể kết nối tới máy chủ Backend.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen w-full bg-[#F5F4ED] dark:bg-[#171615] text-[#141413] dark:text-[#F5F4ED] flex flex-col justify-between p-6 font-sans selection:bg-[#c96442]/20 transition-colors duration-200">
      {/* Top Brand Header */}
      <header className="max-w-6xl w-full mx-auto flex items-center justify-between py-2">
        <div className="flex items-center gap-2.5">
          <Sparkle className="size-6 fill-[#c96442] text-[#c96442]" />
          <span className="font-serif text-2xl font-medium tracking-[-0.02em]">
            Claude
          </span>
          <span className="text-[11px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#EAE4D3] dark:bg-zinc-800 text-[#5b5950] dark:text-zinc-300 border border-[#DCD4C2] dark:border-zinc-700">
            Workspace &amp; RAG
          </span>
        </div>
        <div className="flex items-center gap-3">
          <div className="text-xs text-[#5b5950] dark:text-zinc-400 hidden sm:flex items-center gap-1.5">
            <ShieldCheck className="size-3.5 text-[#2c6e49] dark:text-emerald-400" />
            <span>Argon2id + Rotating HttpOnly Session</span>
          </div>
          {onToggleTheme && (
            <button
              type="button"
              onClick={onToggleTheme}
              title={`Chuyển sang giao diện ${theme === 'light' ? 'Tối (Dark)' : 'Sáng (Light)'}`}
              className="p-2 rounded-xl bg-[#EAE4D3]/75 dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 text-[#5b5950] dark:text-zinc-300 hover:text-[#141413] dark:hover:text-white transition cursor-pointer"
              id="login-theme-toggle-btn"
            >
              {theme === 'light' ? <Moon className="size-4" /> : <Sun className="size-4" />}
            </button>
          )}
        </div>
      </header>

      {/* Main Centered Auth Card */}
      <main className="w-full max-w-md mx-auto my-6">
        <div className="text-center mb-6 space-y-2">
          <div className="inline-flex size-12 items-center justify-center rounded-2xl bg-[#EAE4D3] dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 mb-1">
            <Sparkle className="size-6 fill-[#c96442] text-[#c96442]" />
          </div>
          <h1 className="font-serif text-3xl sm:text-4xl font-normal tracking-[-0.02em]">
            {mode === 'signin'
              ? 'Sign in to Claude'
              : mode === 'register'
              ? 'Create your account'
              : 'Account Recovery'}
          </h1>
          <p className="text-sm text-[#5b5950] dark:text-zinc-400">
            {mode === 'signin'
              ? 'Đăng nhập để truy cập không gian làm việc, tài liệu RAG và trợ lý AI cá nhân của riêng bạn.'
              : mode === 'register'
              ? 'Tạo tài khoản cá nhân để lưu trữ tài liệu, bộ nhớ dài hạn và hội thoại hoàn toàn độc lập.'
              : 'Khôi phục mật khẩu và mở khóa tài khoản bị khóa tạm thời bằng mã xác thực 6 chữ số.'}
          </p>
        </div>

        <div className="bg-[#FAF9F5] dark:bg-zinc-900 border border-[#DCD4C2] dark:border-zinc-800 rounded-2xl shadow-[0_12px_36px_rgba(20,20,19,0.07)] overflow-hidden">
          {/* Mode Switch Tabs */}
          {mode !== 'forgot' ? (
            <div className="grid grid-cols-2 bg-[#EAE4D3]/65 dark:bg-zinc-800/80 p-1 border-b border-[#DCD4C2] dark:border-zinc-800">
              <button
                type="button"
                onClick={() => {
                  setMode('signin');
                  setError(null);
                }}
                className={`flex items-center justify-center gap-2 py-2.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                  mode === 'signin'
                    ? 'bg-white dark:bg-zinc-900 text-[#141413] dark:text-white shadow-2xs'
                    : 'text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
                }`}
                id="login-tab-signin"
              >
                <LogIn className="size-3.5 text-[#c96442]" />
                <span>Đăng nhập (Sign In)</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError(null);
                  setSuccessBanner(null);
                }}
                className={`flex items-center justify-center gap-2 py-2.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                  mode === 'register'
                    ? 'bg-white dark:bg-zinc-900 text-[#141413] dark:text-white shadow-2xs'
                    : 'text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
                }`}
                id="login-tab-register"
              >
                <UserPlus className="size-3.5 text-[#c96442]" />
                <span>Đăng ký (Create Account)</span>
              </button>
            </div>
          ) : (
            <div className="flex items-center justify-between px-5 py-3 bg-[#EAE4D3]/65 dark:bg-zinc-800/80 border-b border-[#DCD4C2] dark:border-zinc-800">
              <button
                type="button"
                onClick={() => {
                  setMode('signin');
                  setForgotStep(1);
                  setError(null);
                  setSuccessBanner(null);
                }}
                className="flex items-center gap-1.5 text-xs font-medium text-[#5b5950] dark:text-zinc-300 hover:text-[#141413] dark:hover:text-white cursor-pointer"
              >
                <ArrowLeft className="size-3.5" />
                <span>Quay lại Đăng nhập</span>
              </button>
              <span className="text-[11px] font-mono text-[#c96442]">
                Bước {forgotStep} / 2
              </span>
            </div>
          )}

          <div className="p-6 space-y-5">
            {error && (
              <div className="flex items-start gap-2.5 p-3 rounded-xl bg-[#b53333]/10 border border-[#b53333]/30 text-xs text-[#b53333] dark:text-red-400">
                <AlertCircle className="size-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            {successBanner && (
              <div className="flex items-start gap-2.5 p-3 rounded-xl bg-[#2c6e49]/10 border border-[#2c6e49]/30 text-xs text-[#2c6e49] dark:text-emerald-400">
                <CheckCircle2 className="size-4 shrink-0 mt-0.5" />
                <span>{successBanner}</span>
              </div>
            )}

            {capsLockOn && (
              <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-700 dark:text-amber-300">
                <Keyboard className="size-3.5 shrink-0" />
                <span>Phím Caps Lock đang bật — hãy kiểm tra chữ hoa/thường khi nhập mật khẩu.</span>
              </div>
            )}

            {mode === 'signin' && (
              <>
                <form onSubmit={handleSignIn} className="space-y-4">
                  <div className="space-y-1.5">
                    <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                      Email hoặc Username
                    </label>
                    <div className="relative">
                      <UserIcon className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={identifier}
                        onChange={(e) => setIdentifier(e.target.value)}
                        placeholder="you@example.com hoặc username"
                        className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-10 pr-3.5 py-2.5 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                        id="login-identifier-input"
                        autoComplete="username"
                        autoFocus={typeof window !== 'undefined' && !('ontouchstart' in window)}
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                        Mật khẩu (Password)
                      </label>
                      <button
                        type="button"
                        onClick={() => {
                          setForgotIdentifier(identifier);
                          setForgotStep(1);
                          setError(null);
                          setSuccessBanner(null);
                          setMode('forgot');
                        }}
                        className="text-xs font-medium text-[#c96442] hover:underline cursor-pointer"
                        id="login-forgot-password-btn"
                      >
                        Quên mật khẩu?
                      </button>
                    </div>
                    <div className="relative">
                      <Lock className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                      <input
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        onKeyUp={handleKeyEventCapsCheck}
                        onKeyDown={handleKeyEventCapsCheck}
                        placeholder="••••••••"
                        className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-10 pr-10 py-2.5 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                        id="login-password-input"
                        autoComplete="current-password"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((v) => !v)}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] dark:hover:text-white p-1 cursor-pointer"
                      >
                        {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                      </button>
                    </div>
                  </div>

                  {/* Remember Me Checkbox */}
                  <div className="flex items-center justify-between pt-0.5">
                    <label className="inline-flex items-center gap-2 text-xs text-[#5b5950] dark:text-zinc-400 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={rememberMe}
                        onChange={(e) => setRememberMe(e.target.checked)}
                        className="rounded border-[#DCD4C2] text-[#c96442] focus:ring-[#c96442] cursor-pointer"
                        id="login-remember-me-checkbox"
                      />
                      <span>Ghi nhớ đăng nhập (14 ngày)</span>
                    </label>
                    <span className="text-[11px] text-[#8a8780]">
                      {rememberMe ? 'Persistent Cookie' : 'Session Cookie'}
                    </span>
                  </div>

                  <button
                    type="submit"
                    disabled={isLoading}
                    className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-sm font-medium transition disabled:opacity-50 cursor-pointer"
                    id="login-submit-btn"
                  >
                    {isLoading ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <>
                        <span>Đăng nhập</span>
                        <ArrowRight className="size-4" />
                      </>
                    )}
                  </button>
                </form>

                {/* Default Seeded Workspace Accounts (1-Click Sign In with Masked Passwords) */}
                {import.meta.env.DEV && (
                  <div className="pt-3 border-t border-[#E5E0D6] dark:border-zinc-800 space-y-2">
                    <button
                      type="button"
                      onClick={() => setShowDemoSection((v) => !v)}
                      className="w-full flex items-center justify-between text-[11px] text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white cursor-pointer"
                    >
                      <span className="font-medium">Tài khoản trải nghiệm nhanh (1-Click Quick Sign In)</span>
                      {showDemoSection ? (
                        <ChevronUp className="size-3.5" />
                      ) : (
                        <ChevronDown className="size-3.5" />
                      )}
                    </button>
                    {showDemoSection && (
                      <div className="grid gap-2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(100px, 1fr))' }}>
                        {DEFAULT_WORKSPACE_ACCOUNTS.map((acc) => (
                          <button
                            key={acc.username}
                            type="button"
                            disabled={isLoading}
                            onClick={() => {
                              setIdentifier(acc.username);
                              setPassword(acc.password);
                              performCredentialLogin(acc.username, acc.password);
                            }}
                            className="flex flex-col items-start p-2 rounded-xl bg-[#EAE4D3]/55 dark:bg-zinc-800/70 hover:bg-[#EAE4D3] dark:hover:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 text-left transition cursor-pointer disabled:opacity-50"
                            title={`Đăng nhập nhanh vai trò ${acc.label}`}
                          >
                            <span className="text-[10px] font-mono font-semibold text-[#c96442]">
                              {acc.badge}
                            </span>
                            <span className="text-xs font-medium truncate w-full">
                              {acc.username}
                            </span>
                            <span className="text-[10px] text-[#5b5950] dark:text-zinc-400 truncate w-full">
                              {acc.roleDesc}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Collapsible Personal API Key Option */}
                <div className="pt-3 border-t border-[#E5E0D6] dark:border-zinc-800">
                  <button
                    type="button"
                    onClick={() => setShowApiKeySection((v) => !v)}
                    className="w-full flex items-center justify-between text-xs text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white py-1 transition cursor-pointer"
                  >
                    <span className="flex items-center gap-1.5 font-medium">
                      <KeyRound className="size-3.5 text-[#c96442]" />
                      <span>Đăng nhập bằng Personal / Enterprise API Key</span>
                    </span>
                    {showApiKeySection ? (
                      <ChevronUp className="size-3.5" />
                    ) : (
                      <ChevronDown className="size-3.5" />
                    )}
                  </button>

                  {showApiKeySection && (
                    <form onSubmit={handleSignInWithApiKey} className="mt-3 space-y-2.5">
                      <div className="relative">
                        <input
                          type={showApiKey ? 'text' : 'password'}
                          value={apiKeyInput}
                          onChange={(e) => setApiKeyInput(e.target.value)}
                          placeholder="sk-claude-..."
                          className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-3.5 pr-10 py-2 text-xs font-mono text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                          id="login-apikey-input"
                        />
                        <button
                          type="button"
                          onClick={() => setShowApiKey((v) => !v)}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] dark:hover:text-white p-1 cursor-pointer"
                        >
                          {showApiKey ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                        </button>
                      </div>
                      <button
                        type="submit"
                        disabled={isLoading}
                        className="w-full py-2 px-3 rounded-xl bg-[#141413] dark:bg-zinc-800 hover:bg-[#2c2b28] dark:hover:bg-zinc-700 text-[#F5F4ED] text-xs font-medium transition disabled:opacity-50 cursor-pointer"
                      >
                        Xác thực API Key
                      </button>
                    </form>
                  )}
                </div>
              </>
            )}

            {mode === 'register' && (
              <form onSubmit={handleRegister} className="space-y-3.5">
                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                    Họ và tên (Full Name)
                  </label>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Nguyễn Văn A"
                    className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                    id="register-fullname-input"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                      Username *
                    </label>
                    <div className="relative">
                      <UserIcon className="size-3.5 text-[#8a8780] absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={regUsername}
                        onChange={(e) => setRegUsername(e.target.value)}
                        placeholder="username"
                        className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-8 pr-3 py-2 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                        id="register-username-input"
                        required
                      />
                    </div>
                  </div>

                  <div className="space-y-1">
                    <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                      Email *
                    </label>
                    <div className="relative">
                      <Mail className="size-3.5 text-[#8a8780] absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="email"
                        value={regEmail}
                        onChange={(e) => setRegEmail(e.target.value)}
                        placeholder="you@email.com"
                        className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-8 pr-3 py-2 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                        id="register-email-input"
                        required
                      />
                    </div>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                    Mật khẩu (tối thiểu 8 ký tự, gồm chữ và số) *
                  </label>
                  <div className="relative">
                    <Lock className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={regPassword}
                      onChange={(e) => setRegPassword(e.target.value)}
                      onKeyUp={handleKeyEventCapsCheck}
                      onKeyDown={handleKeyEventCapsCheck}
                      placeholder="Tạo mật khẩu an toàn"
                      className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-10 pr-10 py-2 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                      id="register-password-input"
                      autoComplete="new-password"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] dark:hover:text-white p-1 cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                    </button>
                  </div>

                  {/* Password Strength Meter */}
                  {regPassword.length > 0 && (
                    <div className="space-y-1 pt-0.5">
                      <div className="grid grid-cols-4 gap-1">
                        {[1, 2, 3, 4].map((step) => (
                          <div
                            key={step}
                            className={`h-1 rounded-full transition-colors ${
                              passwordMetrics.score >= step
                                ? passwordMetrics.score >= 3
                                  ? 'bg-[#2c6e49]'
                                  : 'bg-[#c96442]'
                                : 'bg-[#DCD4C2] dark:bg-zinc-700'
                            }`}
                          />
                        ))}
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-[#5b5950] dark:text-zinc-400">
                        <span>
                          {passwordMetrics.hasLength &&
                          passwordMetrics.hasLetter &&
                          passwordMetrics.hasDigit
                            ? 'Độ mạnh mật khẩu: Đạt chuẩn Argon2id'
                            : 'Cần >= 8 ký tự, có chữ cái & chữ số'}
                        </span>
                      </div>
                    </div>
                  )}
                </div>

                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                      Xác nhận mật khẩu *
                    </label>
                    {regConfirmPassword.length > 0 && (
                      <span
                        className={`text-[11px] ${
                          regPassword === regConfirmPassword
                            ? 'text-[#2c6e49] dark:text-emerald-400'
                            : 'text-[#b53333] dark:text-red-400'
                        }`}
                      >
                        {regPassword === regConfirmPassword ? 'Khớp mật khẩu' : 'Chưa khớp'}
                      </span>
                    )}
                  </div>
                  <div className="relative">
                    <Lock className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      type={showConfirmPassword ? 'text' : 'password'}
                      value={regConfirmPassword}
                      onChange={(e) => setRegConfirmPassword(e.target.value)}
                      onKeyUp={handleKeyEventCapsCheck}
                      onKeyDown={handleKeyEventCapsCheck}
                      placeholder="Nhập lại mật khẩu"
                      className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-10 pr-10 py-2 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                      id="register-confirm-password-input"
                      autoComplete="new-password"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPassword((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] dark:hover:text-white p-1 cursor-pointer"
                    >
                      {showConfirmPassword ? (
                        <EyeOff className="size-4" />
                      ) : (
                        <Eye className="size-4" />
                      )}
                    </button>
                  </div>
                </div>

                <label className="inline-flex items-center gap-2 text-xs text-[#5b5950] dark:text-zinc-400 cursor-pointer select-none pt-0.5">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="rounded border-[#DCD4C2] text-[#c96442] focus:ring-[#c96442] cursor-pointer"
                  />
                  <span>Ghi nhớ phiên đăng nhập trên thiết bị này (14 ngày)</span>
                </label>

                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-sm font-medium transition disabled:opacity-50 cursor-pointer mt-2"
                  id="register-submit-btn"
                >
                  {isLoading ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <>
                      <span>Tạo tài khoản &amp; Bắt đầu</span>
                      <ArrowRight className="size-4" />
                    </>
                  )}
                </button>
              </form>
            )}

            {mode === 'forgot' && (
              <div className="space-y-4">
                {forgotStep === 1 ? (
                  <form onSubmit={handleRequestPasswordReset} className="space-y-4">
                    <div className="space-y-1.5">
                      <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                        Email hoặc Username của bạn
                      </label>
                      <div className="relative">
                        <Mail className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                        <input
                          type="text"
                          value={forgotIdentifier}
                          onChange={(e) => setForgotIdentifier(e.target.value)}
                          placeholder="you@example.com hoặc username"
                          className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-10 pr-3.5 py-2.5 text-sm text-[#141413] dark:text-white placeholder:text-[#9a9893] focus:outline-none transition"
                          id="forgot-identifier-input"
                          autoFocus
                          required
                        />
                      </div>
                      <p className="text-[11px] text-[#5b5950] dark:text-zinc-400">
                        Hệ thống sẽ tạo mã OTP 6 chữ số (hiệu lực 15 phút) để đặt lại mật khẩu và mở khóa nếu tài khoản đang bị tạm khóa.
                      </p>
                    </div>

                    <button
                      type="submit"
                      disabled={isLoading}
                      className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-sm font-medium transition disabled:opacity-50 cursor-pointer"
                      id="forgot-request-btn"
                    >
                      {isLoading ? (
                        <Loader2 className="size-4 animate-spin" />
                      ) : (
                        <>
                          <RotateCcw className="size-4" />
                          <span>Nhận mã khôi phục (6 chữ số)</span>
                        </>
                      )}
                    </button>
                  </form>
                ) : (
                  <form onSubmit={handleConfirmPasswordReset} className="space-y-3.5">
                    {devResetCodeHint && (
                      <div className="p-3 rounded-xl bg-[#EAE4D3]/80 dark:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 flex items-center justify-between gap-2">
                        <div className="text-xs">
                          <div className="font-medium text-[#141413] dark:text-white">
                            Mã OTP Khôi phục (Self-Hosted / Local Mode):
                          </div>
                          <div className="font-mono text-sm font-bold text-[#c96442] tracking-widest mt-0.5">
                            {devResetCodeHint}
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            navigator.clipboard?.writeText(devResetCodeHint);
                            setResetCode(devResetCodeHint);
                            setCopiedOtp(true);
                            setTimeout(() => setCopiedOtp(false), 1800);
                          }}
                          className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white dark:bg-zinc-900 border border-[#DCD4C2] dark:border-zinc-700 text-xs font-medium cursor-pointer"
                        >
                          {copiedOtp ? (
                            <>
                              <Check className="size-3.5 text-[#2c6e49]" />
                              <span>Đã chép</span>
                            </>
                          ) : (
                            <>
                              <Copy className="size-3.5" />
                              <span>Copy</span>
                            </>
                          )}
                        </button>
                      </div>
                    )}

                    <div className="space-y-1">
                      <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                        Mã xác thực OTP (6 chữ số) *
                      </label>
                      <input
                        type="text"
                        value={resetCode}
                        onChange={(e) => setResetCode(e.target.value)}
                        placeholder="Nhập 6 chữ số"
                        className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm font-mono tracking-widest text-[#141413] dark:text-white focus:outline-none transition"
                        id="reset-code-input"
                        required
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                        Mật khẩu mới *
                      </label>
                      <div className="relative">
                        <Lock className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                        <input
                          type={showPassword ? 'text' : 'password'}
                          value={resetNewPassword}
                          onChange={(e) => setResetNewPassword(e.target.value)}
                          onKeyUp={handleKeyEventCapsCheck}
                          onKeyDown={handleKeyEventCapsCheck}
                          placeholder="Tối thiểu 8 ký tự, gồm chữ và số"
                          className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-10 pr-10 py-2 text-sm text-[#141413] dark:text-white focus:outline-none transition"
                          id="reset-new-password-input"
                          required
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword((v) => !v)}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] dark:hover:text-white p-1 cursor-pointer"
                        >
                          {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                        </button>
                      </div>
                      {resetNewPassword.length > 0 && (
                        <div className="grid grid-cols-4 gap-1 pt-0.5">
                          {[1, 2, 3, 4].map((step) => (
                            <div
                              key={step}
                              className={`h-1 rounded-full transition-colors ${
                                resetPasswordMetrics.score >= step
                                  ? resetPasswordMetrics.score >= 3
                                    ? 'bg-[#2c6e49]'
                                    : 'bg-[#c96442]'
                                  : 'bg-[#DCD4C2] dark:bg-zinc-700'
                              }`}
                            />
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="space-y-1">
                      <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                        Xác nhận mật khẩu mới *
                      </label>
                      <input
                        type={showPassword ? 'text' : 'password'}
                        value={resetConfirmPassword}
                        onChange={(e) => setResetConfirmPassword(e.target.value)}
                        placeholder="Nhập lại mật khẩu mới"
                        className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm text-[#141413] dark:text-white focus:outline-none transition"
                        id="reset-confirm-password-input"
                        required
                      />
                    </div>

                    <button
                      type="submit"
                      disabled={isLoading}
                      className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-sm font-medium transition disabled:opacity-50 cursor-pointer"
                      id="reset-submit-btn"
                    >
                      {isLoading ? (
                        <Loader2 className="size-4 animate-spin" />
                      ) : (
                        <>
                          <span>Xác nhận đặt lại mật khẩu</span>
                          <ArrowRight className="size-4" />
                        </>
                      )}
                    </button>
                  </form>
                )}
              </div>
            )}
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="text-center text-xs text-[#8a8780] py-2 flex items-center justify-center gap-2">
        <CheckCircle2 className="size-3.5 text-[#2c6e49] dark:text-emerald-400" />
        <span>Zero-Trust Multi-Tenant Auth • Argon2id • Rotating HttpOnly Session</span>
      </footer>
    </div>
  );
}
