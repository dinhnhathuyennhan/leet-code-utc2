"use client";

import { ArrowDown, ArrowUp } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useLocale } from "@/lib/i18n";

export type MoveDirection = "up" | "down";

/** Id của nút, để trả focus về đúng nút sau khi dòng đổi chỗ. */
export const moveButtonId = (idPrefix: string, direction: MoveDirection) => `${idPrefix}-${direction}`;

/**
 * Cặp nút lên/xuống. Nút bị khoá vẫn nhận focus (`aria-disabled`), nhờ vậy người dùng bàn phím
 * không bị mất vị trí khi đang gửi hoặc khi dòng đã tới đầu/cuối danh sách.
 */
export function MoveButtons({ idPrefix, title, first, last, busy = false, onMove }: {
  idPrefix: string;
  title: string;
  first: boolean;
  last: boolean;
  busy?: boolean;
  onMove: (direction: MoveDirection) => void;
}) {
  const { t } = useLocale();
  const button = (direction: MoveDirection, blocked: boolean) => (
    <Button
      id={moveButtonId(idPrefix, direction)}
      type="button"
      variant="outline"
      size="icon"
      focusableWhenDisabled
      disabled={busy || blocked}
      className="aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
      aria-label={t(direction === "up" ? "adminRoadmap.moveUp" : "adminRoadmap.moveDown", { title })}
      onClick={() => onMove(direction)}
    >
      {direction === "up" ? <ArrowUp className="size-4" /> : <ArrowDown className="size-4" />}
    </Button>
  );
  return <div className="flex shrink-0 gap-1">{button("up", first)}{button("down", last)}</div>;
}

/** Đổi chỗ phần tử `index` với phần tử liền kề; trả về mảng mới. */
export function moveItem<T>(list: readonly T[], index: number, direction: MoveDirection): T[] {
  const target = index + (direction === "up" ? -1 : 1);
  const next = [...list];
  if (target < 0 || target >= list.length) return next;
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}
