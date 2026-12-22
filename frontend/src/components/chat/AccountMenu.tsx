import { useNavigate } from "react-router-dom"
import { ChevronsUpDown, LogOut, Monitor, Moon, Sun } from "lucide-react"
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuLabel,
    DropdownMenuRadioGroup,
    DropdownMenuRadioItem,
    DropdownMenuSeparator,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useTheme, type ThemePreference } from "@/hooks/use-theme"
import { useAuth } from "@/state/auth-context"

const THEMES = [
    { value: "light", label: "Light", icon: Sun },
    { value: "dark", label: "Dark", icon: Moon },
    { value: "system", label: "Match system", icon: Monitor },
] as const

/** Who is signed in, the theme setting and signing out. */
export function AccountMenu() {
    const { user, logout } = useAuth()
    const { preference, setPreference } = useTheme()
    const navigate = useNavigate()
    const email = user?.email ?? ""

    const handleLogout = async () => {
        await logout()
        navigate("/auth", { replace: true })
    }

    return (
        <DropdownMenu>
            <DropdownMenuTrigger asChild>
                <button
                    type="button"
                    aria-label={`Account: ${email}`}
                    className="flex w-full items-center gap-2.5 rounded-lg p-2 text-left text-sm transition-colors hover:bg-foreground/5 data-[state=open]:bg-foreground/5"
                >
                    <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary text-[13px] font-semibold text-primary-foreground uppercase">
                        {email.charAt(0)}
                    </span>
                    <span className="min-w-0 flex-1 truncate">{email}</span>
                    <ChevronsUpDown className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent side="top" align="start" className="w-(--radix-dropdown-menu-trigger-width)">
                <DropdownMenuLabel className="font-normal text-muted-foreground">Theme</DropdownMenuLabel>
                <DropdownMenuRadioGroup
                    value={preference}
                    onValueChange={(value) => setPreference(value as ThemePreference)}
                >
                    {THEMES.map(({ value, label, icon: Icon }) => (
                        <DropdownMenuRadioItem key={value} value={value}>
                            <Icon aria-hidden />
                            {label}
                        </DropdownMenuRadioItem>
                    ))}
                </DropdownMenuRadioGroup>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={handleLogout}>
                    <LogOut aria-hidden />
                    Log out
                </DropdownMenuItem>
            </DropdownMenuContent>
        </DropdownMenu>
    )
}
