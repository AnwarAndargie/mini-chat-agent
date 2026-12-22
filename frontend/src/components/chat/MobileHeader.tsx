import { useState } from "react"
import { Menu, SquarePen } from "lucide-react"
import { Brand } from "@/components/brand/Brand"
import { ChatSidebar } from "@/components/chat/ChatSidebar"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { useChat } from "@/state/chat-context"

/** Phones have no room for the sidebar: this bar opens it as a drawer. */
export function MobileHeader() {
    const { startNewChat } = useChat()
    const [open, setOpen] = useState(false)

    return (
        <header className="flex shrink-0 items-center justify-between border-b px-2 py-1.5 md:hidden">
            <Sheet open={open} onOpenChange={setOpen}>
                <SheetTrigger asChild>
                    <Button variant="ghost" size="icon-lg" aria-label="Open menu">
                        <Menu className="size-5" />
                    </Button>
                </SheetTrigger>
                <SheetContent side="left" showCloseButton={false} className="w-72 bg-canvas">
                    <SheetTitle className="sr-only">Menu</SheetTitle>
                    <SheetDescription className="sr-only">Conversations and account</SheetDescription>
                    <ChatSidebar onNavigate={() => setOpen(false)} />
                </SheetContent>
            </Sheet>
            <Brand />
            <Button variant="ghost" size="icon-lg" aria-label="New chat" onClick={startNewChat}>
                <SquarePen className="size-5" />
            </Button>
        </header>
    )
}
