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
} from 'lucide-react';
import { AuthSession } from '../types';
import { setAccessToken } from '../authClient';

interface LoginScreenProps {
  apiBase: string;
  onLoginSuccess: (session: AuthSession, openAdminImmediately?: boolean) => void;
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

const DEFAULT_WORKSPACE_ACCOUNTS = [
  {
    username: 'admin',
    email: 'admin@claude.local',
    password: 'admin123',
    label: 'Admin Console',
    badge: 'ADMIN',
    desc: 'admin / admin123',
  },
  {
    username: 'pro_user',
    email: 'pro@claude.local',
    password: 'ProUser2026!',
    label: 'Claude Pro User',
    badge: 'PRO',
    desc: 'pro_user / ProUser2026!',
  },
  {
    username: 'fast_user',
    email: 'fast@claude.local',
    password: 'FastUser2026!',
    label: 'Claude Fast User',
    badge: 'FAST',
    desc: 'fast_user / FastUser2026!',
  },
];

export default function LoginScreen({ apiBase, onLoginSuccess }: LoginScreenProps) {
  const [mode, setMode] = useState<'signin' | 'register'>('signin');
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  // Registration state
  const [fullName, setFullName] = useState('');
  const [regUsername, setRegUsername] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regConfirmPassword, setRegConfirmPassword] = useState('');

  // Optional Personal API Key mode
  const [showApiKeySection, setShowApiKeySection] = useState(false);
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [showApiKey, setShowApiKey] = useState(false);

  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const passwordMetrics = useMemo(() => {
    const pw = regPassword || '';
    const hasLength = pw.length >= 8;
    const hasLetter = /[A-Za-z]/.test(pw);
    const hasDigit = /\d/.test(pw);
    const hasSpecial = /[^A-Za-z0-9]/.test(pw);
    const score = [hasLength, hasLetter, hasDigit, hasSpecial].filter(Boolean).length;
    return { hasLength, hasLetter, hasDigit, hasSpecial, score };
  }, [regPassword]);

