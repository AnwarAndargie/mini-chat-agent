import { BrandMark } from "@/components/brand/Brand"

/** Shown while the stored session is being restored. */
export function FullScreenLoader() {
    return (
        <div role="status" aria-label="Loading" className="flex h-dvh items-center justify-center">
            <BrandMark className="size-10 animate-pulse" />
        </div>
    )
}
