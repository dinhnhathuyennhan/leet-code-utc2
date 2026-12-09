import type { ProblemSignature } from "@/lib/types/problem";

/** Dạng đọc được của chữ ký, vd `twoSum(nums: int[], target: int) -> int[]`. */
export function formatSignature(signature: ProblemSignature): string {
  const params = signature.params.map((param) => `${param.name}: ${param.type}`).join(", ");
  return `${signature.function_name}(${params}) -> ${signature.return_type}`;
}
