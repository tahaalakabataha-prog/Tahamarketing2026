import type { InputHTMLAttributes, PropsWithChildren, TextareaHTMLAttributes } from 'react'

type BaseProps = PropsWithChildren<{
  label: string
  testId: string
}>

export function FieldGroup({ label, testId, children }: BaseProps) {
  return (
    <label className="field-group" data-testid={`${testId}-group`}>
      <span className="field-group__label" data-testid={`${testId}-label`}>{label}</span>
      {children}
    </label>
  )
}

export function TextInput({ testId, className = '', ...props }: InputHTMLAttributes<HTMLInputElement> & { testId: string }) {
  return <input {...props} className={`ui-input ${className}`.trim()} data-testid={testId} />
}

export function TextArea({ testId, className = '', ...props }: TextareaHTMLAttributes<HTMLTextAreaElement> & { testId: string }) {
  return <textarea {...props} className={`ui-textarea ${className}`.trim()} data-testid={testId} />
}