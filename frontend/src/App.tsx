import { Outlet } from "react-router-dom";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useTheme } from "@/hooks/use-theme";

/** Root of every page: applies the theme and provides tooltips. */
export default function App() {
    useTheme();
    return (
        <TooltipProvider delayDuration={150}>
            <Outlet />
        </TooltipProvider>
    );
}
