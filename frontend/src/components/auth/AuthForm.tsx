import { useState } from "react"
import { zodResolver } from "@hookform/resolvers/zod"
import { CircleCheck, Eye, EyeOff, Loader2 } from "lucide-react"
import { useForm } from "react-hook-form"
import * as z from "zod"
import { Button } from "@/components/ui/button"
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { useAuth } from "@/state/auth-context"

export type AuthMode = "signin" | "signup"

const MIN_PASSWORD_LENGTH = { signin: 6, signup: 8 } as const

const COPY = {
    signin: { submit: "Sign in", submitting: "Signing in…", passwordHint: "current-password" },
    signup: { submit: "Create account", submitting: "Creating account…", passwordHint: "new-password" },
} as const

const schemaFor = (mode: AuthMode) =>
    z.object({
        email: z.email("Enter a valid email address."),
        password: z
            .string()
            .min(MIN_PASSWORD_LENGTH[mode], `Use at least ${MIN_PASSWORD_LENGTH[mode]} characters.`),
    })

type AuthValues = z.infer<ReturnType<typeof schemaFor>>

/** Email and password form for both signing in and signing up. AuthPage redirects once the user is authenticated. */
export function AuthForm({ mode }: { mode: AuthMode }) {
    const { login, register, error, successMessage, clearError, clearSuccessMessage } = useAuth()
    const [passwordVisible, setPasswordVisible] = useState(false)
    const form = useForm<AuthValues>({
        resolver: zodResolver(schemaFor(mode)),
        defaultValues: { email: "", password: "" },
    })
    const { isSubmitting } = form.formState
    const copy = COPY[mode]

    const onSubmit = async (values: AuthValues) => {
        clearError()
        clearSuccessMessage()
        try {
            await (mode === "signin" ? login(values) : register(values))
        } catch {
            // The auth context keeps the error; it is shown below.
        }
    }

    const VisibilityIcon = passwordVisible ? EyeOff : Eye
    return (
        <Form {...form}>
            <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-5" noValidate>
                <FormField
                    control={form.control}
                    name="email"
                    render={({ field }) => (
                        <FormItem>
                            <FormLabel>Email</FormLabel>
                            <FormControl>
                                <Input type="email" autoComplete="email" placeholder="you@example.com" {...field} />
                            </FormControl>
                            <FormMessage />
                        </FormItem>
                    )}
                />
                <FormField
                    control={form.control}
                    name="password"
                    render={({ field }) => (
                        <FormItem>
                            <FormLabel>Password</FormLabel>
                            <div className="relative">
                                <FormControl>
                                    <Input
                                        type={passwordVisible ? "text" : "password"}
                                        autoComplete={copy.passwordHint}
                                        className="pr-11"
                                        {...field}
                                    />
                                </FormControl>
                                <button
                                    type="button"
                                    onClick={() => setPasswordVisible((visible) => !visible)}
                                    aria-label={passwordVisible ? "Hide password" : "Show password"}
                                    className="absolute inset-y-0 right-0 flex w-11 items-center justify-center text-muted-foreground hover:text-foreground"
                                >
                                    <VisibilityIcon className="size-4" />
                                </button>
                            </div>
                            <FormMessage />
                        </FormItem>
                    )}
                />
                {successMessage && (
                    <p role="status" className="flex items-start gap-2 text-sm">
                        <CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
                        {successMessage}
                    </p>
                )}
                {error && (
                    <p role="alert" className="text-sm text-destructive">
                        {error}
                    </p>
                )}
                <Button type="submit" size="lg" className="h-11 w-full text-[15px]" disabled={isSubmitting}>
                    {isSubmitting && <Loader2 className="animate-spin" aria-hidden />}
                    {isSubmitting ? copy.submitting : copy.submit}
                </Button>
            </form>
        </Form>
    )
}
