import { Navigate } from "react-router-dom";
import { useAuth } from "@/state/auth-context";

/** Redirects / to /chat when authenticated, otherwise to /auth. */
export function IndexRedirect() {
    const { isAuthenticated, isLoading } = useAuth();
    if (isLoading) {
        return (
            <div className="flex h-screen w-full items-center justify-center bg-background">
                <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
            </div>
        );
    }
    return <Navigate to={isAuthenticated ? "/chat" : "/auth"} replace />;
}
