import { Moon, Sun } from 'lucide-react'
import { useTheme } from '../../lib/theme'

export function ThemeToggle({ testId = 'theme-toggle-button' }: { testId?: string }) {
  const { theme, toggleTheme } = useTheme()
  const isDark = theme === 'dark'
  const label = isDark ? 'التبديل إلى الوضع الفاتح' : 'التبديل إلى الوضع الداكن'

  return (
    <button
      type="button"
      onClick={toggleTheme}
      className="icon-button theme-toggle"
      aria-label={label}
      title={label}
      data-testid={testId}
    >
      {isDark ? <Sun size={18} strokeWidth={1.6} /> : <Moon size={18} strokeWidth={1.6} />}
    </button>
  )
}
