import { Link } from "react-router-dom"
import { Brand } from "@/components/brand/Brand"
import { Button } from "@/components/ui/button"

export default function NotFoundPage() {
    return (
        <div className="flex min-h-dvh flex-col bg-background px-6 py-6 sm:px-10">
            <Brand />
            <main className="mx-auto flex w-full max-w-md flex-1 flex-col items-start justify-center">
                <h1 className="text-5xl font-extrabold tracking-[-0.04em]">Page not found</h1>
                <p className="mt-4 mb-7 text-lg text-muted-foreground">
                    The address may be mistyped, or the page may have moved.
                </p>
                <Button asChild size="lg">
                    <Link to="/">Back to Stringer</Link>
                </Button>
            </main>
        </div>
    )
}
