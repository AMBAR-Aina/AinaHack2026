import type { ReactNode } from "react";

export function PageHeader({
  eyebrow,
  title,
  titleId,
  description,
  children,
}: {
  eyebrow: string;
  title: string;
  titleId: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-6">
      <div className="max-w-2xl">
        <p className="eyebrow">{eyebrow}</p>
        <h1
          className="mt-3 font-display text-[40px]/[44px] font-bold tracking-[-1.4px] sm:text-[56px]/[60px] sm:tracking-[-1.8px]"
          id={titleId}
        >
          {title}
        </h1>
        <p className="mt-4 text-[18px]/[28px] text-grey">{description}</p>
      </div>
      {children}
    </div>
  );
}
