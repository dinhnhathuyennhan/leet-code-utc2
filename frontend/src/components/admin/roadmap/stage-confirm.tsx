"use client";

import { useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { useLocale } from "@/lib/i18n";
import { AdminDialog } from "../admin-ui";

/** Như `AdminConfirm`, thêm tên chặng vào nhãn nút vì danh sách có nhiều nút giống nhau. */
export function StageConfirm({ label, stageTitle, title, description, onConfirm }: {
  label: string;
  stageTitle: string;
  title: string;
  description: string;
  onConfirm: () => Promise<unknown>;
}) {
  const { t } = useLocale();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  async function confirm() {
    if (busy) return;
    setBusy(true);
    try {
      await onConfirm();
      setOpen(false);
    } catch (error) {
      toast.error(getErrorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Button type="button" variant="outline" size="sm" aria-label={`${label}: ${stageTitle}`} onClick={() => setOpen(true)}>{label}</Button>
      <AdminDialog title={title} description={description} open={open} onClose={() => setOpen(false)} busy={busy}>
        <div className="flex justify-end gap-2 pt-3">
          <Button variant="outline" disabled={busy} onClick={() => setOpen(false)}>{t("action.cancel")}</Button>
          <Button variant="destructive" disabled={busy} onClick={() => void confirm()}>
            {busy && <Loader2 className="size-4 animate-spin" />}{t("teacher.testcaseManager.confirm")}
          </Button>
        </div>
      </AdminDialog>
    </>
  );
}
