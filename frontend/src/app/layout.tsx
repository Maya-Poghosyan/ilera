import type { Metadata } from "next";
import { Geist_Mono } from "next/font/google";
import localFont from "next/font/local";
import "./globals.css";
import { AuthProvider } from "@/features/accounts/auth-context";

const saans = localFont({
  variable: "--font-saans",
  display: "swap",
  src: [
    { path: "./fonts/Saans-TRIAL-Light.woff2", weight: "300", style: "normal" },
    { path: "./fonts/Saans-TRIAL-LightItalic.woff2", weight: "300", style: "italic" },
    { path: "./fonts/Saans-TRIAL-Regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/Saans-TRIAL-RegularItalic.woff2", weight: "400", style: "italic" },
    { path: "./fonts/Saans-TRIAL-Medium.woff2", weight: "500", style: "normal" },
    { path: "./fonts/Saans-TRIAL-MediumItalic.woff2", weight: "500", style: "italic" },
    { path: "./fonts/Saans-TRIAL-SemiBold.woff2", weight: "600", style: "normal" },
    { path: "./fonts/Saans-TRIAL-SemiBoldItalic.woff2", weight: "600", style: "italic" },
    { path: "./fonts/Saans-TRIAL-Bold.woff2", weight: "700", style: "normal" },
    { path: "./fonts/Saans-TRIAL-BoldItalic.woff2", weight: "700", style: "italic" },
  ],
});

const financierDisplay = localFont({
  variable: "--font-financier-display",
  display: "swap",
  src: [
    { path: "./fonts/test-financier-display-light.woff2", weight: "300", style: "normal" },
    { path: "./fonts/test-financier-display-light-italic.woff2", weight: "300", style: "italic" },
    { path: "./fonts/test-financier-display-regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/test-financier-display-regular-italic.woff2", weight: "400", style: "italic" },
    { path: "./fonts/test-financier-display-medium.woff2", weight: "500", style: "normal" },
    { path: "./fonts/test-financier-display-medium-italic.woff2", weight: "500", style: "italic" },
    { path: "./fonts/test-financier-display-semibold.woff2", weight: "600", style: "normal" },
    { path: "./fonts/test-financier-display-semibold-italic.woff2", weight: "600", style: "italic" },
    { path: "./fonts/test-financier-display-bold.woff2", weight: "700", style: "normal" },
    { path: "./fonts/test-financier-display-bold-italic.woff2", weight: "700", style: "italic" },
  ],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Ilera — Agentic assistance for caregivers",
  description: "Find, optimize, and apply for caregiver benefits with an agentic assistant.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${saans.variable} ${financierDisplay.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
