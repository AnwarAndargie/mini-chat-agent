import { Navigate } from "react-router-dom";
import { FullScreenLoader } from "@/components/FullScreenLoader";
import { useAuth } from "@/state/auth-context";

/** Redirects / to /chat when authenticated, otherwise to /auth. */
export function IndexRedirect() {
    const { isAuthenticated, isLoading } = useAuth();
    if (isLoading) return <FullScreenLoader />;
    return <Navigate to={isAuthenticated ? "/chat" : "/auth"} replace />;
}
