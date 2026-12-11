import type { ReactNode } from 'react';
import { GridLines } from './GridLines';
import { TopNav } from './TopNav';

export function PageShell({
  title,
  tag,
  subtitle,
  rightSlot,
  children,
}: {
  title: string;
  tag: string;
  subtitle?: string;
  rightSlot?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="relative min-h-screen bg-black text-white overflow-x-hidden">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 focus:z-50 focus:bg-[#AFDDFF] focus:text-black focus:px-4 focus:py-2 focus:text-[13px] focus:font-manrope"
      >
        Skip to main content
      </a>
      <GridLines />
      <TopNav absolute={false} />

      <main id="main-content" className="relative z-10 px-5 md:px-[35px] pb-16 pt-4">
        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-white/15 pb-6 mb-8">
          <div>
            <span className="font-manrope text-[#AFDDFF] text-[13px] leading-[15.6px] block mb-2">
              {tag}
            </span>
            <h1 className="font-graphik text-white font-normal text-[32px] md:text-[48px] leading-[1.05]">
              {title}
            </h1>
            {subtitle && (
              <p className="font-manrope text-white/60 text-[13px] leading-[18px] mt-2 max-w-[680px]">
                {subtitle}
              </p>
            )}
          </div>
          {rightSlot && <div className="flex flex-wrap items-center gap-3">{rightSlot}</div>}
        </div>

        {children}
      </main>

      <footer className="relative z-10 border-t border-white/15 px-5 md:px-[35px] py-4 font-manrope text-[11px] text-white/55 flex flex-wrap items-center justify-between gap-2">
        <span>
          This is a decision-support prototype, not a real emergency service. All AI rankings and resource plans require human operator verification and never auto-dispatch.
        </span>
        <span className="text-[#AFDDFF]/80">CRISISSENSE // IN</span>
      </footer>
    </div>
  );
}
