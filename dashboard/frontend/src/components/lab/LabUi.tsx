// The research pages on the kit: their own prop names over the kit's Panel and Field,
// and its controls. The views are kit Tabs in the page header.
import type { ReactNode } from "react";
import { Check, Loader2, RefreshCw } from "lucide-react";
import {
  Button,
  Field as KitField,
  InlineAlert,
  Panel as KitPanel,
  buttonClass as kitButton,
} from "@/components/ui";
import { t } from '@/lib/i18n';

export { Input, Select, Textarea } from "@/components/ui";

export const buttonClass = kitButton({ variant: "secondary" });
export const primaryClass = kitButton({ variant: "primary" });

export function Panel({
  title,
  detail,
  children,
  action,
  className,
}: {
  title?: ReactNode;
  detail?: ReactNode;
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <KitPanel
      title={title}
      description={detail}
      actions={action}
      className={className}
    >
      {children}
    </KitPanel>
  );
}

export function Field({
  label,
  help,
  children,
}: {
  label: string;
  help?: string;
  children: ReactNode;
}) {
  return (
    <KitField label={label} hint={help}>
      {children}
    </KitField>
  );
}

export function Failure({
  message,
  retry,
}: {
  message: string;
  retry?: () => void;
}) {
  return (
    <InlineAlert
      tone="warn"
      action={
        retry && (
          <Button size="sm" icon={RefreshCw} onClick={retry}>
            {t('重试')}
          </Button>
        )
      }
    >
      <span className="break-words">{message}</span>
    </InlineAlert>
  );
}

export function Loading({ text = t('正在读取…') }: { text?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 text-body text-fg-3">
      <Loader2
        className="animate-spin motion-reduce:animate-none"
        size={16}
        aria-hidden
      />
      {text}
    </p>
  );
}

export function Status({ value }: { value: string }) {
  const labels: Record<string, string> = {
    queued: t('排队中'),
    running: t('研究中'),
    completed: t('已完成'),
    failed: t('失败'),
    cancelled: t('已取消'),
    cancelling: t('取消中'),
  };
  // A run's state is not a gain or a loss: neutral (the done mark tells completed apart), accent while it
  // runs, amber when it failed. Red and green mean up and down in this app.
  const tone =
    value === "completed"
      ? "border-line-input/60 text-fg bg-fg/[.06]"
      : value === "failed"
        ? "border-warn/40 text-warn bg-warn/10"
        : value === "running"
          ? "border-accent/40 text-accent bg-accent/10"
          : "border-line text-fg-3 bg-surface-2";
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-caption ${tone}`}
    >
      {value === "running" && <Loader2 className="animate-spin" size={12} />}
      {value === "completed" && <Check aria-hidden size={12} />}
      {labels[value] || value}
    </span>
  );
}
export const dateTime = (value: string) =>
  new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
