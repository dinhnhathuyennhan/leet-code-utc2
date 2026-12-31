/** Id số nguyên dương lấy từ URL; giá trị khác trả `undefined` để trang báo không tìm thấy. */
export function parseRouteId(value: string | string[] | null | undefined): number | undefined {
  const text = Array.isArray(value) ? value[0] : value;
  return text && /^[1-9]\d{0,8}$/.test(text) ? Number(text) : undefined;
}
