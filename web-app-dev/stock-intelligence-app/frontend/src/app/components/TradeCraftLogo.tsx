interface TradeCraftLogoProps {
    size?: "sm" | "md" | "lg";
    className?: string;
}

// The TC shield-with-wings logo is wider than it is tall (13:9),
// so each size sets a height and a matching width.
const SIZE_CLASSES = {
    sm: "h-8 w-12",
    md: "h-10 w-[58px]",
    lg: "h-12 w-[70px] md:h-14 md:w-[81px]",
} as const;

const SIZE_PX = {
    sm: { w: 46, h: 32 },
    md: { w: 58, h: 40 },
    lg: { w: 81, h: 56 },
} as const;

export default function TradeCraftLogo({ size = "md", className = "" }: TradeCraftLogoProps) {
    const px = SIZE_PX[size];

    return (
        <div className={`relative shrink-0 ${className}`}>
            <img
                src="/brand/tc-logo-320.png"
                srcSet="/brand/tc-logo-160.png 160w, /brand/tc-logo-320.png 320w, /brand/tc-logo-640.png 640w"
                sizes={`${px.w}px`}
                width={px.w}
                height={px.h}
                alt="Trade-Craft logo"
                decoding="async"
                className={`${SIZE_CLASSES[size]} object-contain`}
            />
        </div>
    );
}
