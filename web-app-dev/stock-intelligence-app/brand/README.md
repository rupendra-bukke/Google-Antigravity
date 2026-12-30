# Trade-Craft logo files

Master copies of the TC shield logo. The app does not load these files; it uses the smaller copies in `frontend/public`.

| File | What it is |
| --- | --- |
| `logo-option-1-original.png` | Original logo, white background. Source for everything the app uses. |
| `logo-option-2-original.png` | Alternate version with a dark glowing background. Kept for posters or a share image. |
| `tc-logo-transparent.png` | Option 1 with the background removed (1300 x 900). |
| `tc-shield-transparent.png` | Shield only, no wings, square. Used for small icons, where the wings blur. |

## Where the app uses it

| App file | Used for |
| --- | --- |
| `frontend/public/brand/tc-logo-160.png`, `-320.png`, `-640.png` | Logo in the sidebar and on the sign-in page (`TradeCraftLogo.tsx`) |
| `frontend/public/favicon.ico`, `icons/favicon-16.png`, `icons/favicon-32.png` | Browser tab icon |
| `frontend/public/icons/apple-touch-icon.png` | iPhone / iPad home-screen icon |
| `frontend/public/icons/icon-192.png`, `icon-512.png` | Android home-screen and installed-app icon (`manifest.json`) |
| `frontend/public/brand/tc-logo-640.png` | Faint watermark behind every page and the sign-in page (`BrandWatermark.tsx`), and the "Checking session..." screen (`AppShell.tsx`) |

## Changing the logo later

1. Put the new master image in this folder.
2. Make the same file names and sizes as in the table above, with a transparent background for the logo and favicons, and the dark navy `#0f172a` background for the home-screen icons.
3. Commit to `dev`, check the app, then merge to `main`.

Browsers keep old tab icons for a while. Do a hard refresh (Ctrl+Shift+R) to see a new one. A phone home-screen icon changes only after you remove and add the app again.
