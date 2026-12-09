import type { SVGProps } from 'react'

/* Small stroke icon set, drawn on a 24px grid so every icon shares weight and optical size. */
type IconProps = SVGProps<SVGSVGElement> & { size?: number }

function Svg({ size = 20, children, ...rest }: IconProps) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}
              strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" {...rest}>{children}</svg>
}

export const Icon = {
  Person: (p: IconProps) => <Svg {...p}><circle cx="12" cy="8" r="3.5" /><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5" /></Svg>,
  Calendar: (p: IconProps) => <Svg {...p}><rect x="3.5" y="5" width="17" height="15" rx="2.5" /><path d="M3.5 10h17M8 3v4M16 3v4" /></Svg>,
  Question: (p: IconProps) => <Svg {...p}><circle cx="12" cy="12" r="8.5" /><path d="M9.6 9.4a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.7M12 17h.01" /></Svg>,
  Mic: (p: IconProps) => <Svg {...p}><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" /></Svg>,
  MicOff: (p: IconProps) => <Svg {...p}><path d="M15 9.5V6a3 3 0 0 0-5.6-1.5M9 9v2a3 3 0 0 0 4.6 2.5M18.5 11a6.5 6.5 0 0 1-1 3.4M5.5 11a6.5 6.5 0 0 0 10.2 5.4M12 17.5V21M3.5 3.5l17 17" /></Svg>,
  Keyboard: (p: IconProps) => <Svg {...p}><rect x="2.5" y="6" width="19" height="12" rx="2.5" /><path d="M6.5 10h.01M10 10h.01M14 10h.01M17.5 10h.01M8 14h8" /></Svg>,
  PhoneOff: (p: IconProps) => <Svg {...p}><path d="M3.6 14.2c4.7-4.3 12.1-4.3 16.8 0l-1.9 2.5-3.6-1.2-.5-2.3a10 10 0 0 0-4.8 0l-.5 2.3-3.6 1.2z" /></Svg>,
  Phone: (p: IconProps) => <Svg {...p}><path d="M5 4h3.5l1.6 4-2.2 1.4a11 11 0 0 0 6.7 6.7l1.4-2.2 4 1.6V19a1.5 1.5 0 0 1-1.6 1.5C10.4 20 4 13.6 3.5 5.6A1.5 1.5 0 0 1 5 4z" /></Svg>,
  Check: (p: IconProps) => <Svg {...p}><path d="m5 12.5 4.2 4L19 7" /></Svg>,
  Alert: (p: IconProps) => <Svg {...p}><path d="M12 3.5 2.8 19.5h18.4z" /><path d="M12 10v4M12 17h.01" /></Svg>,
  Clock: (p: IconProps) => <Svg {...p}><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5V12l3 2" /></Svg>,
  Send: (p: IconProps) => <Svg {...p}><path d="M4 12 20 4l-5 16-3.4-6.6z" /><path d="m11.6 13.4 3-3" /></Svg>,
  Text: (p: IconProps) => <Svg {...p}><path d="M4 18 8.5 6l4.5 12M5.6 14h5.8M15 18l2.8-7.5 2.7 7.5M15.8 16h3.9" /></Svg>,
  Headset: (p: IconProps) => <Svg {...p}><path d="M4.5 14v-2a7.5 7.5 0 0 1 15 0v2" /><rect x="3.5" y="13" width="4" height="6" rx="1.5" /><rect x="16.5" y="13" width="4" height="6" rx="1.5" /><path d="M18.5 19c0 1.2-1.5 2-4 2h-1.5" /></Svg>,
  Ear: (p: IconProps) => <Svg {...p}><path d="M7 9a5 5 0 0 1 10 0c0 3-3 3.6-3 6.5a3 3 0 0 1-5.6 1.5" /><path d="M10 9.5a2 2 0 0 1 4 0M3.5 3.5l17 17" /></Svg>,
  Shield: (p: IconProps) => <Svg {...p}><path d="M12 3 4.5 6v5.5c0 4.5 3.2 8 7.5 9.5 4.3-1.5 7.5-5 7.5-9.5V6z" /><path d="m9 12 2.2 2.2L15.5 10" /></Svg>,
  Lock: (p: IconProps) => <Svg {...p}><rect x="5" y="10.5" width="14" height="10" rx="2" /><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" /></Svg>,
  Refresh: (p: IconProps) => <Svg {...p}><path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3M19.5 4.5v4h-4" /></Svg>,
  Pause: (p: IconProps) => <Svg {...p}><path d="M9 5.5v13M15 5.5v13" /></Svg>,
}

/* Brand mark: three voice bars inside a rounded square, also used for the favicon. */
export function BrandMark({ size = 34 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
    <rect width="32" height="32" rx="9" fill="#103a3b" />
    <rect x="9.5" y="12" width="3" height="8" rx="1.5" fill="#9fe0c4" />
    <rect x="14.5" y="8" width="3" height="16" rx="1.5" fill="#dcf1ea" />
    <rect x="19.5" y="10.5" width="3" height="11" rx="1.5" fill="#9fe0c4" />
  </svg>
}
