import { forwardRef, useCallback } from "react"
import { ArrowUp, Square } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"

interface ChatInputProps {
    value: string
    onChange: (value: string) => void
    onSend: () => void
    onStop: () => void
    isStreaming: boolean
}

/** Message box: Enter sends, Shift+Enter adds a line; while a reply streams the button stops it. */
export const ChatInput = forwardRef<HTMLTextAreaElement, ChatInputProps>(function ChatInput(
    { value, onChange, onSend, onStop, isStreaming },
    ref,
) {
    const handleKeyDown = useCallback(
        (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault()
                onSend()
            }
        },
        [onSend],
    )

    return (
        <div className="relative w-full rounded-xl border border-input bg-muted/30 shadow-sm focus-within:ring-1 focus-within:ring-ring focus-within:ring-offset-2 focus-within:ring-offset-background">
            <Textarea
                ref={ref}
                value={value}
                onChange={(e) => onChange(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask what's trending, or about any story in the news."
                aria-label="Message"
                className="min-h-[56px] max-h-[200px] w-full resize-none bg-transparent border-0 focus-visible:ring-0 focus-visible:ring-offset-0 px-4 py-3.5 text-base placeholder:text-muted-foreground"
                disabled={isStreaming}
            />
            <div className="flex items-center justify-end gap-1 px-3 pb-2.5 pt-0">
                {isStreaming ? (
                    <Button
                        size="icon"
                        variant="destructive"
                        className="h-8 w-8 rounded-full shrink-0"
                        aria-label="Stop generating"
                        onClick={onStop}
                    >
                        <Square className="h-3.5 w-3.5" />
                    </Button>
                ) : (
                    <Button
                        size="icon"
                        className="h-8 w-8 rounded-full shrink-0"
                        aria-label="Send"
                        disabled={!value.trim()}
                        onClick={onSend}
                    >
                        <ArrowUp className="h-4 w-4" />
                    </Button>
                )}
            </div>
        </div>
    )
})
