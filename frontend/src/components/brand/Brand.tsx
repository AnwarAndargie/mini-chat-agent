import { Activity } from "lucide-react"
import { cn } from "@/lib/utils"

export const PRODUCT_NAME = "Pulse"
export const PRODUCT_TAGLINE = "Live trends and news, researched and cited."

interface BrandProps {
    className?: string
    /** Show the tagline under the name. */
    withTagline?: boolean
}

/** Product mark and name, shared by the sidebar and the sign-in page. */
export function Brand({ className, withTagline = false }: BrandProps) {
    return (
        <div className={cn("flex items-center gap-2", className)}>
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <Activity className="h-4 w-4" aria-hidden />
            </div>
            <div className="min-w-0">
                <span className="block truncate text-sm font-semibold">{PRODUCT_NAME}</span>
                {withTagline && (
                    <span className="block truncate text-xs text-muted-foreground">{PRODUCT_TAGLINE}</span>
                )}
            </div>
        </div>
    )
}
