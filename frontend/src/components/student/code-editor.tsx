"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Check, Copy, RotateCcw, TriangleAlert } from "lucide-react";

import { CodeInput } from "@/components/shared/code-input";
import { Button } from "@/components/ui/button";
import { LANGUAGE_OPTIONS, type LanguageOption } from "@/lib/helpers/languages";
import { useLocale } from "@/lib/i18n";

interface CodeEditorProps {
  value: string;
  onChange: (value: string) => void;
  /** Mã khởi tạo theo từng ngôn ngữ, backend sinh từ chữ ký hàm của đề. */
  starterCodes?: Record<string, string>;
  language: string;
  onLanguageChange: (language: string) => void;
  /** Khóa tắt nút "Nộp bài" khi đang chấm. */
  disabled?: boolean;
  /** Ngôn ngữ chữ ký của đề biểu diễn được (vd kiểu `any` chỉ Python/JavaScript). */
  supportedLanguages?: readonly string[];
  /** Chặn dán/kéo thả/chuột phải vào ô code (bài kiểm tra). */
  blockPaste?: boolean;
  /** Ẩn nút copy (bài kiểm tra). */
  hideCopy?: boolean;
}

/**
 * Ô soạn code cho sinh viên: chọn ngôn ngữ (combobox), soạn code có tô màu cú pháp,
 * copy và khôi phục mẫu. Khung cao theo khung cha (trang bài tập đặt chiều cao cố định).
 *
 * Khi đổi ngôn ngữ, code của ngôn ngữ cũ KHÔNG dùng lại được cho ngôn ngữ mới:
 * mã mẫu của ngôn ngữ mới luôn được nạp lại, và nếu người dùng đã tự sửa code
 * thì hiện cảnh báo để họ biết code cũ đã bị thay (tránh nộp nhầm ngôn ngữ và
 * nhận compile_error).
 */
export function CodeEditor({
  value,
  onChange,
  starterCodes,
  language,
  onLanguageChange,
  disabled = false,
  supportedLanguages,
  blockPaste = false,
  hideCopy = false,
}: CodeEditorProps) {
  const [copied, setCopied] = useState(false);
  /** Người dùng đã tự sửa code — dùng để cảnh báo khi đổi ngôn ngữ. */
  const [touched, setTouched] = useState(false);
  /** Ngôn ngữ vừa đổi để hiện cảnh báo "code đã được thay". */
  const [switchedTo, setSwitchedTo] = useState<string | null>(null);
  const { t } = useLocale();

  const options: LanguageOption[] = useMemo(
    () =>
      supportedLanguages
        ? LANGUAGE_OPTIONS.filter((option) => supportedLanguages.includes(option.value))
        : LANGUAGE_OPTIONS,
    [supportedLanguages],
  );

  useEffect(() => {
    if (options.length && !options.some((option) => option.value === language)) {
      onLanguageChange(options[0].value);
    }
  }, [language, onLanguageChange, options]);

  function starterForCurrentLanguage() {
    return starterCodes?.[language] ?? "";
  }

  // Nạp mã mẫu của ngôn ngữ đang chọn khi người dùng chưa tự sửa code.
  useEffect(() => {
    if (touched) return;
    const starter = starterForCurrentLanguage();
    onChange(starter);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language]);

  async function copyCode() {
    try {
      await navigator.clipboard?.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard bị chặn (không có quyền) — bỏ qua, không chặn luồng chính.
    }
  }

  function resetCode() {
    setTouched(false);
    onChange(starterForCurrentLanguage());
  }

  /**
   * Đổi ngôn ngữ: luôn nạp lại mã mẫu của ngôn ngữ mới vì code của ngôn ngữ
   * cũ không hợp lệ với ngôn ngữ mới (nộp lên sẽ báo lỗi biên dịch).
   */
  const previousLanguage = useRef(language);
  function selectLanguage(next: string) {
    if (next === language) return;
    const hadOwnCode = touched;
    previousLanguage.current = language;
    onLanguageChange(next);
    onChange("");
    setTouched(false);
    setSwitchedTo(hadOwnCode ? next : null);
    // Mã mẫu của ngôn ngữ mới được nạp trong effect theo `language`.
  }

  return (
    <section className="flex h-full min-h-0 flex-col overflow-hidden rounded-2xl border bg-slate-950">
      {/* ── Thanh công cụ ─────────────────────────────────────────────── */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-3 py-2">
        <select
          value={language}
          onChange={(event) => selectLanguage(event.target.value)}
          disabled={disabled}
          aria-label={t("editor.language")}
          className="h-8 min-w-36 rounded-md border border-white/15 bg-slate-900 px-2 text-sm font-medium text-slate-100 outline-none focus-visible:ring-2 focus-visible:ring-sky-400 disabled:opacity-60"
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="xs"
            onClick={resetCode}
            disabled={disabled}
            className="text-slate-400 hover:bg-white/10 hover:text-slate-100"
          >
            <RotateCcw className="size-3.5" /> {t("editor.reset")}
          </Button>
          {!hideCopy && (
            <Button
              variant="ghost"
              size="xs"
              onClick={() => void copyCode()}
              disabled={disabled}
              className="text-slate-400 hover:bg-white/10 hover:text-slate-100"
            >
              {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
              {copied ? t("action.copied") : t("action.copy")}
            </Button>
          )}
        </div>
      </div>

      {/* ── Cảnh báo đổi ngôn ngữ ──────────────────────────────────────── */}
      {switchedTo && (
        <p
          role="status"
          className="flex items-start gap-2 border-b border-amber-400/30 bg-amber-400/10 px-4 py-2 text-xs text-amber-200"
        >
          <TriangleAlert className="mt-0.5 size-3.5 shrink-0" />
          {t("editor.languageSwitched", {
            language:
              options.find((option) => option.value === switchedTo)?.label ?? switchedTo,
          })}
        </p>
      )}

      {/* ── Ô soạn code ──────────────────────────────────────────────── */}
      <div className="min-h-0 flex-1">
        <CodeInput
          value={value}
          onChange={(next) => {
            setTouched(true);
            onChange(next);
          }}
          language={language}
          ariaLabel={t("editor.sourceLabel")}
          disabled={disabled}
          blockPaste={blockPaste}
        />
      </div>
    </section>
  );
}
