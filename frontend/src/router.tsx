import { createBrowserRouter } from "react-router-dom";
import App from "@/App";
import { IndexRedirect } from "@/components/auth/IndexRedirect";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import AuthPage from "@/pages/AuthPage";
import ChatPage from "@/pages/ChatPage";
import NotFoundPage from "@/pages/NotFoundPage";

/**
 * Application router.
 * /chat is protected; unauthenticated users are redirected to /auth.
 */
const router = createBrowserRouter([
    {
        path: "/",
        element: <App />,
        errorElement: <NotFoundPage />,
        children: [
            {
                index: true,
                element: <IndexRedirect />,
            },
            {
                path: "auth",
                element: <AuthPage />,
            },
            {
                path: "chat",
                element: (
                    <ProtectedRoute>
                        <ChatPage />
                    </ProtectedRoute>
                ),
                children: [
                    {
                        path: ":conversationId",
                        element: null, // ChatPage handles the param
                    },
                ],
            },
            {
                path: "*",
                element: <NotFoundPage />,
            },
        ],
    },
]);

export default router;
