"use client";

import { useMemo } from "react";
import CodeMirror, { EditorView, type Extension } from "@uiw/react-codemirror";
import { cpp } from "@codemirror/lang-cpp";
import { java } from "@codemirror/lang-java";
import { javascript } from "@codemirror/lang-javascript";
import { python } from "@codemirror/lang-python";

import { cn } from "@/lib/utils";

export interface CodeInputProps {
  value: string;
  onChange: (value: string) => void;
  /** Khoá ngôn ngữ của backend (python, javascript, c, cpp, java) để tô màu cú pháp. */
  language: string;
  /** Nhãn cho trình đọc màn hình (gắn vào vùng soạn thảo). */
  ariaLabel: string;
  disabled?: boolean;
  className?: string;
  /** Chặn dán, kéo thả và menu chuột phải (dùng khi làm bài kiểm tra). */
  blockPaste?: boolean;
}

/** Chặn sự kiện và báo CodeMirror đã xử lý (không chèn nội dung). */
const swallow = (event: Event) => {
  event.preventDefault();
  return true;
};
const BLOCK_PASTE = EditorView.domEventHandlers({ paste: swallow, drop: swallow, contextmenu: swallow });

function languageExtension(language: string): Extension[] {
  switch (language) {
    case "python":
      return [python()];
    case "javascript":
      return [javascript()];
    case "java":
      return [java()];
    case "c":
    case "cpp":
      return [cpp()];
    default:
      return [];
  }
}

/**
 * Ô soạn code có tô màu cú pháp và số dòng (CodeMirror 6).
 *
 * Trong unit test (jsdom) component này được thay bằng `<textarea>` ở `vitest.setup.ts`,
 * vì CodeMirror dùng contenteditable mà jsdom không mô phỏng được việc gõ phím.
 */
export function CodeInput({ value, onChange, language, ariaLabel, disabled = false, className, blockPaste = false }: CodeInputProps) {
  const extensions = useMemo(
    () => [
      ...languageExtension(language),
      EditorView.lineWrapping,
      EditorView.contentAttributes.of({ "aria-label": ariaLabel }),
      ...(blockPaste ? [BLOCK_PASTE] : []),
    ],
    [language, ariaLabel, blockPaste],
  );

  return (
    <CodeMirror
      value={value}
      onChange={onChange}
      extensions={extensions}
      theme="dark"
      editable={!disabled}
      readOnly={disabled}
      height="100%"
      basicSetup={{ foldGutter: false, highlightActiveLineGutter: true, autocompletion: false }}
      className={cn("h-full min-h-0 text-sm [&_.cm-editor]:h-full [&_.cm-scroller]:font-mono", disabled && "opacity-60", className)}
    />
  );
}
