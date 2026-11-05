/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect } from 'react';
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
  Cpu,
} from 'lucide-react';
import { AuthSession } from '../types';

interface LoginScreenProps {
  apiBase: string;
  onLoginSuccess: (session: AuthSession, openAdminImmediately?: boolean) => void;
}

interface DemoKeyInfo {
  id: string;
  name: string;
  key_value: string;
  role: 'admin' | 'user';
  allowed_models: string[];
  default_model?: string;
}

export default function LoginScreen({ apiBase, onLoginSuccess }: LoginScreenProps) {
  const [mode, setMode] = useState<'apikey' | 'admin'>('apikey');
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [showKey, setShowKey] = useState(false);
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [demoKeys, setDemoKeys] = useState<DemoKeyInfo[]>([]);

  useEffect(() => {
    fetch(`${apiBase}/api/auth/demo-keys`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.keys && Array.isArray(data.keys)) {
          setDemoKeys(data.keys);
        }
      })
      .catch(() => {});
  }, [apiBase]);

  const handleSubmitApiKey = async (e?: React.FormEvent, overrideKey?: string, openAdmin = false) => {
    if (e) e.preventDefault();
    const keyToUse = (overrideKey ?? apiKeyInput).trim();
    if (!keyToUse) {
      setError('Vui lòng nhập API Key để tiếp tục.');
      return;
    }
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ api_key: keyToUse }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.valid) {
        setError(data.detail || data.error || 'API Key không hợp lệ hoặc đã bị vô hiệu hóa.');
        return;
      }
      onLoginSuccess(data as AuthSession, openAdmin);
    } catch (err: any) {
      setError('Không thể kết nối tới máy chủ Backend. Vui lòng kiểm tra server.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmitAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.valid) {
        setError(data.detail || data.error || 'Thông tin đăng nhập Admin không chính xác.');
        return;
      }
      onLoginSuccess(data as AuthSession, true);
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
          <Cpu className="size-3.5 text-[#c96442]" />
          <span>Upstream Proxy:</span>
          <code className="font-mono text-[11px] bg-[#EAE4D3] px-1.5 py-0.5 rounded">
            localhost:8080/v1/models
          </code>
        </div>
      </header>

      {/* Main Centered Login Card */}
      <main className="w-full max-w-md mx-auto my-8">
        <div className="text-center mb-7 space-y-2">
          <div className="inline-flex size-12 items-center justify-center rounded-2xl bg-[#EAE4D3] border border-[#DCD4C2] mb-1">
            <Sparkle className="size-6 fill-[#c96442] text-[#c96442]" />
          </div>
          <h1 className="font-serif text-3xl sm:text-4xl font-normal tracking-[-0.02em] text-[#141413]">
            Welcome to Claude
          </h1>
          <p className="text-sm text-[#5b5950]">
            Sign in with your API Key to access your authorized models, projects, and multimodal knowledge base.
          </p>
        </div>

        <div className="bg-[#FAF9F5] border border-[#DCD4C2] rounded-2xl shadow-[0_12px_36px_rgba(20,20,19,0.07)] overflow-hidden">
          {/* Mode Switch Tabs */}
          <div className="grid grid-cols-2 bg-[#EAE4D3]/65 p-1 border-b border-[#DCD4C2]">
            <button
              type="button"
              onClick={() => {
                setMode('apikey');
                setError(null);
              }}
              className={`flex items-center justify-center gap-2 py-2 rounded-xl text-xs font-medium transition cursor-pointer ${
                mode === 'apikey'
                  ? 'bg-white text-[#141413] shadow-2xs'
                  : 'text-[#5b5950] hover:text-[#141413]'
              }`}
              id="login-tab-apikey"
            >
              <KeyRound className="size-3.5 text-[#c96442]" />
              <span>User API Key</span>
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('admin');
                setError(null);
              }}
              className={`flex items-center justify-center gap-2 py-2 rounded-xl text-xs font-medium transition cursor-pointer ${
                mode === 'admin'
                  ? 'bg-white text-[#141413] shadow-2xs'
                  : 'text-[#5b5950] hover:text-[#141413]'
              }`}
              id="login-tab-admin"
            >
              <ShieldCheck className="size-3.5 text-[#c96442]" />
              <span>Admin Console</span>
            </button>
          </div>

          <div className="p-6 space-y-5">
            {error && (
              <div className="flex items-start gap-2.5 p-3 rounded-xl bg-[#b53333]/8 border border-[#b53333]/25 text-xs text-[#b53333]">
                <AlertCircle className="size-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            {mode === 'apikey' ? (
              <form onSubmit={(e) => handleSubmitApiKey(e)} className="space-y-4">
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[#3d3a35]">
                    Enter your Workspace API Key
                  </label>
                  <div className="relative">
                    <input
                      type={showKey ? 'text' : 'password'}
                      value={apiKeyInput}
                      onChange={(e) => setApiKeyInput(e.target.value)}
                      placeholder="sk-claude-..."
                      className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl pl-3.5 pr-10 py-2.5 text-sm font-mono text-[#141413] placeholder:text-[#9a9893] focus:outline-none transition"
                      id="login-apikey-input"
                      autoFocus
                    />
                    <button
                      type="button"
                      onClick={() => setShowKey((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] p-1 cursor-pointer"
                    >
                      {showKey ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                    </button>
                  </div>
                  <p className="text-[11px] text-[#8a8780]">
                    Each API Key unlocks the specific models configured by the Administrator from{' '}
                    <code className="font-mono">localhost:8080</code>.
                  </p>
                </div>

                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-sm font-medium transition disabled:opacity-50 cursor-pointer"
                  id="login-apikey-submit-btn"
                >
                  {isLoading ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <>
                      <span>Continue with API Key</span>
                      <ArrowRight className="size-4" />
                    </>
                  )}
                </button>
              </form>
            ) : (
              <form onSubmit={handleSubmitAdmin} className="space-y-4">
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[#3d3a35]">
                    Admin Username
                  </label>
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="admin"
                    className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl px-3.5 py-2.5 text-sm text-[#141413] focus:outline-none transition"
                    id="login-admin-username"
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="block text-xs font-medium text-[#3d3a35]">
                    Admin Password
                  </label>
                  <input
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Default: admin123"
                    className="w-full bg-white border border-[#DCD4C2] focus:border-[#c96442] rounded-xl px-3.5 py-2.5 text-sm text-[#141413] focus:outline-none transition"
                    id="login-admin-password"
                    autoFocus
                  />
                  <p className="text-[11px] text-[#8a8780]">
                    Default local credentials: <code className="font-mono">admin</code> /{' '}
                    <code className="font-mono">admin123</code>
                  </p>
                </div>

                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#141413] hover:bg-[#2c2b28] text-[#F5F4ED] text-sm font-medium transition disabled:opacity-50 cursor-pointer"
                  id="login-admin-submit-btn"
                >
                  {isLoading ? (
                    <Loader2 className="size-4 animate-spin" />
                  ) : (
                    <>
                      <ShieldCheck className="size-4 text-[#c96442]" />
                      <span>Open Admin Console</span>
                    </>
                  )}
                </button>
              </form>
            )}

            {/* Quick-Fill Preconfigured Keys for Instant Testing */}
            {demoKeys.length > 0 && (
              <div className="pt-4 border-t border-[#E5E0D6] space-y-2">
                <div className="flex items-center justify-between text-[11px] text-[#8a8780]">
                  <span className="font-medium uppercase tracking-wider">
                    Quick Access Keys (Pre-seeded)
                  </span>
                  <span>1-click sign in</span>
                </div>
                <div className="space-y-1.5 max-h-44 overflow-y-auto pr-0.5">
                  {demoKeys.map((dk) => (
                    <div
                      key={dk.id}
                      className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-[#F5F4ED] hover:bg-[#EAE4D3]/75 border border-[#E5E0D6] transition text-xs"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-1.5">
                          <span className="font-medium text-[#141413] truncate">
                            {dk.name}
                          </span>
                          <span
                            className={`px-1.5 py-0.2 rounded text-[9px] font-mono uppercase ${
                              dk.role === 'admin'
                                ? 'bg-[#c96442]/15 text-[#c96442] font-semibold'
                                : 'bg-[#DCD4C2] text-[#3d3a35]'
                            }`}
                          >
                            {dk.role}
                          </span>
                        </div>
                        <div className="text-[10.5px] font-mono text-[#8a8780] truncate mt-0.5">
                          {dk.key_value} •{' '}
                          {dk.allowed_models.includes('*')
                            ? 'All 19 models'
                            : `${dk.allowed_models.length} models`}
                        </div>
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            setApiKeyInput(dk.key_value);
                            handleSubmitApiKey(undefined, dk.key_value, false);
                          }}
                          className="px-2.5 py-1 rounded-lg bg-white hover:bg-[#c96442] hover:text-white text-[#141413] border border-[#DCD4C2] text-[11px] font-medium transition cursor-pointer"
                        >
                          Use Key
                        </button>
                        {dk.role === 'admin' && (
                          <button
                            type="button"
                            onClick={() => {
                              setApiKeyInput(dk.key_value);
                              handleSubmitApiKey(undefined, dk.key_value, true);
                            }}
                            className="px-2 py-1 rounded-lg bg-[#141413] hover:bg-[#3d3a35] text-white text-[11px] font-medium transition cursor-pointer"
                            title="Sign in and open Admin Dashboard"
                          >
                            Admin
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="text-center text-xs text-[#8a8780] py-2 flex items-center justify-center gap-2">
        <CheckCircle2 className="size-3.5 text-[#2c6e49]" />
        <span>Anthropic Editorial Design • Unified UUIDv7 Multimodal RAG • Per-Key Model Governance</span>
      </footer>
    </div>
  );
}
