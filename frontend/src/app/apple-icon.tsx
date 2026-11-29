import { ImageResponse } from "next/og";

export const size = { width: 180, height: 180 };
export const contentType = "image/png";

// Home-screen icon: the mark on the accent green (iOS rounds the corners itself).
export default function AppleIcon() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", background: "#1f5e4b" }}>
        <svg width="120" height="120" viewBox="0 0 32 32" fill="none">
          <path d="M8.5 18.5a7.5 7.5 0 0 1 15 0" stroke="#fffefb" strokeWidth="2.4" strokeLinecap="round" />
          <path d="M5 18.5h22" stroke="#fffefb" strokeWidth="2.4" strokeLinecap="round" />
          <path d="M10 23.5h12" stroke="#fffefb" strokeWidth="2.4" strokeLinecap="round" opacity="0.6" />
        </svg>
      </div>
    ),
    size,
  );
}
