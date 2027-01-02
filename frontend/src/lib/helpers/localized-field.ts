import type { Locale } from "@/lib/i18n";

/** Lấy `<field>_vi` hoặc `<field>_en` theo ngôn ngữ đang chọn, vd `localizedField(stage, "title", locale)`. */
export function localizedField<Field extends string>(
  record: Record<`${Field}_${Locale}`, string>,
  field: Field,
  locale: Locale,
): string {
  return record[`${field}_${locale}`];
}
