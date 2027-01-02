import Link from "next/link";
import ReactMarkdown, { type Components } from "react-markdown";

import { cn } from "@/lib/utils";

const LINK_CLASS = "font-medium text-indigo-700 underline underline-offset-2 hover:text-indigo-900 dark:text-indigo-300 dark:hover:text-indigo-200";

/** Bỏ prop `node` của react-markdown để không lọt xuống thẻ HTML. */
const COMPONENTS: Components = {
  // Trang đã có h1 riêng nên `#` trong nội dung hạ xuống h2.
  h1: ({ children }) => <h2 className="mt-8 text-xl font-bold first:mt-0">{children}</h2>,
  h2: ({ children }) => <h2 className="mt-8 text-lg font-bold first:mt-0">{children}</h2>,
  h3: ({ children }) => <h3 className="mt-6 text-base font-semibold first:mt-0">{children}</h3>,
  h4: ({ children }) => <h4 className="mt-4 font-semibold first:mt-0">{children}</h4>,
  ul: ({ children }) => <ul className="list-disc space-y-1.5 pl-6">{children}</ul>,
  ol: ({ children, start }) => <ol start={start} className="list-decimal space-y-1.5 pl-6">{children}</ol>,
  blockquote: ({ children }) => (
    <blockquote className="border-l-4 border-indigo-300 pl-4 text-muted-foreground dark:border-indigo-500/50">{children}</blockquote>
  ),
  hr: () => <hr className="border-border" />,
  code: ({ children, className }) => (
    <code className={cn("rounded bg-muted px-1.5 py-0.5 font-mono text-[0.9em]", className)}>{children}</code>
  ),
  // Khối code nền tối ở cả hai giao diện, giống ô soạn code. tabIndex: cuộn ngang được bằng bàn phím.
  pre: ({ children }) => (
    <pre
      tabIndex={0}
      className="overflow-x-auto rounded-xl border bg-slate-950 p-4 text-[13px] leading-relaxed text-slate-100 [&_code]:bg-transparent [&_code]:p-0 [&_code]:text-[1em]"
    >
      {children}
    </pre>
  ),
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border bg-muted px-3 py-2 font-semibold">{children}</th>,
  td: ({ children }) => <td className="border px-3 py-2">{children}</td>,
  img: ({ src, alt }) =>
    // URL bị chặn thì react-markdown trả `src` rỗng: chỉ hiện chữ thay thế.
    src ? (
      // eslint-disable-next-line @next/next/no-img-element -- ảnh từ nội dung, không biết trước kích thước và tên miền
      <img src={src} alt={alt ?? ""} loading="lazy" className="inline-block h-auto max-w-full rounded-lg" />
    ) : (
      <span>{alt}</span>
    ),
  a: ({ href, children }) => {
    // react-markdown đổi URL có giao thức nguy hiểm (javascript:, data:...) thành chuỗi rỗng.
    if (!href) return <span>{children}</span>;
    if (/^\/(?!\/)/.test(href)) return <Link href={href} className={LINK_CLASS}>{children}</Link>;
    if (href.startsWith("#")) return <a href={href} className={LINK_CLASS}>{children}</a>;
    return <a href={href} target="_blank" rel="noopener noreferrer" className={LINK_CLASS}>{children}</a>;
  },
};

/**
 * Hiển thị nội dung markdown (bài đọc của chặng).
 *
 * HTML thô trong nội dung chỉ hiện thành chữ, không được dựng. Chỉ hỗ trợ cú pháp
 * CommonMark: bảng kiểu GitHub (`| a | b |`) cần thêm `remark-gfm`.
 */
export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <div className={cn("space-y-4 text-sm leading-7 break-words", className)}>
      <ReactMarkdown components={COMPONENTS}>{children}</ReactMarkdown>
    </div>
  );
}
