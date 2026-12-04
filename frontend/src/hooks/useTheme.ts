import { useEffect, useState } from 'react';

export function useTheme(defaultDark = true) {
  const [isDark, setIsDark] = useState<boolean>(defaultDark);

  useEffect(() => {
    const root = document.documentElement;
    if (isDark) {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
  }, [isDark]);

  return {
    isDark,
    setIsDark,
    toggleTheme: () => setIsDark((prev) => !prev),
  };
}
