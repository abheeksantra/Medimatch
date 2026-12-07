// Reads an RGB-channel CSS variable so opacity modifiers (bg-card/80) still work
const token = (name) => `rgb(var(--c-${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  // Theme is switched by the `dark` class on <html> (see src/theme/ThemeContext.jsx)
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Semantic, theme-aware colours. Values live in src/index.css.
        canvas: token('canvas'),
        card: token('card'),
        subtle: { DEFAULT: token('subtle'), strong: token('subtle-strong') },
        mint: token('mint'),
        ink: { DEFAULT: token('ink'), soft: token('ink-soft') },
        muted: token('muted'),
        faint: token('faint'),
        line: { DEFAULT: token('line'), strong: token('line-strong') },
        accent: {
          DEFAULT: token('accent'),
          hover: token('accent-hover'),
          strong: token('accent-strong'),
          soft: token('accent-soft'),
          line: token('accent-line'),
        },
        primary: {
          DEFAULT: token('primary'),
          hover: token('primary-hover'),
          icon: token('primary-icon'),
        },
        'on-primary': token('on-primary'),
        warn: {
          DEFAULT: token('warn'),
          icon: token('warn-icon'),
          soft: token('warn-soft'),
          line: token('warn-line'),
        },
        danger: {
          DEFAULT: token('danger'),
          soft: token('danger-soft'),
          line: token('danger-line'),
        },
        band: { DEFAULT: token('band'), deep: token('band-deep') },

        // Fixed brand palettes (used where a colour should not change with theme)
        navy: {
          50: '#F0F4F8',
          100: '#D9E2EC',
          200: '#BCCCDC',
          300: '#9FB3C8',
          400: '#829AB1',
          500: '#627D98',
          600: '#486581',
          700: '#334E68',
          800: '#1B3A57',
          900: '#0A2540',
          950: '#06182B',
        },
        teal: {
          50: '#F0FDFA',
          100: '#CCFBF1',
          200: '#99F6E4',
          300: '#5EEAD4',
          400: '#2DD4BF',
          500: '#14B8A6',
          600: '#0D9488',
          700: '#0F766E',
          800: '#115E59',
          900: '#134E4A',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        display: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      boxShadow: {
        soft: 'var(--shadow-soft)',
        elevated: 'var(--shadow-elevated)',
        'teal-glow': '0 10px 30px -6px rgba(13, 148, 136, 0.25)',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(14px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'float-slow': {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-6px)' },
        },
        'scan-line': {
          '0%': { top: '8%', opacity: '0.2' },
          '50%': { top: '88%', opacity: '1' },
          '100%': { top: '8%', opacity: '0.2' },
        },
        'pulse-ring': {
          '0%': { transform: 'scale(0.95)', opacity: '0.7' },
          '70%': { transform: 'scale(1.12)', opacity: '0' },
          '100%': { transform: 'scale(1.12)', opacity: '0' },
        },
      },
      animation: {
        'fade-up': 'fade-up 0.55s cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'float-slow': 'float-slow 5s ease-in-out infinite',
        'scan-line': 'scan-line 1.6s ease-in-out infinite',
        'pulse-ring': 'pulse-ring 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
    },
  },
  plugins: [],
};
