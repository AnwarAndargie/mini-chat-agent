import { useEffect, useState } from "react"
import { Check, Copy } from "lucide-react"
import { Button } from "@/components/ui/button"

const CONFIRMATION_MS = 1600

export function CopyButton({ text }: { text: string }) {
    const [copied, setCopied] = useState(false)

    useEffect(() => {
        if (!copied) return
        const timer = setTimeout(() => setCopied(false), CONFIRMATION_MS)
        return () => clearTimeout(timer)
    }, [copied])

    const copy = async () => {
        await navigator.clipboard.writeText(text)
        setCopied(true)
    }

    const Icon = copied ? Check : Copy
    return (
        <Button variant="ghost" size="sm" onClick={copy} className="-ml-2.5 text-muted-foreground">
            <Icon aria-hidden />
            <span aria-live="polite">{copied ? "Copied" : "Copy"}</span>
        </Button>
    )
}
