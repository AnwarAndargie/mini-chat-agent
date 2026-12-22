import { Navigate, useLocation } from "react-router-dom"
import { FullScreenLoader } from "@/components/FullScreenLoader"
import { useAuth } from "@/state/auth-context"

interface ProtectedRouteProps {
  children: React.ReactNode
}

/**
 * Renders children when the user is authenticated; otherwise redirects to /auth.
 * Shows a loader while auth state is initializing.
 */
export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { isAuthenticated, isLoading } = useAuth()
  const location = useLocation()

  if (isLoading) return <FullScreenLoader />

  if (!isAuthenticated) {
    return <Navigate to="/auth" state={{ from: location }} replace />
  }

  return <>{children}</>
}
