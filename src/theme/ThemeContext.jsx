import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';

// Single source of truth for the light/dark theme.
// index.html applies the saved theme before first paint; this provider keeps
// React, the <html> class and localStorage in sync afterwards.
const STORAGE_KEY = 'medimatch-theme';
const THEME_COLORS = { light: '#F8FAFC', dark: '#101923' };

const ThemeContext = createContext(null);

function readInitialTheme() {
  if (typeof document === 'undefined') return 'light';
  return document.documentElement.classList.contains('dark') ? 'dark' : 'light';
}

export function ThemeProvider({ children }) {
  const [theme, setTheme] = useState(readInitialTheme);

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle('dark', theme === 'dark');
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', THEME_COLORS[theme]);
    try {
      localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      /* storage unavailable (private mode): theme still works for this visit */
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    const root = document.documentElement;
    // Briefly enable colour transitions so the switch feels smooth, then remove
    root.classList.add('theme-switching');
    setTheme((current) => (current === 'dark' ? 'light' : 'dark'));
    window.setTimeout(() => root.classList.remove('theme-switching'), 300);
  }, []);

  return <ThemeContext.Provider value={{ theme, toggleTheme }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const context = useContext(ThemeContext);
  if (!context) throw new Error('useTheme must be used inside <ThemeProvider>');
  return context;
}
