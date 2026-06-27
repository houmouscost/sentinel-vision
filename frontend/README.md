# Sentinel Vision — Frontend

AI-Powered Smart Visual Surveillance & Audit System.

Dark, enterprise-grade surveillance console built with **React + TypeScript +
Vite + Tailwind CSS + React Query + Zustand**. UI aesthetic inspired by
Linear / Verkada.

## Tech Stack

| Concern            | Library                          |
| ------------------ | -------------------------------- |
| Framework          | React 18                         |
| Build tool         | Vite 5                           |
| Language           | TypeScript (strict)              |
| Styling            | Tailwind CSS 3                   |
| Server state       | @tanstack/react-query            |
| Client state       | Zustand (persisted)              |
| Routing            | react-router-dom v6              |
| HTTP               | Axios (interceptors + refresh)   |
| Realtime           | socket.io-client                 |
| Charts             | Recharts                         |
| Icons              | lucide-react                     |

## Getting Started

```bash
# 1. Install dependencies
npm install

# 2. Start the dev server (proxies /api + /ws to localhost:8000)
npm run dev

# 3. Type-check / lint / build
npm run type-check
npm run lint
npm run build
```

The dev server runs on http://localhost:5173 and proxies `/api` and `/ws` to the
backend at http://localhost:8000 (configurable in `vite.config.ts`).

## Project Structure

```
src/
├── main.tsx                # Entry: QueryClient + Router + theme init
├── App.tsx                 # Routes + auth guard + socket lifecycle
├── index.css               # Tailwind layers + custom utilities
├── types/                  # Shared domain types
├── lib/
│   ├── api.ts              # Axios instance, token refresh, error norm
│   ├── ws.ts               # Socket.io realtime client (singleton)
│   └── utils.ts            # cn(), formatters
├── store/                  # Zustand stores (auth, theme, camera)
├── hooks/                  # useAuth, useCameras, useEvents, useWebSocket
├── components/
│   ├── layout/             # Sidebar, Topbar, AppLayout
│   ├── ui/                 # Button, Card, StatusBadge, KpiCard, DataTable, Modal
│   └── auth/               # ProtectedRoute, LoginForm
└── pages/                  # Dashboard, Cameras, LiveView, Events,
                            # Incidents, Evidence, Reports, Settings, Login
```

## Theming

Dark mode is the default (`class="dark"` on `<html>`). Toggle via the topbar sun
/ moon control, or set `mode: 'system'` to follow OS preference. The theme
persist layer lives in `src/store/themeStore.ts`.

Status colour tokens (defined in `tailwind.config.ts`):
`status.online` (green), `status.offline` (red), `status.warning` (amber),
`status.info` (blue).

## Docker

```bash
docker build -t sentinel-vision-frontend .
docker run -p 8080:80 sentinel-vision-frontend
```

nginx serves the SPA and reverse-proxies `/api` and `/ws` to the `backend`
upstream — adjust the upstream host in `nginx.conf` to match your deployment.
