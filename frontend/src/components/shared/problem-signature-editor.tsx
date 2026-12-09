"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { previewSignature } from "@/lib/api/endpoints/problems";
import { getErrorMessage } from "@/lib/helpers/error-message";
import { findLanguageOption } from "@/lib/helpers/languages";
import { useDebouncedValue } from "@/lib/hooks/use-debounced-value";
import { problemKeys } from "@/lib/hooks/use-problems";
import { SIGNATURE_BASE_TYPES, type ProblemSignature } from "@/lib/types/problem";
import { cn } from "@/lib/utils";
import { useLocale } from "@/lib/i18n";

/** Kiểu tham số: kiểu cơ bản, mảng 1D, mảng 2D. */
export const SIGNATURE_PARAM_TYPES = SIGNATURE_BASE_TYPES.flatMap((base) => [base, `${base}[]`, `${base}[][]`]);
const RETURN_TYPES = [...SIGNATURE_PARAM_TYPES, "void"];
const SELECT = "h-9 w-full rounded-lg border bg-background px-2 font-mono text-sm disabled:opacity-60";

/** Chữ ký mặc định khi soạn đề mới. */
export function defaultSignature(): ProblemSignature {
  return {
    function_name: "solve",
    params: [{ name: "nums", type: "int[]" }],
    return_type: "int",
  };
}

export function sameSignature(a: ProblemSignature | null | undefined, b: ProblemSignature | null | undefined) {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null);
}

/** Bỏ khoảng trắng thừa trước khi gửi; backend vẫn kiểm tra đầy đủ. */
export function normalizeSignature(signature: ProblemSignature): ProblemSignature {
  return {
    function_name: signature.function_name.trim(),
    params: signature.params.map((param) => ({ name: param.name.trim(), type: param.type })),
    return_type: signature.return_type,
  };
}

function isComplete(signature: ProblemSignature) {
  return Boolean(signature.function_name.trim()) && signature.params.every((param) => param.name.trim());
}

/** Starter code backend sinh từ chữ ký, chỉ đọc. */
export function StarterCodePreview({
  supportedLanguages,
  starterCodes,
  className,
}: {
  supportedLanguages: string[];
  starterCodes: Record<string, string>;
  className?: string;
}) {
  const { t } = useLocale();
  const [picked, setPicked] = useState<string | null>(null);
  const language = picked && supportedLanguages.includes(picked) ? picked : supportedLanguages[0];
  if (!language) return null;
  return (
    <div className={cn("space-y-2", className)}>
      <div className="flex flex-wrap gap-1" role="tablist" aria-label={t("problemSignatureEditor.starterLangAria")}>
        {supportedLanguages.map((item) => (
          <Button
            key={item}
            type="button"
            role="tab"
            size="xs"
            variant={item === language ? "default" : "outline"}
            aria-selected={item === language}
            onClick={() => setPicked(item)}
          >
            {findLanguageOption(item)?.label ?? item}
          </Button>
        ))}
      </div>
      <pre
        aria-label={t("problemSignatureEditor.starterAria", { language })}
        className="max-h-80 overflow-auto rounded-lg bg-slate-950 p-4 font-mono text-xs leading-6 text-slate-100"
      >
        {starterCodes[language] ?? ""}
      </pre>
    </div>
  );
}

/**
 * Soạn chữ ký hàm chung cho mọi ngôn ngữ (giống LeetCode): tên hàm, tham số, kiểu trả về.
 * Starter code và danh sách ngôn ngữ hỗ trợ do backend sinh, hiển thị ngay bên dưới.
 */
