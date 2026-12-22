import type { KeyboardEvent } from "react"
import { ArrowUp, Square } from "lucide-react"
import { Button } from "@/components/ui/button"

interface ComposerProps {
    value: string
    onChange: (value: string) => void
    onSend: () => void
    onStop: () => void
    isStreaming: boolean
    placeholder: string
}

/** Focus the box right away only with a mouse: on touch screens that would open the keyboard. */
const hasMouse = window.matchMedia("(pointer: fine)").matches

/** Message box: Enter sends, Shift+Enter adds a line. While a reply streams, the button stops it. */
export function Composer({ value, onChange, onSend, onStop, isStreaming, placeholder }: ComposerProps) {
    const handleKeyDown = (e: KeyboardEvent) => {
        // While an input method is composing (e.g. Japanese), Enter picks a candidate.
        if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault()
            onSend()
        }
    }

    return (
        <div className="flex w-full items-end gap-2 rounded-[1.375rem] border border-input bg-card p-2 pl-5 shadow-[0_1px_2px_rgb(0_0_0/0.04),0_12px_32px_-12px_rgb(0_0_0/0.14)] transition-colors focus-within:border-foreground/45">
            <textarea
                rows={1}
                autoFocus={hasMouse}
                value={value}
                onChange={(e) => onChange(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder={placeholder}
                aria-label="Message"
                className="field-sizing-content max-h-52 min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2 text-[17px] leading-6 outline-none placeholder:text-muted-foreground"
            />
            {isStreaming ? (
                <Button size="icon-lg" className="rounded-full" aria-label="Stop generating" onClick={onStop}>
                    <Square className="size-3.5 fill-current" />
                </Button>
            ) : (
                <Button
                    size="icon-lg"
                    className="rounded-full bg-highlight text-highlight-foreground hover:bg-highlight/80 disabled:bg-secondary disabled:text-muted-foreground disabled:opacity-100"
                    aria-label="Send"
                    disabled={!value.trim()}
                    onClick={onSend}
                >
                    <ArrowUp className="size-5" />
                </Button>
            )}
        </div>
    )
}
