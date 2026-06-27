import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // Base surface palette (enterprise dark)
        surface: {
          base: '#0a0e14',
          raised: '#111620',
          overlay: '#1a212e',
          subtle: '#222b3a',
        },
        // Brand
        brand: {
          50: '#eef4ff',
          100: '#d9e6ff',
          200: '#bcd2ff',
          300: '#8eb4ff',
          400: '#588bff',
          500: '#3366ff',
          600: '#1f4ce6',
          700: '#1a3dbf',
          800: '#1b3599',
          900: '#1c307a',
          950: '#141d4d',
        },
        // Surveillance status colors
        status: {
          online: '#22c55e',
          'online-dim': '#16a34a',
          offline: '#ef4444',
          'offline-dim': '#dc2626',
          warning: '#f59e0b',
          'warning-dim': '#d97706',
          info: '#3b82f6',
          'info-dim': '#2563eb',
          critical: '#dc2626',
          idle: '#64748b',
        },
        // Semantic aliases
        success: '#22c55e',
        danger: '#ef4444',
        accent: '#3366ff',
      },
      spacing: {
        'sidebar-collapsed': '4.5rem',
        'sidebar-expanded': '16rem',
        'topbar': '3.75rem',
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        'glow-online': '0 0 0 3px rgba(34, 197, 94, 0.15)',
        'glow-warning': '0 0 0 3px rgba(245, 158, 11, 0.15)',
        'glow-offline': '0 0 0 3px rgba(239, 68, 68, 0.15)',
        'glow-brand': '0 0 0 3px rgba(51, 102, 255, 0.15)',
        elevated: '0 10px 30px -10px rgba(0, 0, 0, 0.6)',
      },
      keyframes: {
        'pulse-rec': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.35' },
        },
        'fade-in': {
          from: { opacity: '0' },
          to: { opacity: '1' },
        },
        'slide-up': {
          from: { opacity: '0', transform: 'translateY(8px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'scale-in': {
          from: { opacity: '0', transform: 'scale(0.96)' },
          to: { opacity: '1', transform: 'scale(1)' },
        },
        shimmer: {
          '100%': { transform: 'translateX(100%)' },
        },
      },
      animation: {
        'pulse-rec': 'pulse-rec 1.4s ease-in-out infinite',
        'fade-in': 'fade-in 0.2s ease-out',
        'slide-up': 'slide-up 0.25s ease-out',
        'scale-in': 'scale-in 0.15s ease-out',
        shimmer: 'shimmer 1.5s infinite',
      },
    },
  },
  plugins: [],
};

export default config;