export function ProblemSignatureEditor({
  value,
  onChange,
  disabled = false,
  note,
}: {
  value: ProblemSignature;
  onChange: (value: ProblemSignature) => void;
  disabled?: boolean;
  /** Ghi chú dưới tiêu đề, vd lý do bị khoá. */
  note?: string;
}) {
  const { t } = useLocale();
  const debounced = useDebouncedValue(normalizeSignature(value), 400);
  const preview = useQuery({
    queryKey: [...problemKeys.all, "signature-preview", debounced] as const,
    queryFn: () => previewSignature(debounced),
    enabled: isComplete(debounced),
    retry: false,
    staleTime: Infinity,
  });

  function setParam(index: number, field: "name" | "type", next: string) {
    onChange({
      ...value,
      params: value.params.map((param, i) => (i === index ? { ...param, [field]: next } : param)),
    });
  }

  return (
    <section className="space-y-4 rounded-xl border p-4">
      <div>
        <h2 className="font-semibold">{t("teacher.teacherBankProblemDetail.signature")}</h2>
        <p className="text-xs text-muted-foreground">
          {note ??
            t("problemSignatureEditor.help")}
        </p>
      </div>
      <fieldset disabled={disabled} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-xs font-medium">
            {t("problemSignatureEditor.functionName")}
            <Input
              value={value.function_name}
              onChange={(event) => onChange({ ...value, function_name: event.target.value })}
              placeholder="twoSum"
              maxLength={100}
              className="font-mono"
            />
          </label>
          <label className="space-y-1 text-xs font-medium">
            {t("problemSignatureEditor.returnType")}
            <select
              aria-label={t("problemSignatureEditor.returnType")}
              value={value.return_type}
              onChange={(event) => onChange({ ...value, return_type: event.target.value })}
              className={SELECT}
            >
              {RETURN_TYPES.map((type) => (
                <option key={type} value={type}>{type}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium">{t("problemSignatureEditor.params")}{value.params.length})</span>
            <Button
              type="button"
              variant="outline"
              size="xs"
              disabled={disabled || value.params.length >= 10}
              onClick={() =>
                onChange({ ...value, params: [...value.params, { name: `arg${value.params.length + 1}`, type: "int" }] })
              }
            >
              <Plus className="size-3.5" />
              {t("problemSignatureEditor.addParam")}
            </Button>
          </div>
          {value.params.length === 0 && (
            <p className="text-xs text-muted-foreground">{t("problemSignatureEditor.noParams")}</p>
          )}
          {value.params.map((param, index) => (
            <div key={index} className="grid grid-cols-[1fr_1fr_auto] items-center gap-2">
              <Input
                aria-label={t("problemSignatureEditor.paramName", { p0: index + 1 })}
                value={param.name}
                onChange={(event) => setParam(index, "name", event.target.value)}
                className="h-9 font-mono"
                maxLength={100}
              />
              <select
                aria-label={t("problemSignatureEditor.paramType", { p0: index + 1 })}
                value={param.type}
                onChange={(event) => setParam(index, "type", event.target.value)}
                className={SELECT}
              >
                {SIGNATURE_PARAM_TYPES.map((type) => (
                  <option key={type} value={type}>{type}</option>
                ))}
              </select>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={t("problemSignatureEditor.removeParam", { p0: index + 1 })}
                onClick={() => onChange({ ...value, params: value.params.filter((_, i) => i !== index) })}
              >
                <Trash2 className="size-4" />
              </Button>
            </div>
          ))}
        </div>
      </fieldset>
      <div className="space-y-2 border-t pt-3">
        <h3 className="text-sm font-semibold">{t("problemSignatureEditor.preview")}</h3>
        {!isComplete(debounced) ? (
          <p className="text-xs text-muted-foreground">{t("problemSignatureEditor.previewHint")}</p>
        ) : preview.isError ? (
          <p role="alert" className="rounded-lg bg-red-50 p-2 text-xs text-red-700">
            {getErrorMessage(preview.error)}
          </p>
        ) : preview.data ? (
          <>
            <p className="text-xs text-muted-foreground">
              {t("problemSignatureEditor.supported")}{" "}
              {preview.data.supported_languages.map((item) => findLanguageOption(item)?.label ?? item).join(", ")}
            </p>
            <StarterCodePreview
              supportedLanguages={preview.data.supported_languages}
              starterCodes={preview.data.starter_codes}
            />
          </>
        ) : (
          <p className="text-xs text-muted-foreground">{t("problemSignatureEditor.generating")}</p>
        )}
      </div>
    </section>
  );
}
