import type { ButtonHTMLAttributes, Ref } from 'react'

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost'

const styles: Record<Variant, string> = {
  primary: 'bg-indigo-600 text-white hover:bg-indigo-700 focus-visible:outline-indigo-600 disabled:bg-indigo-300',
  secondary: 'bg-white text-gray-800 border border-gray-300 hover:bg-gray-100 focus-visible:outline-indigo-600 disabled:text-gray-400',
  danger: 'bg-white text-red-700 border border-red-300 hover:bg-red-50 focus-visible:outline-red-600 disabled:text-red-300',
  ghost: 'text-gray-700 hover:bg-gray-100 focus-visible:outline-indigo-600 disabled:text-gray-400',
}

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  ref?: Ref<HTMLButtonElement>
}

export function Button({ variant = 'primary', className = '', type = 'button', ...rest }: Props) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 disabled:cursor-not-allowed ${styles[variant]} ${className}`}
      {...rest}
    />
  )
}
