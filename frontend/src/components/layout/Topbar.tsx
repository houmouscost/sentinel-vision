import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Bell,
  Menu,
  Moon,
  Search,
  Sun,
  LogOut,
  User as UserIcon,
  Settings as SettingsIcon,
  ChevronDown,
  CheckCircle2,
} from 'lucide-react';

import { useAuth } from '@/hooks/useAuth';
import { useThemeStore } from '@/store/themeStore';
import { useWebSocket } from '@/hooks/useWebSocket';
import { cn, initials } from '@/lib/utils';

interface TopbarProps {
  onToggleSidebar: () => void;
}

export default function Topbar({ onToggleSidebar }: TopbarProps) {
  const { user, signOut } = useAuth();
  const { resolved, toggle } = useThemeStore();
  const { connected } = useWebSocket();
  const navigate = useNavigate();

  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);
  const notifRef = useRef<HTMLDivElement>(null);

  // Close popovers on outside click.
  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(e.target as Node)) {
        setUserMenuOpen(false);
      }
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  return (
    <header className="sticky top-0 z-40 flex h-topbar items-center gap-3 border-b border-white/[0.06] bg-surface-base/80 px-4 backdrop-blur-md">
      {/* Mobile sidebar toggle */}
      <button
        onClick={onToggleSidebar}
        className="btn-focus -ml-1 rounded-md p-1.5 text-slate-400 hover:bg-white/5 hover:text-white md:hidden"
        aria-label="Toggle sidebar"
      >
        <Menu size={20} />
      </button>

      {/* Search */}
      <div className="relative hidden max-w-md flex-1 sm:block">
        <Search
          size={16}
          className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500"
        />
        <input
          type="search"
          placeholder="Search cameras, events, incidents…"
          className="input-field pl-9"
        />
      </div>

      <div className="ml-auto flex items-center gap-1.5">
        {/* System status indicator */}
        <div className="hidden items-center gap-1.5 rounded-full border border-white/10 px-2.5 py-1 text-xs lg:flex">
          <span
            className={cn(
              'h-2 w-2 rounded-full',
              connected
                ? 'bg-status-online animate-pulse'
                : 'bg-status-offline',
            )}
          />
          <span className="text-slate-400">
            {connected ? 'Live' : 'Disconnected'}
          </span>
        </div>

        {/* Theme toggle */}
        <button
          onClick={toggle}
          aria-label="Toggle theme"
          className="btn-focus rounded-md p-2 text-slate-400 hover:bg-white/5 hover:text-white"
        >
          {resolved === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
        </button>

        {/* Notifications */}
        <div className="relative" ref={notifRef}>
          <button
            onClick={() => setNotifOpen((o) => !o)}
            aria-label="Notifications"
            className="btn-focus relative rounded-md p-2 text-slate-400 hover:bg-white/5 hover:text-white"
          >
            <Bell size={18} />
            <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-status-warning" />
          </button>

          {notifOpen && (
            <div className="absolute right-0 mt-2 w-80 origin-top-right rounded-xl border border-white/10 bg-surface-raised shadow-elevated animate-scale-in">
              <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
                <p className="text-sm font-semibold text-white">Notifications</p>
                <button className="text-xs text-brand-400 hover:underline">
                  Mark all read
                </button>
              </div>
              <div className="max-h-80 overflow-y-auto scrollbar-thin p-2">
                {sampleNotifications.map((n) => (
                  <div
                    key={n.id}
                    className="flex gap-3 rounded-lg px-2 py-2.5 hover:bg-white/[0.03]"
                  >
                    <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-status-info/10 text-status-info">
                      <CheckCircle2 size={16} />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm text-slate-200">{n.title}</p>
                      <p className="truncate text-xs text-slate-500">
                        {n.message}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* User menu */}
        <div className="relative" ref={userMenuRef}>
          <button
            onClick={() => setUserMenuOpen((o) => !o)}
            className="btn-focus flex items-center gap-2 rounded-lg py-1 pl-1 pr-2 hover:bg-white/5"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-brand-500/20 text-xs font-semibold text-brand-300">
              {user ? initials(user.fullName) : '??'}
            </span>
            <span className="hidden text-left sm:block">
              <span className="block text-xs font-medium leading-tight text-white">
                {user?.fullName ?? 'User'}
              </span>
              <span className="block text-[11px] capitalize leading-tight text-slate-500">
                {user?.role?.replace('_', ' ') ?? '—'}
              </span>
            </span>
            <ChevronDown size={14} className="text-slate-500" />
          </button>

          {userMenuOpen && (
            <div className="absolute right-0 mt-2 w-56 origin-top-right rounded-xl border border-white/10 bg-surface-raised shadow-elevated animate-scale-in">
              <div className="border-b border-white/[0.06] px-4 py-3">
                <p className="truncate text-sm font-medium text-white">
                  {user?.fullName}
                </p>
                <p className="truncate text-xs text-slate-500">{user?.email}</p>
              </div>
              <div className="p-1.5">
                <MenuItem
                  icon={<UserIcon size={16} />}
                  label="Profile"
                  onClick={() => navigate('/settings')}
                />
                <MenuItem
                  icon={<SettingsIcon size={16} />}
                  label="Settings"
                  onClick={() => navigate('/settings')}
                />
                <div className="my-1 border-t border-white/[0.06]" />
                <MenuItem
                  icon={<LogOut size={16} />}
                  label="Sign out"
                  danger
                  onClick={signOut}
                />
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

function MenuItem({
  icon,
  label,
  onClick,
  danger,
}: {
  icon: React.ReactNode;
  label: string;
  onClick?: () => void;
  danger?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        'flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-sm transition-colors',
        danger
          ? 'text-status-offline hover:bg-status-offline/10'
          : 'text-slate-300 hover:bg-white/5 hover:text-white',
      )}
    >
      {icon}
      {label}
    </button>
  );
}

const sampleNotifications = [
  {
    id: '1',
    title: 'Intrusion detected — Loading Bay',
    message: 'Camera CAM-014 flagged unauthorized entry · 2m ago',
  },
  {
    id: '2',
    title: 'Camera CAM-003 went offline',
    message: 'Connection lost to North Entrance · 18m ago',
  },
  {
    id: '3',
    title: 'Incident INC-2049 escalated',
    message: 'Severity raised to High · 1h ago',
  },
];
