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
          className="mt-3 font-display text-[28px]/[32px] font-bold tracking-[-0.8px] sm:text-[36px]/[40px] sm:tracking-[-1.1px]"
          id={titleId}
        >
          {title}
        </h1>
        <p className="mt-3 text-[16px]/[24px] text-grey">{description}</p>
      </div>
      {children}
    </div>
  );
}
