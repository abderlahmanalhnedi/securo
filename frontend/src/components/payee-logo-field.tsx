import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { ImagePlus, Trash2 } from 'lucide-react'

import { PayeeLogo } from '@/components/payee-logo'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { payees as payeesApi } from '@/lib/api'
import { invalidateFinancialQueries } from '@/lib/invalidate-queries'
import type { Payee } from '@/types'

/**
 * A payee's logo in its form. Saved as soon as it is picked, like the logo of
 * the invoices, so it takes a payee that already exists. Mount it with the
 * payee's id as its key.
 */
export function PayeeLogoField({ payee }: { payee: Payee }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const fileInput = useRef<HTMLInputElement>(null)
  // The form was opened on a copy of the payee, which doesn't follow a change.
  const [logoId, setLogoId] = useState(payee.logo_id ?? null)

  const change = useMutation({
    mutationFn: (file: File | null) =>
      file ? payeesApi.uploadLogo(payee.id, file) : payeesApi.removeLogo(payee.id),
    onSuccess: (saved) => {
      setLogoId(saved.logo_id ?? null)
      queryClient.invalidateQueries({ queryKey: ['payees'] })
      invalidateFinancialQueries(queryClient)
    },
  })

  const empty = (
    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-border bg-muted/40">
      <ImagePlus className="h-5 w-5 text-muted-foreground" aria-hidden="true" />
    </div>
  )

  return (
    <div className="space-y-2">
      <Label>{t('payees.logo')}</Label>
      <div className="flex items-center gap-3">
        {logoId ? <PayeeLogo logoId={logoId} size="xl" fallback={empty} /> : empty}
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={change.isPending}
          onClick={() => fileInput.current?.click()}
        >
          {logoId ? t('payees.logoReplace') : t('payees.logoUpload')}
        </Button>
        {logoId && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={change.isPending}
            onClick={() => change.mutate(null)}
            aria-label={t('payees.logoRemove')}
          >
            <Trash2 className="h-4 w-4" />
          </Button>
        )}
        <input
          ref={fileInput}
          type="file"
          accept="image/png,image/jpeg,image/webp,image/gif"
          className="hidden"
          aria-label={t('payees.logo')}
          data-testid="payee-logo-input"
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) change.mutate(file)
            event.target.value = ''
          }}
        />
      </div>
      {change.isError && (
        <p role="alert" className="text-xs text-rose-700 dark:text-rose-400">
          {t('payees.logoFailed')}
        </p>
      )}
    </div>
  )
}
