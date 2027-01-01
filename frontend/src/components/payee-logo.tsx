import type { ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'

import { payees as payeesApi } from '@/lib/api'
import { cn } from '@/lib/utils'

const SIZES = {
  xs: 'w-4 h-4 rounded',
  sm: 'w-6 h-6 rounded-md',
  md: 'w-8 h-8 rounded-lg',
  lg: 'w-10 h-10 rounded-xl',
  xl: 'w-11 h-11 rounded-xl',
} as const

/**
 * The image a person picked for a payee, in the same box as a category's icon.
 * `fallback` stands in until it is here, and for good when it can't be read:
 * a row shared from another workspace names a logo this one has no file for.
 */
export function PayeeLogo({
  logoId,
  size = 'md',
  className,
  fallback = null,
}: {
  logoId: string
  size?: keyof typeof SIZES
  className?: string
  fallback?: ReactNode
}) {
  // By image and not by row: a page with twenty purchases at one shop asks once.
  const { data: source } = useQuery({
    queryKey: ['payee-logo', logoId],
    queryFn: () => payeesApi.logo(logoId),
    staleTime: Infinity,
    retry: false,
  })
  if (!source) return <>{fallback}</>
  return (
    <div
      className={cn(
        SIZES[size],
        // White in both themes: most logos are drawn for it.
        'flex items-center justify-center shrink-0 overflow-hidden bg-white border border-border',
        className,
      )}
    >
      {/* The name is always next to it. */}
      <img src={source} alt="" className="w-full h-full object-contain" data-testid="payee-logo" />
    </div>
  )
}
