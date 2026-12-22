import { useCallback, useEffect, useSyncExternalStore } from "react"

export type ThemePreference = "light" | "dark" | "system"

/** Also read by the inline script in index.html, which sets the theme before first paint. */
const STORAGE_KEY = "stringer-theme"
const CHANGE_EVENT = "stringer-theme-change"

function readPreference(): ThemePreference {
    const stored = localStorage.getItem(STORAGE_KEY)
    return stored === "light" || stored === "dark" ? stored : "system"
}

function subscribe(onChange: () => void): () => void {
    window.addEventListener(CHANGE_EVENT, onChange)
    window.addEventListener("storage", onChange)
    return () => {
        window.removeEventListener(CHANGE_EVENT, onChange)
        window.removeEventListener("storage", onChange)
    }
}

/** The viewer's theme preference, kept in localStorage and applied as `.dark` on <html>. */
export function useTheme() {
    const preference = useSyncExternalStore(subscribe, readPreference)

    useEffect(() => {
        const systemDark = window.matchMedia("(prefers-color-scheme: dark)")
        const apply = () => {
            const dark = preference === "dark" || (preference === "system" && systemDark.matches)
            document.documentElement.classList.toggle("dark", dark)
        }
        apply()
        systemDark.addEventListener("change", apply)
        return () => systemDark.removeEventListener("change", apply)
    }, [preference])

    const setPreference = useCallback((next: ThemePreference) => {
        if (next === "system") localStorage.removeItem(STORAGE_KEY)
        else localStorage.setItem(STORAGE_KEY, next)
        window.dispatchEvent(new Event(CHANGE_EVENT))
    }, [])

    return { preference, setPreference }
}
