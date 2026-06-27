import { useNavigate } from 'react-router-dom';
import {
  ScanEye,
  ShieldCheck,
  Activity,
  Cpu,
} from 'lucide-react';

import LoginForm from '@/components/auth/LoginForm';
import { useAuth } from '@/hooks/useAuth';

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();

  const handleLogin = async (creds: Parameters<typeof login>[0]) => {
    await login(creds);
    navigate('/dashboard', { replace: true });
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Branding panel */}
      <div className="relative hidden flex-col justify-between overflow-hidden bg-surface-raised p-10 lg:flex">
        <div
          className="pointer-events-none absolute inset-0 opacity-30"
          style={{
            background:
              'radial-gradient(60% 60% at 20% 10%, rgba(51,102,255,0.25), transparent), radial-gradient(50% 50% at 90% 90%, rgba(34,197,94,0.15), transparent)',
          }}
        />
        <div className="relative flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-500 text-white">
            <ScanEye size={22} />
          </div>
          <div>
            <p className="text-base font-semibold text-white">Sentinel Vision</p>
            <p className="text-xs text-slate-400">
              AI-Powered Smart Visual Surveillance &amp; Audit
            </p>
          </div>
        </div>

        <div className="relative space-y-6">
          <h1 className="max-w-md text-3xl font-bold leading-tight text-white">
            See everything.
            <br />
            Miss nothing.
          </h1>
          <p className="max-w-md text-sm text-slate-400">
            Real-time AI detection, audit-grade evidence retention, and unified
            command over every camera in your operation — all in one console.
          </p>
          <div className="grid max-w-md grid-cols-2 gap-3">
            <Feature icon={Cpu} label="Edge AI inference" />
            <Feature icon={Activity} label="Live event stream" />
            <Feature icon={ShieldCheck} label="Chain-of-custody audit" />
            <Feature icon={ScanEye} label="Anomaly detection" />
          </div>
        </div>

        <p className="relative text-xs text-slate-500">
          © {new Date().getFullYear()} Sentinel Vision. All rights reserved.
        </p>
      </div>

      {/* Form panel */}
      <div className="flex items-center justify-center bg-surface-base p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8">
            <h2 className="text-xl font-semibold text-white">Welcome back</h2>
            <p className="mt-1 text-sm text-slate-400">
              Sign in to access your surveillance console.
            </p>
          </div>

          <LoginForm onSubmit={handleLogin} />

          <p className="mt-6 text-center text-xs text-slate-500">
            Protected by enterprise-grade encryption ·{' '}
            <span className="text-brand-400">Need access?</span>
          </p>
        </div>
      </div>
    </div>
  );
}

function Feature({ icon: Icon, label }: { icon: typeof Cpu; label: string }) {
  return (
    <div className="flex items-center gap-2.5 rounded-lg border border-white/[0.06] bg-surface-base/50 px-3 py-2.5">
      <Icon size={16} className="text-brand-400" />
      <span className="text-xs text-slate-300">{label}</span>
    </div>
  );
}
