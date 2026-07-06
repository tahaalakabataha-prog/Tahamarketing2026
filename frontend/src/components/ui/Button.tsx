import type { ButtonHTMLAttributes, PropsWithChildren } from 'react'
import type { LucideIcon } from 'lucide-react'
import { Loader2 } from 'lucide-react'

type ButtonVariant = 'primary' | 'secondary' | 'ghost'
type ButtonSize = 'md' | 'sm'

type ButtonProps = PropsWithChildren<ButtonHTMLAttributes<HTMLButtonElement>> & {
  variant?: ButtonVariant
  size?: ButtonSize
  icon?: LucideIcon
  loading?: boolean
  fullWidth?: boolean
}

export function Button({
  children,
  className = '',
  variant = 'primary',
  size = 'md',
  icon: Icon,
  loading = false,
  fullWidth = false,
  disabled,
  ...props
}: ButtonProps) {
  const isDisabled = disabled || loading
  return (
    <button
      {...props}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      className={[
        'ui-button',
        `ui-button--${variant}`,
        size === 'sm' ? 'ui-button--sm' : '',
        fullWidth ? 'ui-button--full' : '',
        loading ? 'ui-button--loading' : '',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {loading ? (
        <Loader2 size={16} strokeWidth={2} className="ui-button__spinner" aria-hidden="true" />
      ) : Icon ? (
        <Icon size={16} strokeWidth={1.8} aria-hidden="true" />
      ) : null}
      <span>{children}</span>
    </button>
  )
}