  const performCredentialLogin = async (identValue: string, pwValue: string) => {
    const cleanIdent = identValue.trim();
    if (!cleanIdent || !pwValue) {
      setError('Vui lòng nhập đầy đủ Email/Username và mật khẩu.');
      return;
    }

    setIsLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          identifier: cleanIdent,
          username: cleanIdent,
          password: pwValue,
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
    try {
      const res = await fetch(`${apiBase}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ api_key: keyToUse }),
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

  return (
    <div className="min-h-screen w-full bg-[#F5F4ED] text-[#141413] flex flex-col justify-between p-6 font-sans selection:bg-[#c96442]/20">
      {/* Top Brand Header */}
      <header className="max-w-6xl w-full mx-auto flex items-center justify-between py-2">
        <div className="flex items-center gap-2.5">
          <Sparkle className="size-6 fill-[#c96442] text-[#c96442]" />
          <span className="font-serif text-2xl font-medium tracking-[-0.02em] text-[#141413]">
            Claude
          </span>
          <span className="text-[11px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full bg-[#EAE4D3] text-[#5b5950] border border-[#DCD4C2]">
            Workspace &amp; RAG
          </span>
        </div>
        <div className="text-xs text-[#5b5950] hidden sm:flex items-center gap-1.5">
          <ShieldCheck className="size-3.5 text-[#2c6e49]" />
          <span>Argon2id + Rotating HttpOnly Session</span>
        </div>
      </header>

      {/* Main Centered Auth Card */}
      <main className="w-full max-w-md mx-auto my-6">
        <div className="text-center mb-6 space-y-2">
          <div className="inline-flex size-12 items-center justify-center rounded-2xl bg-[#EAE4D3] border border-[#DCD4C2] mb-1">
            <Sparkle className="size-6 fill-[#c96442] text-[#c96442]" />
          </div>
          <h1 className="font-serif text-3xl sm:text-4xl font-normal tracking-[-0.02em] text-[#141413]">
            {mode === 'signin' ? 'Sign in to Claude' : 'Create your account'}
          </h1>
          <p className="text-sm text-[#5b5950]">
            {mode === 'signin'
              ? 'Đăng nhập để truy cập không gian làm việc, tài liệu RAG và trợ lý AI cá nhân của riêng bạn.'
              : 'Tạo tài khoản cá nhân để lưu trữ tài liệu, bộ nhớ dài hạn và hội thoại hoàn toàn độc lập.'}
          </p>
        </div>

        <div className="bg-[#FAF9F5] border border-[#DCD4C2] rounded-2xl shadow-[0_12px_36px_rgba(20,20,19,0.07)] overflow-hidden">
          {/* Mode Switch Tabs */}
          <div className="grid grid-cols-2 bg-[#EAE4D3]/65 p-1 border-b border-[#DCD4C2]">
            <button
              type="button"
              onClick={() => {
                setMode('signin');
                setError(null);
              }}
              className={`flex items-center justify-center gap-2 py-2.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                mode === 'signin'
                  ? 'bg-white text-[#141413] shadow-2xs'
                  : 'text-[#5b5950] hover:text-[#141413]'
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
              }}
              className={`flex items-center justify-center gap-2 py-2.5 rounded-xl text-xs font-medium transition cursor-pointer ${
                mode === 'register'
                  ? 'bg-white text-[#141413] shadow-2xs'
                  : 'text-[#5b5950] hover:text-[#141413]'
              }`}
              id="login-tab-register"
            >
              <UserPlus className="size-3.5 text-[#c96442]" />
              <span>Đăng ký (Create Account)</span>
            </button>
          </div>

          <div className="p-6 space-y-5">
            {error && (
              <div className="flex items-start gap-2.5 p-3 rounded-xl bg-[#b53333]/8 border border-[#b53333]/25 text-xs text-[#b53333]">
                <AlertCircle className="size-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            {mode === 'signin' ? (
              <>
                <form onSubmit={handleSignIn} className="space-y-4">
                  <div className="space-y-1.5">
                    <label className="block text-xs font-medium text-[#3d3a35]">
                      Email hoặc Username
                    </label>
                    <div className="relative">
                      <UserIcon className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={identifier}
                        onChange={(e) => setIdentifier(e.target.value)}
                        placeholder="you@example.com hoặc username"
                        className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl pl-10 pr-3.5 py-2.5 text-sm text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                        id="login-identifier-input"
                        autoComplete="username"
                        autoFocus
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label className="block text-xs font-medium text-[#3d3a35]">
                      Mật khẩu (Password)
                    </label>
                    <div className="relative">
                      <Lock className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                      <input
                        type={showPassword ? 'text' : 'password'}
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="••••••••"
                        className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl pl-10 pr-10 py-2.5 text-sm text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                        id="login-password-input"
                        autoComplete="current-password"
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((v) => !v)}
                        className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] p-1 cursor-pointer"
                      >
                        {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                      </button>
                    </div>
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

                {/* Default Seeded Workspace Accounts (1-Click Sign In) */}
                <div className="pt-3 border-t border-[#E5E0D6] space-y-2">
                  <div className="flex items-center justify-between text-[11px] text-[#5b5950]">
                    <span className="font-medium">Tài khoản mặc định (1-Click Sign In):</span>
                    <span className="font-mono text-[10px]">Argon2id Seeded</span>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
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
                        className="flex flex-col items-start p-2 rounded-xl bg-[#EAE4D3]/55 hover:bg-[#EAE4D3] border border-[#DCD4C2] text-left transition cursor-pointer disabled:opacity-50"
                        title={`Đăng nhập nhanh: ${acc.desc}`}
                      >
                        <span className="text-[10px] font-mono font-semibold text-[#c96442]">
                          {acc.badge}
                        </span>
                        <span className="text-xs font-medium text-[#141413] truncate w-full">
                          {acc.username}
                        </span>
                        <span className="text-[10px] font-mono text-[#5b5950] truncate w-full">
                          {acc.password}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Collapsible Personal API Key Option */}
                <div className="pt-3 border-t border-[#E5E0D6]">
                  <button
                    type="button"
                    onClick={() => setShowApiKeySection((v) => !v)}
                    className="w-full flex items-center justify-between text-xs text-[#5b5950] hover:text-[#141413] py-1 transition cursor-pointer"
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
                          className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl pl-3.5 pr-10 py-2 text-xs font-mono text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                          id="login-apikey-input"
                        />
                        <button
                          type="button"
                          onClick={() => setShowApiKey((v) => !v)}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] p-1 cursor-pointer"
                        >
                          {showApiKey ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                        </button>
                      </div>
                      <button
                        type="submit"
                        disabled={isLoading}
                        className="w-full py-2 px-3 rounded-xl bg-[#141413] hover:bg-[#2c2b28] text-[#F5F4ED] text-xs font-medium transition disabled:opacity-50 cursor-pointer"
                      >
                        Xác thực API Key
                      </button>
                    </form>
                  )}
                </div>
              </>
            ) : (
              <form onSubmit={handleRegister} className="space-y-3.5">
                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#3d3a35]">
                    Họ và tên (Full Name)
                  </label>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Nguyễn Văn A"
                    className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                    id="register-fullname-input"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="block text-xs font-medium text-[#3d3a35]">
                      Username *
                    </label>
                    <div className="relative">
                      <UserIcon className="size-3.5 text-[#8a8780] absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="text"
                        value={regUsername}
                        onChange={(e) => setRegUsername(e.target.value)}
                        placeholder="username"
                        className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl pl-8 pr-3 py-2 text-sm text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                        id="register-username-input"
                        required
                      />
                    </div>
                  </div>

                  <div className="space-y-1">
                    <label className="block text-xs font-medium text-[#3d3a35]">
                      Email *
                    </label>
                    <div className="relative">
                      <Mail className="size-3.5 text-[#8a8780] absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        type="email"
                        value={regEmail}
                        onChange={(e) => setRegEmail(e.target.value)}
                        placeholder="you@email.com"
                        className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl pl-8 pr-3 py-2 text-sm text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                        id="register-email-input"
                        required
                      />
                    </div>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[#3d3a35]">
                    Mật khẩu (tối thiểu 8 ký tự, gồm chữ và số) *
                  </label>
                  <div className="relative">
                    <Lock className="size-4 text-[#8a8780] absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={regPassword}
                      onChange={(e) => setRegPassword(e.target.value)}
                      placeholder="Tạo mật khẩu an toàn"
                      className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl pl-10 pr-10 py-2 text-sm text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                      id="register-password-input"
                      autoComplete="new-password"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] p-1 cursor-pointer"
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
                                : 'bg-[#DCD4C2]'
                            }`}
                          />
                        ))}
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-[#5b5950]">
                        <span>
                          {passwordMetrics.hasLength && passwordMetrics.hasLetter && passwordMetrics.hasDigit
                            ? 'Độ mạnh mật khẩu: Đạt chuẩn Argon2id'
                            : 'Cần >= 8 ký tự, có chữ cái & chữ số'}
                        </span>
                      </div>
                    </div>
                  )}
                </div>

                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#3d3a35]">
                    Xác nhận mật khẩu *
                  </label>
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={regConfirmPassword}
                    onChange={(e) => setRegConfirmPassword(e.target.value)}
                    placeholder="Nhập lại mật khẩu"
                    className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                    id="register-confirm-password-input"
                    autoComplete="new-password"
                    required
                  />
                </div>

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
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="text-center text-xs text-[#8a8780] py-2 flex items-center justify-center gap-2">
        <CheckCircle2 className="size-3.5 text-[#2c6e49]" />
        <span>Zero-Trust Multi-Tenant Auth • Argon2id • Rotating HttpOnly Session</span>
      </footer>
    </div>
  );
}
