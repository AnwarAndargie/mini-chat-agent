import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import { AuthForm, type AuthMode } from "@/components/auth/AuthForm"
import { Brand, PRODUCT_TAGLINE } from "@/components/brand/Brand"
import { TrendHalftone } from "@/components/brand/TrendHalftone"
import { FullScreenLoader } from "@/components/FullScreenLoader"
import { useAuth } from "@/state/auth-context"

const COPY = {
    signin: { title: "Sign in", prompt: "New to Stringer?", switchTo: "Create an account" },
    signup: { title: "Create your account", prompt: "Already have an account?", switchTo: "Sign in" },
} as const

export default function AuthPage() {
    const { isAuthenticated, isLoading, clearError, clearSuccessMessage } = useAuth()
    const navigate = useNavigate()
    const [mode, setMode] = useState<AuthMode>("signin")

    // Also covers visitors who are already signed in.
    useEffect(() => {
        if (!isLoading && isAuthenticated) navigate("/chat", { replace: true })
    }, [isLoading, isAuthenticated, navigate])

    if (isLoading || isAuthenticated) return <FullScreenLoader />

    const switchMode = () => {
        clearError()
        clearSuccessMessage()
        setMode(mode === "signin" ? "signup" : "signin")
    }

    const copy = COPY[mode]
    return (
        <div className="grid min-h-dvh bg-background lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
            <main className="flex flex-col px-6 py-6 sm:px-10">
                <Brand />
                <div className="mx-auto flex w-full max-w-[22rem] flex-1 flex-col justify-center py-12">
                    <h1 className="mb-7 text-[2rem] leading-tight font-bold tracking-[-0.03em]">{copy.title}</h1>
                    <AuthForm key={mode} mode={mode} />
                    <p className="mt-6 text-sm text-muted-foreground">
                        {copy.prompt}{" "}
                        <button
                            type="button"
                            onClick={switchMode}
                            className="font-semibold text-foreground underline decoration-input underline-offset-4 hover:decoration-foreground"
                        >
                            {copy.switchTo}
                        </button>
                    </p>
                </div>
            </main>
            <aside className="relative m-2 hidden overflow-hidden rounded-2xl bg-highlight text-highlight-foreground lg:block dark:bg-card dark:text-foreground">
                <TrendHalftone className="absolute inset-x-0 bottom-0 h-[72%] w-full dark:text-highlight" />
                <p className="relative max-w-[13ch] p-12 text-[clamp(2.75rem,5vw,4.75rem)] leading-[0.98] font-extrabold tracking-[-0.04em]">
                    {PRODUCT_TAGLINE}
                </p>
            </aside>
        </div>
    )
}
