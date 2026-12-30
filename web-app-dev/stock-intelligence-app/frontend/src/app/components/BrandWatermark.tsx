interface BrandWatermarkProps {
    /** Leave room for the fixed sidebar on desktop (main app pages). */
    withSidebar?: boolean;
    /** Very faint by default; the sign-in page uses a little more. */
    opacity?: number;
}

/**
 * A large, very faint TC logo fixed behind the page content.
 * Cards and charts have solid backgrounds, so it only shows in the
 * gaps between them and never sits on top of numbers or text.
 */
export default function BrandWatermark({ withSidebar = false, opacity = 0.045 }: BrandWatermarkProps) {
    return (
        <div
            aria-hidden="true"
            className={`pointer-events-none fixed inset-y-0 right-0 -z-10 flex select-none items-center justify-center overflow-hidden ${
                withSidebar ? "left-0 md:left-60" : "left-0"
            }`}
        >
            <img
                src="/brand/tc-logo-640.png"
                alt=""
                width={640}
                height={443}
                decoding="async"
                draggable={false}
                style={{ opacity }}
                className="w-[85vw] max-w-[760px] md:w-[60vw]"
            />
        </div>
    );
}
