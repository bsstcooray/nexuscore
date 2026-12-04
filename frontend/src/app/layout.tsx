import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import Script from "next/script";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "NexusCore — Enterprise Database-Centric Management Platform",
  description:
    "Unified Project, Client, Employee, Bug & Cryptographic Audit Management System for HelaNexus Software Solutions",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased dark bg-[#060913]`}
    >
      <body className="min-h-full bg-transparent text-slate-100 selection:bg-sky-500/30 selection:text-sky-200">
        {children}
        <Script src="/particles.min.js" strategy="afterInteractive" />
      </body>
    </html>
  );
}
