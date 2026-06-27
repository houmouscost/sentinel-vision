import { NavLink, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  Camera,
  MonitorPlay,
  Activity,
  ShieldAlert,
  FolderLock,
  BarChart3,
  Settings,
  ChevronLeft,
  ChevronRight,
  ScanEye,
} from 'lucide-react';

import { cn } from '@/lib/utils';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  /** Required roles; absent means any authenticated user. */
  roles?: string[];
  end?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/cameras', label: 'Cameras', icon: Camera },
  { to: '/live', label: 'Live View', icon: MonitorPlay },
  { to: '/events', label: 'Events', icon: Activity },
  { to: '/incidents', label: 'Incidents', icon: ShieldAlert },
  { to: '/evidence', label: 'Evidence', icon: FolderLock },
  { to: '/reports', label: 'Reports', icon: BarChart3 },
  {
    to: '/settings',
    label: 'Settings',
    icon: Settings,
    roles: ['super_admin', 'admin'],
  },
];

interface SidebarProps {
  collapsed: boolean;
  onToggle: () => void;
}

export default function Sidebar({ collapsed, onToggle }: SidebarProps) {
  const location = useLocation();

  return (
    <aside
      className={cn(
        'sticky top-0 z-30 hidden h-screen shrink-0 flex-col border-r border-white/[0.06] bg-surface-raised transition-[width] duration-200 md:flex',
        collapsed ? 'w-sidebar-collapsed' : 'w-sidebar-expanded',
      )}
    >
      {/* Brand */}
      <div className="flex h-topbar items-center gap-2.5 border-b border-white/[0.06] px-4">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-500 text-white">
          <ScanEye size={18} />
        </div>
        {!collapsed && (
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-white">
              Sentinel Vision
            </p>
            <p className="truncate text-[11px] text-slate-500">
              Surveillance &amp; Audit
            </p>
          </div>
        )}
      </div>

      {/* Nav */}
      <nav className="flex-1 space-y-1 overflow-y-auto scrollbar-thin px-2 py-3">
        {NAV_ITEMS.map((item) => {
          const active =
            item.to === '/dashboard'
              ? location.pathname === item.to
              : location.pathname.startsWith(item.to);
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              title={collapsed ? item.label : undefined}
              className={cn(
                'group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
                active
                  ? 'bg-brand-500/10 text-white'
                  : 'text-slate-400 hover:bg-white/[0.04] hover:text-slate-100',
                collapsed && 'justify-center',
              )}
            >
              <item.icon
                size={18}
                className={cn(active ? 'text-brand-400' : '')}
              />
              {!collapsed && <span className="truncate">{item.label}</span>}
              {active && !collapsed && (
                <span className="ml-auto h-1.5 w-1.5 rounded-full bg-brand-400" />
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* Collapse toggle */}
      <div className="border-t border-white/[0.06] p-2">
        <button
          onClick={onToggle}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="btn-focus flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-slate-400 hover:bg-white/[0.04] hover:text-slate-200"
        >
          {collapsed ? <ChevronRight size={18} /> : (
            <>
              <ChevronLeft size={18} />
              <span className="text-xs">Collapse</span>
            </>
          )}
        </button>
      </div>
    </aside>
  );
}
